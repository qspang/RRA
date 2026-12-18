"""Loopback report jobs: durable status, subprocess isolation, cancellation, downloads."""
import argparse
import json
from .workspace_session import account_snapshot, register_gateway
from concurrent.futures import ThreadPoolExecutor
import copy
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import threading
import uuid
from datetime import datetime
from flask import Flask,request,jsonify,send_file,abort
from werkzeug.exceptions import HTTPException
from .io import read_json,read_report_config,write_json, config_root, file_hash
from .planner import planner_status
from .workbench_cases import is_report_case, project_binding


def absolute_config(config,root):
    config=copy.deepcopy(config)
    config['project_root']=str(root.resolve())
    for key in ('dataset','reference_pdf','admin_boundary','output_dir'):
        if config.get(key):config[key]=str((root/config[key]).resolve())
    if config.get('soffice') and '/' in config['soffice']:
        config['soffice']=str((root/config['soffice']).resolve())
    for section in ('llm','vlm'):
        if config.get(section,{}).get('credential_file'):
            config[section]['credential_file']=str((root/config[section]['credential_file']).resolve())
    agents=config.get('agents',{})
    for key in ('dem_path','planner_source','supplemental_file','output_dir'):
        if agents.get(key):agents[key]=str((root/agents[key]).resolve())
    for value in agents.values():
        if isinstance(value,dict) and value.get('llm',{}).get('credential_file'):
            value['llm']['credential_file']=str((root/value['llm']['credential_file']).resolve())
    for item in config.get('photos',[])+config.get('materials',[])+config.get('supplemental_layers',[]):item['path']=str((root/item['path']).resolve())
    # Supplemental source_file values are relative to its original config root.
    if agents.get('supplemental_file'):
        data=read_json(agents['supplemental_file'])
        def resolve(value):
            if isinstance(value,dict):
                return {k:str((root/v).resolve()) if k=='source_file' and v else resolve(v) for k,v in value.items()}
            if isinstance(value,list):return [resolve(v) for v in value]
            return value
        config['_resolved_supplement']=resolve(data)
    return config


def completed_planner_archive(folder):
    """Recover the exact two routes of a terminal attempt, if solving finished."""
    output = folder/'output'
    manifest = output/'route_generation.json'
    if not manifest.is_file():
        return None
    result = read_json(manifest)
    if result.get('status') != 'completed':
        return None
    resolved = folder/'config.resolved.json'
    config = read_json(resolved if resolved.is_file() else folder/'config.json')
    schemes = config.get('schemes', [])
    selected = result.get('selected', [])
    if ([s.get('id') for s in schemes] != ['upper','lower'] or
            [s.get('id') for s in selected] != ['upper','lower']):
        raise ValueError('归档中的南北方案不完整，请核对原任务或新建坐标案例。')
    for name in ('map.json','map.raw.json.gz','upper/request.json','lower/request.json'):
        if not (output/name).is_file():
            raise ValueError('规划归档缺少 '+name+'，请补齐原任务资料或新建坐标案例。')
    for item in selected:
        response = output/item['id']/'response.json'
        if not response.is_file() or file_hash(response) != item.get('response_sha256'):
            raise ValueError('规划响应缺失或校验值已变化，请核对原任务或新建坐标案例。')
    return schemes


