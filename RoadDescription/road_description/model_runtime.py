"""Credential-safe model transport, bounded concurrency, retries and telemetry."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import threading
import time
from urllib.parse import urlsplit

import requests


_lock = threading.Lock()
_gate = threading.BoundedSemaphore(15)
_provider_gates = {}
_events = []
_active = 0
_peak = 0


def prepare_model_config(config, root):
    """Resolve only the declared credential file; never execute/shell-source it."""
    for name in ('llm', 'vlm'):
        settings = config.get(name, {})
        if settings.get('credential_file'):
            settings['credential_file'] = str((Path(root)/settings['credential_file']).resolve())
    for settings in config.get('agents', {}).values():
        if isinstance(settings, dict):
            prepare_model_config(settings, root)
    return config


def _configured_key(value):
    value = value.strip()
    placeholder = value.casefold()
    if ('*' in value or placeholder.startswith(('<', '${', 'your-', 'your_', 'sk-xxx'))
            or placeholder in ('redacted', '[redacted]', 'changeme', '请填写', 'xxx', '...')):
        return ''
    return value


def credential(config):
    name = config.get('api_key_env', 'ROAD_LLM_API_KEY')
    value = _configured_key(os.environ.get(name, ''))
    if value:
        return value
    path = config.get('credential_file')
    if path:
        if Path(path).suffix == '.json':
            return _configured_key(json.loads(Path(path).read_text(encoding='utf-8')).get(name, ''))
        # Keep the key local to the request, without changing other providers' env.
        for line in Path(path).read_text(encoding='utf-8').splitlines():
            key, sep, value = line.partition('=')
            if sep and key.strip() == name:
                return _configured_key(value.strip().strip('"\''))
    return ''


def decode_json(content):
    if isinstance(content, list):
        content = ''.join(x.get('text', '') for x in content if isinstance(x, dict))
    if not isinstance(content, str):
        raise ValueError('模型响应缺少文本内容')
    value = content.strip()
    if value.startswith('```') and value.endswith('```'):
        value = value.split('\n', 1)[1].rsplit('```', 1)[0].strip()
    try:
        parsed = json.loads(value, strict=False)
    except json.JSONDecodeError:
        # Some compatible providers add a short prose prefix/suffix despite JSON mode.
        # Extract a complete object, still requiring the caller's exact schema/IDs.
        start=value.find('{')
        if start<0:raise
        parsed,_=json.JSONDecoder(strict=False).raw_decode(value[start:])
    if not isinstance(parsed, dict):
        raise ValueError('模型必须返回JSON对象')
    return parsed


def telemetry():
    with _lock:
        return {'concurrency_limit': 15, 'peak_active': _peak, 'calls': list(_events)}


def parallel_map(function, values, workers=15):
    with ThreadPoolExecutor(max_workers=max(1, min(15, int(workers)))) as pool:
        return list(pool.map(function, values))


def model_call(config, messages):
    from .terminology import PUBLICATION_RULE, RELATION_RULE, ROUTE_RELATION_RULE, REVIEW_RELATION_RULE
    purpose = config.get('_purpose')
    if config.get('_route_body') or purpose in ('route_draft', 'route_revision'):
        rule = ROUTE_RELATION_RULE + PUBLICATION_RULE
    elif purpose in ('review_text', 'review_page', 'review_consistency'):
        rule = REVIEW_RELATION_RULE
    else:
        rule = RELATION_RULE + PUBLICATION_RULE
    messages = list(messages)
    if messages and messages[0].get('role') == 'system':
        messages[0] = dict(messages[0],content=messages[0]['content']+'\n'+rule)
    else:
        messages.insert(0,dict(role='system',content=rule))
    global _active, _peak
    if not config.get('enabled'):
        raise ValueError('模型未启用')
    base, model = config.get('api_base', '').rstrip('/'), config.get('model_id')
    key = credential(config)
    if not base or not model or not key:
        raise ValueError('缺少api_base、model_id或独立凭据')
    limit = int(config.get('max_concurrency', 15))
    if not 1 <= limit <= 15:
        raise ValueError('max_concurrency须在1至15之间')
    endpoint = base if base.endswith('/chat/completions') else base+'/chat/completions'
    payload = {'model': model, 'messages': messages, 'temperature': config.get('temperature', .1),
               'max_tokens': config.get('max_tokens', 3000)}
    if urlsplit(base).hostname=='open.bigmodel.cn' and model.lower().startswith('glm-5.3-flash'):
        # Match the letters client: reserve space for the requested JSON answer.
        payload.update(thinking={'type':'enabled','clear_thinking':False},reasoning_effort='low')
    if config.get('json_mode', True):
        payload['response_format'] = {'type': 'json_object'}
    started = time.monotonic()
    event = {'model_requested': model, 'api_base': base,'purpose':config.get('_purpose','generation'),
             'input_sha256': hashlib.sha256(json.dumps(messages,ensure_ascii=False,sort_keys=True).encode()).hexdigest(),
             'status': 'failed', 'attempts': 0}
    # A single gate is shared across description, comparison, compliance and VLM.
    with _lock:
        provider_gate=_provider_gates.setdefault((base,model,config.get('api_key_env'),limit),threading.BoundedSemaphore(limit))
    with provider_gate, _gate:
        with _lock:
            _active += 1; _peak = max(_peak, _active)
        try:
            max_attempts = int(config.get('max_retries', 2))+1
            for attempt in range(max_attempts):
                from .workspace_session import begin_attempt, finish_attempt
                receipt_id = begin_attempt(config)
                event['attempts'] += 1
                try:
                    response = requests.post(endpoint, headers={'Authorization':'Bearer '+key},
                                             json=payload, timeout=config.get('timeout_s',180))
                except requests.RequestException as exc:
                    finish_attempt(receipt_id,None)
                    event['transport_error'] = type(exc).__name__
                    if attempt+1 < max_attempts:
                        time.sleep(min(8, 2**attempt)); continue
                    raise RuntimeError('模型传输失败：'+type(exc).__name__) from None
                finish_attempt(receipt_id,response)
                event['http_status'] = response.status_code
                if response.status_code in (400,422) and 'response_format' in payload and attempt+1 < max_attempts:
                    payload.pop('response_format')
                    event['json_mode_fallback'] = True
                    continue
                if response.status_code in (429,500,502,503,504) and attempt+1 < max_attempts:
                    time.sleep(min(8, 2**attempt)); continue
                if not response.ok:
                    raise RuntimeError(f'模型接口HTTP {response.status_code}')
                try:
                    data = response.json()
                    if isinstance(data.get('usage'),dict):event.setdefault('usage_attempts',[]).append({'attempt':attempt+1,**data['usage']})
                    choice = data['choices'][0]
                except (ValueError,KeyError,IndexError) as exc:
                    event.setdefault('format_failures',[]).append({'attempt':attempt+1,'stage':'http_envelope','error_type':type(exc).__name__})
                    if attempt+1 < max_attempts:continue
                    raise ValueError('模型HTTP响应结构无效') from None
                if choice.get('finish_reason') == 'length':
                    event['finish_reason'] = 'length'
                    raise ValueError('模型响应被输出token上限截断')
                content=choice.get('message',{}).get('content')
                try:
                    parsed = decode_json(content)
                except (ValueError,IndexError,TypeError) as exc:
                    import re
                    sample=re.sub(r'sk-[A-Za-z0-9_-]+','[REDACTED]',str(content).replace(key,'[REDACTED]'))[:1200]
                    event.setdefault('format_failures',[]).append({'attempt':attempt+1,'stage':'model_json','error_type':type(exc).__name__,'sample':sample})
                    if attempt+1 < max_attempts:
                        payload['messages']=messages+[{'role':'user','content':'上一响应不是有效JSON。原因可能是字符串值内出现未转义的英文双引号。请重新返回纯JSON对象，不用Markdown代码块。JSON字段名和字符串外边界仍用英文双引号，但自然语言描述内部的引用一律用中文「」括号或直接不用引号。尤其summary和description内部不要出现英文双引号。保持原有事实判断，不要改变结论来凑格式。'}]
                        continue
                    raise ValueError('模型连续返回无法解析的JSON') from None
                usage = data.get('usage', {})
                event.update(status='completed',model_reported=data.get('model'),usage=usage,
                             response_sha256=hashlib.sha256(json.dumps(parsed,sort_keys=True,ensure_ascii=False).encode()).hexdigest())
                return parsed, usage
            raise RuntimeError('模型重试未完成')
        except Exception as exc:
            event['error_type'] = type(exc).__name__
            status = event.get('http_status')
            if status in (401, 403):
                hint = f'HTTP {status}，请检查模型密钥、模型授权及 API 地址'
            elif status == 429:
                hint = 'HTTP 429，服务限流，请检查配额或调低并发'
            elif event.get('transport_error'):
                hint = '传输异常 ' + event['transport_error']
            elif event.get('finish_reason') == 'length':
                hint = f"输出达到 {payload['max_tokens']} Token 上限，未收到完整 JSON"
            else:
                hint = f"HTTP {status or '未知'}，{type(exc).__name__}"
            print(f"[模型提示] {event['purpose']} 请求失败（{hint}，已尝试 {event['attempts']} 次）。", flush=True)
            raise
        finally:
            event['elapsed_s'] = round(time.monotonic()-started, 3)
            with _lock:
                _active -= 1; _events.append(event)
