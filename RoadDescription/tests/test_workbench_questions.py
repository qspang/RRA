import json
import uuid
from io import BytesIO

from docx import Document
from PIL import Image

from road_description.service import create_app
from road_description import workbench_assistant


def test_question_uses_current_revision_and_chapter_and_never_saves_answer(tmp_path,monkeypatch):
    jid=uuid.uuid4().hex
    folder=tmp_path/'jobs'/jid
    output=folder/'output'
    output.mkdir(parents=True)
    (folder/'job.json').write_text(json.dumps(dict(id=jid,status='completed',source='kml')))
    model=dict(enabled=True,model_id='test',api_base='unused',api_key_env='RD_TEST_MODEL_KEY')
    monkeypatch.setenv('RD_TEST_MODEL_KEY','test-only')
    config=tmp_path/'cfg.json'
    config.write_text(json.dumps(dict(llm=model,vlm=model)))
    doc=Document()
    doc.add_heading('3.3.1 北方案',2)
    doc.add_paragraph('北线约十公里。')
    stream=BytesIO()
    Image.new('RGB',(8,8),'green').save(stream,format='PNG')
    stream.seek(0)
    doc.add_picture(stream)
    doc.add_heading('3.3.2 南方案',2)
    doc.add_paragraph('南方案的独立数据。')
    doc.save(output/'路径方案描述_联调样章.docx')
    client=create_app(config,tmp_path/'jobs',authenticated=False).test_client()
    base=f'/api/kml-jobs/{jid}/document/description/'
    data=client.get(base+'read').json
    for name in ['路径描述.docx','路径方案描述_联调样章.docx']:
        response=client.get(f'/api/reports/{jid}/files/{name}')
        assert response.status_code==200 and response.data==(output/'路径方案描述_联调样章.docx').read_bytes()
        from urllib.parse import unquote
        assert '路径描述.docx' in unquote(response.headers['Content-Disposition'])
    idx=next(b['id'] for b in data['blocks'] if b['type']=='paragraph')
    image=next(b['file'] for b in data['blocks'] if b['type']=='image')
    body=dict(source=data['source'],version=0,section=0,question='长度？')
    assert client.post(base+'save',json=dict(body,id=idx,text='北线长度待复核。')).status_code==400
    assert client.post(base+'save',json=dict(body,id=idx,text='北线沿河通过。')).status_code==200
    assert client.post(base+'ask',json=body).status_code==409
    body['version']=1
    assert client.post(base+'ask',json=dict(body,section=1,image=image)).status_code==400
    assert client.post(base+'ask',json=dict(body,section=-1)).status_code==400

    def respond(config,messages):
        if len(messages)>2:
            assert '去掉内部工作提示' in messages[-1]['content']
            return {'answer':'本节未列出线路长度。','sources':['1']}, {'total_tokens':12}
        prompt=messages[-1]['content']
        if isinstance(prompt,list):
            assert prompt[1]['image_url']['url'].startswith('data:image/jpeg;base64,')
            prompt=prompt[0]['text']
        assert '北线沿河通过' in prompt and '南方案的独立数据' not in prompt
        return {'answer':'需复核。','sources':['1']}, {'total_tokens':12}
    monkeypatch.setattr(workbench_assistant,'model_call',respond)
    for channel,inputs in [('llm',{}),('vlm',{'image':image})]:
        r=client.post(base+'ask',json=dict(body,**inputs))
        assert r.status_code==200 and r.json['channel']==channel
        assert r.json['answer']=='本节未列出线路长度。'
        assert r.json['sources']==[{'id':'1','text':'北线沿河通过。'}]
    monkeypatch.delenv('RD_TEST_MODEL_KEY')
    assert client.post(base+'ask',json=body).status_code==503
    assert client.get(base+'read').json['version']==1
    logs=[json.loads(line) for line in (folder/'revisions/assistant_calls.jsonl').read_text().splitlines()]
    assert [line['status'] for line in logs]==['completed','completed','unconfigured']
    assert 'test-only' not in str(logs)


def test_merge_only_matches_the_original_text_in_its_own_chapter():
    from road_description.reviewed_book import apply_revisions, route_paragraphs
    from road_description.workbench_document import content
    import pytest

    description = Document()
    assembly = Document()
    assembly.add_paragraph('3.3.2 南方案路径 ········ 4')
    for doc in [description, assembly]:
        for title in ['3.3.1 北方案路径','3.3.2 南方案路径']:
            doc.add_heading(title)
            doc.add_paragraph('同名地物。')
    entries = list(route_paragraphs(description))
    assert content(assembly)[0]['type'] == 'contents_entry'
    edits = {entries[-1][0]:'南段已复核。'}
    assert apply_revisions(description,assembly,edits) == 1
    assert [x[2] for x in route_paragraphs(assembly)] == ['同名地物。','南段已复核。']
    with pytest.raises(ValueError,match='无法唯一对应'):
        apply_revisions(description,assembly,edits)
    assembly.add_paragraph('同名地物。')
    assembly.add_paragraph('同名地物。')
    with pytest.raises(ValueError,match='无法唯一对应'):
        apply_revisions(description,assembly,edits)


def test_reviewed_book_is_bound_to_job_source_and_saved_version(tmp_path,monkeypatch):
    from road_description.report_files import GROUPS
    from road_description import workbench_document

    root=tmp_path/'jobs'
    config=tmp_path/'cfg.json'
    config.write_text('{}')
    app=create_app(config,root,authenticated=False)
    client=app.test_client()
    job=uuid.uuid4().hex
    out=root/job/'output'
    out.mkdir(parents=True)
    (out.parent/'job.json').write_text(json.dumps(dict(id=job,status='completed',source='kml')))
    doc=Document()
    doc.add_heading('3.3.1 北方案路径')
    doc.add_paragraph('原始段落')
    for key in ('description','assembly'):
        path=out/(GROUPS[key][1][0]+'.docx')
        path.parent.mkdir(parents=True,exist_ok=True)
        doc.save(path)
    base=f'/api/kml-jobs/{job}/document/description/'
    current=client.get(base+'read').json
    item=next(b for b in current['blocks'] if b['type']=='paragraph')
    payload=dict(id=item['id'],source=current['source'],version=0,text='审校段落')
    assert client.post(base+'save',json=payload).status_code==200
    assert client.post(base+'assemble',json=payload).status_code==409

    def render(source,book,edits,staging,soffice):
        assert edits[item['id']]=='审校段落'
        (staging/'审校合册.docx').write_bytes(b'review-word')
        (staging/'审校合册.pdf').write_bytes(b'review-pdf')
        return 1
    monkeypatch.setattr(workbench_document,'render_reviewed_book',render)
    payload.update(version=1)
    report=client.post(base+'assemble',json=payload).json
    assert report['applied']==1 and report['edition']==client.get(base+'read').json['book']['edition']
    assert client.get(f'/api/kml-jobs/{job}').json['reviewed_book']['edition']==report['edition']
    url=base+'book-pdf?edition='+report['edition']
    assert client.get(url).data==b'review-pdf'
    assert client.get(url.replace(job,uuid.uuid4().hex)).status_code==404
    monkeypatch.setattr(workbench_document,'render_reviewed_book',lambda *args: (_ for _ in ()).throw(AssertionError('duplicate render')))
    assert client.post(base+'assemble',json=payload).json==report
    payload.update(text='新的修订')
    assert client.post(base+'save',json=payload).status_code==200
    assert client.get(base+'read').json['book'] is None
    assert client.get(f'/api/kml-jobs/{job}').json['reviewed_book'] is None