class JobManager:
    def __init__(self,config_path,root):
        self.config_path=Path(config_path).resolve();self.base=absolute_config(read_report_config(self.config_path),config_root(self.config_path))
        self.root=Path(root).resolve();self.root.mkdir(parents=True,exist_ok=True)
        self.pool=ThreadPoolExecutor(max_workers=1);self.lock=threading.RLock();self.processes={}
        for path in self.root.glob('*/job.json'):
            state=read_json(path)
            if state['status'] in ('queued','running','cancelling'):
                state.update(status='interrupted',reason='服务重启，未冒称旧任务仍在运行');write_json(path,state)

    def folder(self,jid):
        try:
            if uuid.UUID(jid).hex!=jid:raise ValueError()
        except (ValueError,AttributeError):raise ValueError('任务ID无效')
        return self.root/jid

    def state(self,jid):
        folder=self.folder(jid);state=read_json(folder/'job.json')
        progress=folder/'output/report_job.json'
        if progress.exists():state['progress']=read_json(progress)
        artifacts=[]
        for path in (folder/'output').rglob('*'):
            if path.is_file() and path.suffix.lower() in ('.docx','.pdf','.txt'):
                artifacts.append({'name':str(path.relative_to(folder/'output')),'bytes':path.stat().st_size})
        state['artifacts']=artifacts;return state

    def submit(self,payload, *, retry_of=None, case_id=None, base=None):
        if not isinstance(payload,dict) or set(payload)-{'start','end','replan','projectId','projectVersion','projectGeneration','caseName'}:
            raise ValueError('坐标任务参数无效')
        with self.lock:
            config=copy.deepcopy(self.base if base is None else base)
            credentials=copy.deepcopy(self.model_settings.saved) if hasattr(self, 'model_settings') else None
        import math
        for kind in ('start','end'):
            point=payload.get(kind,config.get(kind))
            if not isinstance(point,list) or len(point)!=2 or any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) for v in point):
                raise ValueError(kind+'必须为两个有限数值的本地地图坐标')
            config[kind]=point
        if config['start']==config['end']:raise ValueError('起终点不能相同')
        if 'replan' in payload and not isinstance(payload['replan'],bool):raise ValueError('replan须为布尔值')
        replan=payload.get('replan',False) or any(config[k]!=self.base.get(k) for k in ('start','end'))
        binding = project_binding(payload)
        title = payload.get('caseName', '')
        if not isinstance(title,str) or len(title)>100:
            raise ValueError('案例名称最多100个字符')
        if not replan and (binding['project_id'] or title):
            raise ValueError('工程坐标案例须启用重新规划')
        prior = self.folder(retry_of) if retry_of else None
        archived = completed_planner_archive(prior) if prior else None
        if replan and archived is None:
            availability = planner_status(config.get('planner_url'))
            if availability['state'] != 'ready':
                abort(503, description=availability['message']+' 可继续导入已有 KML/JSON 方案。')
        if replan:
            # A newly solved corridor has no verified association with the seed case's surveys.
            config.update(route_source='planner',project_title=title.strip() or '坐标规划线路案例',
                          start_name='线路起点',end_name='线路终点',photos=[],materials=[])
            agents = config.setdefault('agents',{})
            agents.update(enabled=['route_description','route_comparison','route_compliance'],supplemental_file=None)
            agents.setdefault('assembly',{}).update(enabled=True,scheme_id=None,include_candidate_books=False)
            agents['assembly'].pop('section_notes',None)
            config.pop('_resolved_supplement',None)
        jid=uuid.uuid4().hex;folder=self.folder(jid);out=folder/'output';out.mkdir(parents=True)
        try:
            config['output_dir']=str(out);config.setdefault('agents',{})['output_dir']=str(out/'agents')
            if '_resolved_supplement' in config:
                write_json(folder/'supplement.json',config.pop('_resolved_supplement'))
                config['agents']['supplemental_file']=str(folder/'supplement.json')
            if replan and archived is None:
                config['schemes']=[];config.setdefault('route_generation',{}).update(enabled=True,resolved=False)
            else:
                seed = prior/'output' if archived is not None else Path(self.base['output_dir'])
                if archived is not None:
                    config['schemes'] = archived
                    config['route_generation'] = dict(config.get('route_generation',{}),enabled=False,resolved=True)
                for name in ('map.json','map.raw.json.gz','health.json','route_generation.json'):
                    if (seed/name).exists():shutil.copy2(seed/name,out/name)
                for scheme in config['schemes']:
                    (out/scheme['id']).mkdir()
                    for name in ('request.json','response.json'):shutil.copy2(seed/scheme['id']/name,out/scheme['id']/name)
            if hasattr(self, 'model_settings'):
                self.model_settings.snapshot(config, folder, credentials)
            write_json(folder/'config.json',config)
            state = dict(id=jid,status='queued',replan=replan and archived is None,account=account_snapshot())
            if replan:
                if archived is not None:
                    state['planning_reused_from'] = retry_of
                state.update(binding,source='planner',case_id=case_id or jid,retry_of=retry_of,
                             title=config['project_title'],routes=[],created_at=datetime.now().astimezone().isoformat())
            write_json(folder/'job.json',state)
            self.pool.submit(self.run,jid)
        except Exception:
            shutil.rmtree(folder)
            raise
        return jid

    def run(self,jid):
        folder=self.folder(jid)
        with self.lock:
            state=read_json(folder/'job.json')
            if state['status']=='cancelled':return
            state['status']='running';write_json(folder/'job.json',state)
            stream=(folder/'output/workflow.log').open('w')
            try:
                process=subprocess.Popen([sys.executable,'-m','road_description','--config',str(folder/'config.json')],
                    env={**os.environ,"PYTHONFAULTHANDLER":"1","RRA_USAGE_ACCOUNT":json.dumps(state.get("account")),"RRA_USAGE_JOB":jid},
                    cwd=Path(__file__).resolve().parents[1],stdout=stream,stderr=subprocess.STDOUT,start_new_session=True)
            except Exception as exc:
                stream.close()
                state.update(status='failed',error_type=type(exc).__name__,failure_reason='无法启动报告进程')
                write_json(folder/'job.json',state)
                return
            self.processes[jid]=process
        code=process.wait();stream.close()
        with self.lock:
            self.processes.pop(jid,None);state=read_json(folder/'job.json')
            progress=read_json(folder/'output/report_job.json') if (folder/'output/report_job.json').exists() else {}
            state.update(exit_code=code,status='cancelled' if state['status']=='cancelling' else
                         'completed' if code==0 and progress.get('stage')=='completed' else 'review_required' if code==2 else 'failed')
            if state['status']=='failed':
                state['failure_reason'] = progress.get('error') or f'报告进程退出（退出码 {code}），请查看任务日志。'
            selection=folder/'output/recommendation.json'
            if selection.is_file():
                state['recommended_scheme_id']=read_json(selection)['recommended_scheme_id']
            generation = folder/'output/route_generation.json'
            if state.get('source') == 'planner' and generation.is_file():
                result = read_json(generation)
                state['routes'] = [dict(id=r['id'],name=r['name'],km=r['length_m']/1000) for r in result.get('selected',[])]
                if result.get('reason') and state['status']=='failed':
                    state['failure_reason'] = result['reason']
            write_json(folder/'job.json',state)

        if is_report_case(state) and state['status'] in ('completed', 'review_required') and self.root.name == 'workbench_jobs':
            from .report_files import publish_workbench_files
            try:
                publish_workbench_files(folder)
            except OSError as exc:
                print(f'[成稿目录] 复制成稿文件失败：{exc}', flush=True)

    def cancel(self,jid):
        with self.lock:
            folder=self.folder(jid);state=read_json(folder/'job.json')
            if state['status']=='queued':state['status']='cancelled'
            elif state['status']=='running':
                state['status']='cancelling';process=self.processes.get(jid)
                if process and process.poll() is None:
                    try:os.killpg(process.pid,signal.SIGTERM)
                    except ProcessLookupError:pass
                    def force():
                        if process.poll() is None:
                            try:os.killpg(process.pid,signal.SIGKILL)
                            except ProcessLookupError:pass
                    timer=threading.Timer(5,force);timer.daemon=True;timer.start()
            write_json(folder/'job.json',state)
        return state


