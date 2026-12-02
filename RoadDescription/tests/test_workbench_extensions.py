import json
import uuid
from pathlib import Path

import pytest
from docx import Document

from road_description.io import read_json, write_json, file_hash
from road_description.service import create_app
from road_description.model_runtime import credential
from road_description.report_files import GROUPS
from road_description.reviewed_book import apply_all_revisions, book_sources, task_reviewed_book


def test_report_model_store_preserves_keys_and_snapshots_active_jobs(tmp_path, monkeypatch):
    write_json(tmp_path/'.secrets/report-models.json', {})
    monkeypatch.setenv('TEST_ORIGINAL_KEY', 'private-original')
    config = tmp_path/'config.json'
    write_json(config, {'llm':{'api_key_env':'TEST_ORIGINAL_KEY'}})
    app = create_app(config, tmp_path/'jobs', authenticated=False)
    client = app.test_client()
    payload = dict(channel='llm',revision=0,enabled=True,json_mode=True,
                   api_base='https://example.test/v1',model_id='test-model',
                   max_concurrency=10,max_tokens=8192,timeout_s=180,api_key='')
    response = client.post('/api/report-models', json=payload)
    assert response.status_code == 200 and response.json['models']['llm']['key_configured']
    assert 'private-original' not in response.text
    manager = app.extensions['reports']
    assert credential(manager.base['llm']) == 'private-original'
    job = tmp_path/'job'
    job.mkdir()
    import copy
    snapshot = copy.deepcopy(manager.base)
    manager.model_settings.snapshot(snapshot, job)
    payload.update(revision=1,api_key='private-new')
    assert client.post('/api/report-models',json=payload).status_code == 200
    assert credential(snapshot['llm']) == 'private-original'
    assert credential(manager.base['llm']) == 'private-new'
    assert client.post('/api/report-models',json=payload).status_code == 409
    assert (manager.model_settings.path.stat().st_mode & 0o777) == 0o600
    assert ((job/'.model-credentials.json').stat().st_mode & 0o777) == 0o600
    # A restart reloads local settings without altering the tracked source config.
    restored = create_app(config,tmp_path/'other-jobs',authenticated=False)
    assert credential(restored.extensions['reports'].base['llm']) == 'private-new'
    payload.update(revision=2,api_key='',clear_key=True)
    assert client.post('/api/report-models',json=payload).status_code == 200
    assert not credential(manager.base['llm'])
    assert read_json(config) == {'llm':{'api_key_env':'TEST_ORIGINAL_KEY'}}
    payload.update(revision=3,api_base='https://user:secret@example.test')
    assert client.post('/api/report-models',json=payload).status_code == 400


def source_document(folder, kind, heading, text):
    group,index={'description':('description',0),'comparison':('comparison',0),
                 'upper':('compliance',0),'lower':('compliance',1)}[kind]
    path=folder/'output'/(GROUPS[group][1][index]+'.docx')
    path.parent.mkdir(parents=True,exist_ok=True)
    doc=Document()
    doc.add_heading(heading)
    doc.add_paragraph(text)
    doc.save(path)
    return path


def test_all_book_edits_keep_scheme_scope_and_detect_conflicting_route_edits(tmp_path):
    sources=[]
    for kind,title,text,new in [
        ('comparison','3.3.3 综合比较','比较原文','比较修订'),
        ('upper','3.4.9 沿线拆迁情况','同一原文','北线修订'),
        ('lower','3.4.9 沿线拆迁情况','同一原文','南线修订')]:
        path=source_document(tmp_path,kind,title,text)
        sources.append(dict(kind=kind,path=str(path),edits={'1':new}))
    assembly=Document()
    assembly.add_heading('3.3.3 综合比较')
    assembly.add_paragraph('比较原文')
    assembly.add_heading('3.4.9 沿线拆迁情况')
    assembly.add_paragraph('北方案')
    assembly.add_paragraph('同一原文')
    assembly.add_paragraph('南方案')
    assembly.add_paragraph('同一原文')
    assert apply_all_revisions(sources,assembly)==3
    assert [p.text for p in assembly.paragraphs][-4:]==['北方案','北线修订','南方案','南线修订']
    for kind in ('description','comparison'):
        path=source_document(tmp_path,kind,'3.3.1 北方案路径','路线原文')
        sources.append(dict(kind=kind,path=str(path),edits={'1':kind+'改文'}))
    book=Document()
    book.add_heading('3.3.1 北方案路径')
    book.add_paragraph('路线原文')
    with pytest.raises(ValueError,match='不同修改'):
        apply_all_revisions(sources[-2:],book)
    assert book.paragraphs[-1].text=='路线原文'


