import io
import json
from unittest.mock import Mock

from road_description.service import create_app


def kml(points):
    coords=' '.join(f'{x},{y},0' for x,y in points)
    return io.BytesIO(f'<kml><Placemark><LineString><coordinates>{coords}</coordinates></LineString></Placemark></kml>'.encode())


def test_import_pair_stages_only_its_own_evidence(tmp_path):
    seed=tmp_path/'seed'
    seed.mkdir()
    (seed/'map.json').write_text(json.dumps({'geo_meta':{'working_crs':'EPSG:3857','offset':[0,0]},
        'planning_bounds':[[-100,-100],[2000,-100],[2000,1000],[-100,1000]]}))
    (seed/'map.raw.json.gz').write_bytes(b'snapshot')
    config=tmp_path/'config.json'
    config.write_text(json.dumps({'output_dir':'seed','route_source':'kml','start':[0,0],'agents':{
        'assembly':{'section_notes':'prior-case.json'}}}))
    app=create_app(config,tmp_path/'jobs',authenticated=False)
    queue=Mock()
    app.extensions['reports'].pool.submit=queue
    client=app.test_client()
    north=[(0,0),(.005,.004),(.012,0)]
    south=[(.012,0),(.005,.001),(0,0)]
    def submit(a,b):
        return client.post('/api/kml-jobs',data={'upper':(kml(a),'n.kml'),'lower':(kml(b),'s.kml')})
    assert submit(south,north).status_code==400
    assert not list((tmp_path/'jobs').iterdir())
    result=submit(north,south)
    assert result.status_code==202
    job=result.json['id']
    folder=tmp_path/'jobs'/job
    queued=json.loads((folder/'config.json').read_text())
    assert queued['start']==[0,0] and queued['end'][0]>1300
    assert 'section_notes' not in queued['agents']['assembly']
    for side in ('upper','lower'):
        metadata=json.loads((folder/'output'/side/'request.json').read_text())
        assert metadata['start_x']==0 and metadata['end_x']>1300
    recent = client.get('/api/kml-jobs/recent').json
    assert recent['ids']==[job]
    assert recent['jobs'][0]['title']==queued['project_title']
    assert recent['jobs'][0]['created_at'] and not recent['jobs'][0]['has_report']
    state=client.get('/api/kml-jobs/'+job).json
    assert state['status']=='queued' and all(not files for files in state['groups'].values())
    queue.assert_called_once()


def test_current_report_migrates_legacy_links_and_keeps_complete_regular_files(tmp_path):
    from road_description.report_files import GROUPS, publish_workbench_files

    jobs = tmp_path/'workbench_jobs'
    job = jobs/'first'
    for plugin, stems in GROUPS.values():
        result = job/'output'/'agents'/plugin/'result.json'
        result.parent.mkdir(parents=True, exist_ok=True)
        result.write_text('{}')
        for stem in stems:
            for ext in ('.docx', '.pdf'):
                path = job/'output'/(stem+ext)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes((stem+ext).encode())
    original = job/'output'/(GROUPS['assembly'][1][0]+'.pdf')
    delivery = job/'成稿'
    delivery.mkdir()
    (delivery/'完整报告.pdf').symlink_to(original)
    current = tmp_path/'最近成稿'
    current.symlink_to(delivery, target_is_directory=True)
    assert publish_workbench_files(job)
    assert publish_workbench_files(job)
    for folder in (current, delivery):
        assert not folder.is_symlink() and len(list(folder.iterdir())) == 10
        assert all(p.is_file() and not p.is_symlink() for p in folder.iterdir())
        assert (folder/'完整报告.pdf').read_bytes() == original.read_bytes()
    original.write_bytes(b'')
    assert not publish_workbench_files(job)
    assert (current/'完整报告.pdf').stat().st_size > 0
    assert not publish_workbench_files(jobs/'incomplete')


def test_retry_preserves_kml_and_project_without_overwriting_report(tmp_path):
    from road_description.io import read_json, write_json

    seed = tmp_path/'seed'
    seed.mkdir()
    write_json(seed/'map.json', {
        'geo_meta':{'working_crs':'EPSG:3857','offset':[0,0]},
        'planning_bounds':[[-100,-100],[2000,-100],[2000,1000],[-100,1000]]})
    (seed/'map.raw.json.gz').write_bytes(b'snapshot')
    config = tmp_path/'config.json'
    write_json(config, {'output_dir':str(seed), 'route_source':'kml', 'start':[0,0],
                        'agents':{}, 'llm':{'model_id':'old-model'}})
    app = create_app(config, tmp_path/'jobs', authenticated=False)
    manager = app.extensions['reports']
    manager.pool.submit = Mock()
    client = app.test_client()
    response = client.post('/api/kml-jobs', data={
        'projectId':'project-a', 'projectVersion':'v2',
        'upper':(kml([(0,0),(.005,.004),(.012,0)]),'north.kml'),
        'lower':(kml([(0,0),(.005,.001),(.012,0)]),'south.kml')})
    assert response.status_code == 202
    jid = response.json['id']
    original = manager.folder(jid)
    retry_url = '/api/kml-jobs/'+jid+'/retry'
    assert client.post(retry_url).status_code == 409
    state = read_json(original/'job.json')
    state['status'] = 'interrupted'
    write_json(original/'job.json', state)
    write_json(original/'revisions/description/saved.json', {'text':'人工修订'})
    (original/'output/report.pdf').write_bytes(b'original')
    manager.base['llm']['model_id'] = 'new-model'
    retry = client.post(retry_url)
    assert retry.status_code == 202
    new_id = retry.json['id']
    assert new_id != jid
    new = manager.folder(new_id)
    new_config = read_json(new/'config.json')
    assert new_config['llm']['model_id'] == 'new-model'
    assert new_config['output_dir'] == str(new/'output')
    assert read_json(new/'job.json')['retry_of'] == jid
    assert read_json(new/'job.json')['project_id'] == 'project-a'
    assert read_json(new/'job.json')['project_version'] == 'v2'
    for side in ('upper','lower'):
        old_record = read_json(original/'output'/side/'response.json')
        new_record = read_json(new/'output'/side/'response.json')
        assert new_record['sha256'] == old_record['sha256']
        assert str(new/'output'/side) in new_record['source']
    assert not (new/'revisions').exists()
    assert not (new/'output/report.pdf').exists()
    assert read_json(original/'revisions/description/saved.json')['text'] == '人工修订'
    assert (original/'output/report.pdf').read_bytes() == b'original'
    assert client.post(retry_url).json['id'] == new_id
    assert manager.pool.submit.call_count == 2
    # Once that attempt has ended, another retry may be created.
    followup = read_json(new/'job.json')
    followup['status'] = 'failed'
    write_json(new/'job.json', followup)
    assert client.post(retry_url).json['id'] != new_id


def test_upload_errors_are_actionable_json(tmp_path):
    config = tmp_path/'config.json'
    config.write_text(json.dumps({'output_dir':str(tmp_path/'missing')}))
    app = create_app(config, tmp_path/'jobs', authenticated=False)
    client = app.test_client()
    missing = client.post('/api/kml-jobs', data={})
    assert missing.status_code == 400 and '地图快照' in missing.json['error']
    assert not list((tmp_path/'jobs').iterdir())
    assert client.post('/api/kml-jobs', data=b'x'*(6*1024*1024)).status_code == 413
    oversized = client.post('/api/kml-jobs', data=b'x'*(6*1024*1024))
    assert '大小限制' in oversized.json['error']
    invalid = client.get('/api/unknown')
    assert invalid.status_code == 404 and invalid.json['error']