def create_app(config_path,job_root, *, authenticated=True):
    app=Flask(__name__);app.config['MAX_CONTENT_LENGTH']=5*1024*1024
    app.config['WORKSPACE_AUTH'] = authenticated
    from .startup import print_startup_notices
    manager=JobManager(config_path,job_root);app.extensions['reports']=manager
    from .model_settings import register_model_settings
    register_model_settings(app, manager)
    print_startup_notices(manager.base, config_root(config_path))
    from .workbench_api import register
    register(app, manager)
    @app.before_request
    def protect():
        if request.endpoint=='submit' and (request.content_length or 0)>16384:abort(413)
        if request.host.split(':')[0] not in ('127.0.0.1','localhost','[::1]'):abort(403)
        if request.method not in ('GET','HEAD','OPTIONS') and request.headers.get('Origin'):
            from urllib.parse import urlparse
            if urlparse(request.headers['Origin']).netloc!=request.host and request.headers['Origin']!=os.environ.get('RRA_PUBLIC_ORIGIN'):abort(403)
        if request.endpoint=='upload':request.max_content_length=13*1024*1024
        if request.endpoint=='workspace_api':request.max_content_length=15*1024*1024
    if authenticated:
        register_gateway(app)
    @app.errorhandler(ValueError)
    def invalid(exc):return jsonify(error=str(exc)),400
    @app.errorhandler(FileNotFoundError)
    def missing(exc):return jsonify(error='任务或文件不存在'),404
    @app.errorhandler(HTTPException)
    def http_error(exc):
        if not request.path.startswith('/api/'):
            return exc
        messages = {400:'请求内容无效，请检查填写内容。', 403:'当前请求没有访问权限。',
                    404:'接口、任务或文件不存在。', 405:'此操作不支持当前请求方式。',
                    413:'上传内容超过大小限制，请缩小文件后重试。',
                    415:'请求内容格式无效，请使用 JSON。', 500:'服务处理失败，请查看后台日志后重试。'}
        return jsonify(error=exc.description if exc.code in (409,503) else messages.get(exc.code, '服务请求失败，请稍后重试。')), exc.code
    @app.get('/api/health')
    def health():
        return jsonify(status='ok', job_workers=1, model_concurrency=15,
                       llm_concurrency=manager.base.get('llm', {}).get('max_concurrency', 15),
                       vlm_concurrency=manager.base.get('vlm', {}).get('max_concurrency', 15))
    @app.get('/api/planner/status')
    def planner_availability():
        return jsonify(planner_status(manager.base.get('planner_url'))), 200, {'Cache-Control':'no-store'}
    @app.post('/api/reports')
    def submit():
        jid=manager.submit(request.get_json(silent=True));return jsonify(id=jid,status='queued'),202
    @app.get('/api/reports/<jid>')
    def status(jid):return jsonify(manager.state(jid))
    @app.post('/api/reports/<jid>/cancel')
    def cancel(jid):return jsonify(manager.cancel(jid))
    @app.get('/api/reports/<jid>/log')
    def log(jid):
        path=manager.folder(jid)/'output/workflow.log'
        tail = ''
        if path.is_file():
            with path.open('rb') as stream:
                size = stream.seek(0, os.SEEK_END)
                stream.seek(max(0, size - 4*32000))
                tail = stream.read().decode('utf-8', errors='replace')[-32000:]
        return app.response_class(tail,mimetype='text/plain')
    @app.get('/api/reports/<jid>/files/<path:name>')
    def download(jid,name):
        if name in ('路径描述.docx','路径描述.pdf'):
            name='路径方案描述_联调样章'+Path(name).suffix
        root=manager.folder(jid)/'output';path=(root/name).resolve()
        if not path.is_relative_to(root) or path.suffix.lower() not in ('.docx','.pdf','.txt','.json','.csv','.png','.log','.jsonl'):abort(403)
        if not path.is_file():abort(404)
        inline_pdf = request.args.get('view') == '1' and path.suffix.lower() == '.pdf'
        download_name = '路径描述'+path.suffix if path.stem == '路径方案描述_联调样章' else path.name
        return send_file(path,as_attachment=not inline_pdf,download_name=download_name)
    @app.get('/coordinates')
    def coordinates():
        return (Path(__file__).parent/'service.html').read_text()

    @app.get('/')
    def index():
        if authenticated:
            from flask import redirect
            return redirect('/workbench' + (request.full_path if request.query_string else '/'))
        return (Path(__file__).parent/'service.html').read_text()
    return app


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--config',required=True);parser.add_argument('--jobs',default='outputs/report_jobs');parser.add_argument('--port',type=int,default=5010)
    parser.add_argument('--workbench',action='store_true',help='启动集成工作台并输出访问地址')
    args=parser.parse_args()
    if args.workbench:
        import logging
        from werkzeug.serving import make_server
        # Bind before opening the job store. A duplicate launch must not alter running jobs.
        with make_server('127.0.0.1',args.port,None,threaded=True) as server:
            server.app = create_app(args.config,args.jobs,authenticated=True)
            logging.getLogger('werkzeug').setLevel(logging.WARNING)
            print(f'http://127.0.0.1:{server.server_port}/workbench/#description',flush=True)
            server.serve_forever()
    else:
        create_app(args.config,args.jobs,authenticated=True).run(host='127.0.0.1',port=args.port,threaded=True)