def test_compliance_assembly_invalidates_when_other_module_changes(tmp_path, monkeypatch):
    config=tmp_path/'config.json'
    config.write_text('{}')
    app=create_app(config,tmp_path/'jobs',authenticated=False)
    client=app.test_client()
    jid=uuid.uuid4().hex
    folder=tmp_path/'jobs'/jid
    write_json(folder/'job.json',dict(id=jid,status='completed',source='kml'))
    for kind,title in [('description','3.3.1 北方案'),('comparison','3.3.3 比较'),('upper','3.4.9 拆迁'),('lower','3.4.9 拆迁')]:
        source_document(folder,kind,title,kind+'原文')
    book=folder/'output'/(GROUPS['assembly'][1][0]+'.docx')
    book.parent.mkdir(parents=True,exist_ok=True)
    Document().save(book)
    prefix=f'/api/kml-jobs/{jid}/document/'
    current=client.get(prefix+'upper/read').json
    payload=dict(source=current['source'],version=current['version'],id='1',text='北线修订')
    assert client.post(prefix+'upper/save',json=payload).status_code==200
    payload['version']=1
    import road_description.workbench_document as module
    def render(sources,book,edits,staging,soffice):
        assert next(s for s in sources if s['kind']=='upper')['edits']=={'1':'北线修订'}
        for suffix in ('docx','pdf'):(staging/('审校合册.'+suffix)).write_bytes(b'exported')
        return 1
    monkeypatch.setattr(module,'render_reviewed_book',render)
    result=client.post(prefix+'upper/assemble',json=payload)
    assert result.status_code==200
    assert client.get(prefix+'comparison/read').json['book']['edition']==result.json['edition']
    assert client.get(prefix+'lower/book-pdf?edition='+result.json['edition']).data==b'exported'
    other=client.get(prefix+'lower/read').json
    assert client.post(prefix+'lower/save',json=dict(source=other['source'],version=0,id='1',text='南线修订')).status_code==200
    assert client.get(prefix+'upper/read').json['book'] is None


def test_gis_candidates_keep_counties_and_do_not_invent_recipients():
    from road_description.letter_candidates import draft_matters
    event=dict(category='高速公路',label='测试高速',feature_uid='road-a',relation='cross',start_m=50,end_m=50,fact_id='E1')
    scheme=dict(id='upper',name='北方案',metrics={'length_m':500},events=[event,{**event,'start_m':250,'end_m':250,'fact_id':'E2'}],
                administrative_profile={'county':{'runs':[{'start_m':0,'end_m':100,'labels':['甲县']},{'start_m':100,'end_m':500,'labels':['乙县']}],
                    'areas':{'甲县':{'code':'001'},'乙县':{'code':'002'}}}})
    items=draft_matters(scheme,'job-a')['items']
    assert len(items)==2
    assert [i['areaCodes'] for i in items]==[['001'],['002']]
    assert all(i['type']=='highway' and i['relationType']=='跨越' and 'unit' not in i for i in items)
    assert items[0]['eventIds']==['E1']


def test_repeated_compliance_notes_keep_occurrence_and_scheme(tmp_path):
    path=source_document(tmp_path,'upper','3.4.8.1 公路跨越','重复说明')
    source=Document(path)
    source.add_paragraph('重复说明')
    source.save(path)
    assembly=Document()
    assembly.add_heading('3.4.8.1 公路跨越')
    assembly.add_paragraph('北方案')
    assembly.add_paragraph('重复说明')
    assembly.add_paragraph('重复说明')
    assembly.add_paragraph('南方案')
    assembly.add_paragraph('重复说明')
    assert apply_all_revisions([dict(kind='upper',path=str(path),edits={'2':'北线第二处修订'})],assembly)==1
    assert [p.text for p in assembly.paragraphs][1:]==['北方案','重复说明','北线第二处修订','南方案','重复说明']


def test_report_connection_check_sends_image_and_sanitizes_failure(tmp_path,monkeypatch):
    import road_description.model_settings as module
    monkeypatch.setenv('TEST_MODEL_KEY','secret-for-transport')
    config=tmp_path/'config.json'
    model=dict(enabled=True,api_base='https://example.test',model_id='test',api_key_env='TEST_MODEL_KEY')
    write_json(config,dict(llm=model,vlm=model))
    client=create_app(config,tmp_path/'jobs',authenticated=False).test_client()
    def respond(config,messages):
        content=messages[0]['content']
        assert config['_purpose']=='connection_test'
        if isinstance(content,list):
            assert content[1]['image_url']['url'].startswith('data:image/png;base64,')
            assert 'red' not in content[0]['text']
            return {'color':'red'},{'total_tokens':10}
        return {'ok':True},{'total_tokens':5}
    monkeypatch.setattr(module,'model_call',respond)
    for channel in ('llm','vlm'):
        assert client.post('/api/report-models/test',json={'channel':channel}).json['ok']
    def fail(*args):raise RuntimeError('secret-for-transport')
    monkeypatch.setattr(module,'model_call',fail)
    result=client.post('/api/report-models/test',json={'channel':'llm'})
    assert result.status_code==502 and 'secret-for-transport' not in result.text
