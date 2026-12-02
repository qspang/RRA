import threading

from flask import Flask, jsonify, request
from werkzeug.serving import make_server

from road_description.io import read_json, write_json
from road_description.service import create_app


def test_remote_planner_preflight_and_project_case(tmp_path, monkeypatch):
    planner = Flask('remote-planner')
    health = dict(status='ok')
    meta = dict(preprocess_mode=False)

    @planner.get('/api/health')
    def health_response():
        return jsonify(health)

    @planner.get('/api/map/meta')
    def map_response():
        if request.headers.get('Authorization') != 'Bearer test-token':
            return jsonify(error='access denied'), 401
        return jsonify(meta)

    config = tmp_path/'config.json'
    write_json(config,dict(start=[0,0],end=[2000,0],planner_url='http://unused.invalid',
                           output_dir='seed',agents={},llm={},vlm={}))
    payload = dict(replan=True,start=[100,0],end=[1900,0],projectId='工程甲',projectVersion='v1',caseName='坐标案例')
    with make_server('127.0.0.1',0,planner) as server:
        endpoint = f'http://127.0.0.1:{server.server_port}'
        monkeypatch.setenv('RRA_PLANNER_URL', endpoint+'/')
        monkeypatch.delenv('ROAD_PLANNER_TOKEN',raising=False)
        app = create_app(config,tmp_path/'jobs', authenticated=False)
        manager = app.extensions['reports']
        monkeypatch.setattr(manager.pool,'submit',lambda *args: None)
        client = app.test_client()
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            def status():
                return client.get('/api/planner/status').json['state']
            assert status()=='incompatible'
            health['tower_cost_model_version']='test'
            assert status()=='unauthorized'
            monkeypatch.setenv('ROAD_PLANNER_TOKEN','test-token')
            assert status()=='map_unavailable'
            assert client.post('/api/reports',json=payload).status_code==503
            assert not list(manager.root.iterdir())
            meta.update(preprocess_mode=True,map_cache_key='fixture')
            assert status()=='ready'
            response=client.post('/api/reports',json=payload)
            assert response.status_code==202
            jid=response.json['id']
            assert read_json(manager.folder(jid)/'config.json')['planner_url']==endpoint
            case_path='/api/kml-jobs/'+jid
            assert client.get(case_path).json['source']=='planner'
            assert client.get(case_path+'/project').json==dict(project_id='工程甲',project_version='v1')
            assert client.get('/api/kml-jobs/recent?projectId=工程乙&projectVersion=v1').json['ids']==[]
            assert client.get('/api/kml-jobs/recent?projectId=工程甲&projectVersion=v1').json['ids']==[jid]
            assert client.post('/api/reports/'+jid+'/cancel').json['status']=='cancelled'
            assert client.get(case_path).json['retry_requires_planner']
            retry=client.post(case_path+'/retry')
            assert retry.status_code==202
            attempt=client.get('/api/kml-jobs/'+retry.json['id']).json
            assert (attempt['case_id'],attempt['retry_of'],attempt['title'])==(jid,jid,'坐标案例')
            assert client.post(case_path+'/retry').json['id']==attempt['id']
        finally:
            server.shutdown()
            thread.join()
    assert status()=='unavailable'
    assert client.post('/api/reports',json=payload).status_code==503


def test_report_retry_after_planning_survives_offline_and_rejects_changed_geometry(tmp_path, monkeypatch):
    import uuid
    from road_description.io import archive_map, file_hash

    original = dict(start=[0,0],end=[2000,0],output_dir='seed',agents={},llm={},vlm={},
                    route_source='planner',route_generation={'enabled':True},schemes=[])
    config_path = tmp_path/'config.json'
    write_json(config_path, original)
    app = create_app(config_path,tmp_path/'jobs',authenticated=False)
    manager = app.extensions['reports']
    monkeypatch.setattr(manager.pool,'submit',lambda *args: None)
    def unexpected_probe(endpoint):
        raise AssertionError('完成求解后的报告重试不应连接规划器')
    monkeypatch.setattr('road_description.service.planner_status', unexpected_probe)
    jid = uuid.uuid4().hex
    folder = manager.folder(jid)
    out = folder/'output'
    write_json(folder/'job.json',dict(id=jid,source='planner',status='review_required',
                                     case_id=jid,project_id='A',project_version='v1',title='测试工程'))
    write_json(folder/'config.json', original)
    definitions = [dict(id='upper',waypoint=[1000,300]),dict(id='lower',waypoint=[1000,-300])]
    write_json(folder/'config.resolved.json', dict(original,schemes=definitions))
    archive_map(out,{'features':[]})
    selected = []
    for scheme in definitions:
        sid = scheme['id']
        write_json(out/sid/'request.json',dict(start_x=0,start_y=0,end_x=2000,end_y=0))
        write_json(out/sid/'response.json',dict(plan_run_id=sid,path=[[0,0],scheme['waypoint'],[2000,0]]))
        selected.append(dict(id=sid,response_sha256=file_hash(out/sid/'response.json')))
    write_json(out/'route_generation.json',dict(status='completed',selected=selected))
    client = app.test_client()
    def retry(parent):
        return client.post('/api/kml-jobs/'+parent+'/retry')
    parent = jid
    assert not client.get('/api/kml-jobs/'+parent).json['retry_requires_planner']
    for _ in range(2):
        result = retry(parent)
        assert result.status_code==202
        child = result.json['id']
        state = client.get('/api/kml-jobs/'+child).json
        assert state['planning_reused_from']==parent and state['case_id']==jid and not state['replan']
        saved = read_json(manager.folder(child)/'config.json')
        assert saved['schemes']==definitions and not saved['route_generation']['enabled']
        for item in selected:
            assert file_hash(manager.folder(child)/'output'/item['id']/'response.json')==item['response_sha256']
        assert client.post('/api/reports/'+child+'/cancel').status_code==200
        parent = child
    write_json(manager.folder(parent)/'output/upper/response.json',{})
    before = set(manager.root.iterdir())
    result = retry(parent)
    assert result.status_code==400 and '校验值' in result.json['error']
    assert set(manager.root.iterdir())==before
