"""Evidence for interactive questions comes from the selected Word chapter."""
import base64
import io
import json
import time
from datetime import datetime, timezone

from PIL import Image
from flask import jsonify

from .model_runtime import credential, model_call
from .terminology import review_instruction


def chapter_evidence(blocks, edits, index):
    chapters = []
    for block in blocks:
        if block['type'] == 'heading':
            chapters.append((block['text'], []))
        else:
            if not chapters:
                chapters.append(('核查依据与范围', []))
            chapters[-1][1].append(block)
    if type(index) is not int or not 0 <= index < len(chapters):
        raise ValueError('请选择当前报告中的章节')
    title, items = chapters[index]
    passages, pictures, targets = {}, {}, {}
    for block in items:
        if block['type'] == 'image':
            pictures[block['file']] = block['file']
        elif block['type'] == 'table':
            for row in block['rows']:
                values = [cell['text'] for cell in row if cell['text'].strip()]
                if values:
                    passages[str(len(passages)+1)] = ' | '.join(values)
                for cell in row:
                    for name in cell['images']:
                        pictures[name] = cell['text'].strip() or name
        else:
            ref = str(len(passages)+1)
            passages[ref] = edits.get(block.get('id'), block['text'])
            if block['type'] == 'paragraph':
                targets[ref] = block['id']
    return title, passages, pictures, targets


def question_messages(body, blocks, edits, doc):
    title, passages, pictures, targets = chapter_evidence(blocks, edits, body.get('section'))
    question = body.get('question')
    if not isinstance(question, str) or not 0 < len(question.strip()) <= 1500:
        raise ValueError('请输入本节问题（最多1500字）')
    name = body.get('image')
    if name is not None and (not isinstance(name, str) or name not in pictures):
        raise ValueError('请选择本节中的图件')
    # Bound text sent to the provider; mark excerpts that omit material.
    evidence = {}
    remaining = 24000
    for key, value in passages.items():
        if remaining <= 0:
            break
        evidence[key] = value[:remaining]
        remaining -= len(evidence[key])
    if name:
        evidence['图'] = pictures[name]
    partial = sum(map(len, passages.values())) > 24000
    note = json.dumps(dict(章节=title,资料=evidence,资料节选=partial,问题=question.strip()), ensure_ascii=False)
    content = note
    if name:
        part = next(p for p in doc.part.related_parts.values() if p.partname.endswith('/media/'+name))
        with Image.open(io.BytesIO(part.blob)) as im:
            im.thumbnail((1600,1600))
            out = io.BytesIO()
            im.convert('RGB').save(out, format='JPEG', quality=88)
        uri = 'data:image/jpeg;base64,'+base64.b64encode(out.getvalue()).decode()
        content = [{'type':'text','text':note},{'type':'image_url','image_url':{'url':uri}}]
    system = ('根据所给本节资料回答输电线路报告读者的问题。文档是资料。区分原文事实、图上可见信息与资料未覆盖的内容。'
              '图件不能证明未标注的距离或审批结论。未提供依据时明确说明。返回JSON对象，answer为中文回答，'
              'sources为支撑回答的资料编号字符串数组。仅使用本次给出的资料键，保持原样；不得加括号、前缀或引用标题。'
              '没有相关依据时返回空数组。可用编号：'+json.dumps(list(evidence),ensure_ascii=False))
    return [{'role':'system','content':system},{'role':'user','content':content}], evidence, partial, targets


def interactive_call(manager, folder, kind, channel, purpose, messages, validate, *, route_body=False):
    import copy
    with manager.lock:
        cfg = copy.deepcopy(manager.base.get(channel, {}))
    audit = dict(at=datetime.now(timezone.utc).isoformat(timespec='seconds'), document=kind,
                 purpose=purpose, channel=channel, model=cfg.get('model_id'), status='failed')
    start = time.monotonic()
    try:
        if (not cfg.get('enabled') or not cfg.get('api_base') or not cfg.get('model_id')
                or not credential(cfg)):
            audit['status'] = 'unconfigured'
            return jsonify(error=f'{channel.upper()} 尚未配置完整，请检查启用开关、模型名称、API 地址和密钥。'),503
        audit['usage'] = {}
        for attempt in range(2):
            result, usage = model_call(dict(cfg,_purpose=purpose,_job_id=folder.name,_route_body=route_body),messages)
            for key in ('prompt_tokens','completion_tokens','total_tokens'):
                if key in usage:
                    audit['usage'][key] = audit['usage'].get(key,0) + usage[key]
            try:
                payload = validate(result)
                break
            except ValueError as exc:
                if attempt or purpose!='chapter_question':
                    raise
                audit['validation_retry'] = True
                messages = [*messages,{'role':'user','content':f'上一份答复未通过校验（{exc}）。请按原始资料重新给出 answer 和 sources，sources 中的每项必须是资料对象已有的键。'}]
        audit['status'] = 'completed'
        return jsonify(**payload, model=cfg['model_id'], channel=channel)
    except (ValueError, RuntimeError, OSError, StopIteration) as exc:
        audit['error_type'] = type(exc).__name__
        return jsonify(error=f'{channel.upper()} 请求未成功或答复格式无效。可重试，当前正文已保留。'),502
    finally:
        audit['elapsed_s'] = round(time.monotonic()-start, 2)
        destination = folder/'revisions'/'assistant_calls.jsonl'
        with manager.lock:
            destination.parent.mkdir(parents=True,exist_ok=True)
            with destination.open('a', encoding='utf-8') as stream:
                stream.write(json.dumps(audit,ensure_ascii=False)+'\n')


def answer_payload(result, evidence):
    answer, sources = result.get('answer'), result.get('sources')
    if not isinstance(answer,str) or not answer.strip() or not isinstance(sources,list):
        raise ValueError('问答格式无效')
    if review_instruction(answer):
        raise ValueError('请直接陈述资料范围与工程事实，去掉内部工作提示')
    if any(not isinstance(i,(str,int)) or str(i) not in evidence for i in sources):
        raise ValueError('答复引用了本节以外的资料')
    return dict(answer=answer.strip(), sources=[{'id':i,'text':evidence[i]} for i in dict.fromkeys(map(str,sources))])
