"""Import supplied engineering routes into an isolated report job."""
import copy
import os
import re
from contextlib import ExitStack
from functools import lru_cache
from datetime import datetime
from pathlib import Path
import shutil
import uuid
from xml.etree.ElementTree import ParseError

from flask import abort, jsonify, redirect, request, send_from_directory
from shapely.geometry import LineString, Polygon
from werkzeug.datastructures import FileStorage

from .facts import canonical_path, label_schemes
from .io import file_hash, read_json, write_json
from .planner import report_scheme

from .report_files import GROUPS, job_groups
from .reviewed_book import task_reviewed_book


from .workbench_cases import case_record, is_report_case, project_binding
from .workspace_session import account_snapshot, case_project_generation, effective_case_owner, report_project_scopes


def submit_pair(manager, *, base=None, uploads=None, project=None, retry_of=None, case_id=None):
    project = request.form if project is None else project
    uploads = request.files if uploads is None else uploads
    binding = project_binding(project)
    named = hasattr(uploads, 'getlist') and uploads.getlist('routes')
    if named:
        if not 2 <= len(named) <= 6:
            raise ValueError('每组案例支持 2 至 6 条线路')
        labels = project.getlist('routeName')
        if not labels:
            labels = [Path(f.filename or '').stem for f in named]
        labels = [s.strip() for s in labels]
        if len(named)!=len(labels) or len(set(labels))!=len(labels) or any(
                not re.fullmatch(r'[\w\-（）() ·]{1,40}', name) for name in labels):
            raise ValueError('请为每条线路填写不同的方案名称（1至40个汉字、字母、数字或常用括号）')
        entries = [(f'route{i}',name,f) for i,(name,f) in enumerate(zip(labels,named),1)]
    else:
        entries = [(sid,name,uploads.get(sid)) for sid,name in [('upper','北方案'),('lower','南方案')]]
    case_name = project.get('caseName','').strip()
    if len(case_name)>100:
        raise ValueError('案例名称最多100个字符')
    with manager.lock:
        config = copy.deepcopy(manager.base if base is None else base)
        credentials = copy.deepcopy(manager.model_settings.saved) if hasattr(manager, 'model_settings') else None
    seed = Path(config['output_dir'])
    if any(not (seed/name).is_file() for name in ('map.json', 'map.raw.json.gz')):
        raise ValueError('缺少工程地图快照，请补齐配置中 output_dir 下的 map.json 和 map.raw.json.gz 后重新导入。')
    snapshot = read_json(seed/'map.json')
    jid = uuid.uuid4().hex
    folder = manager.folder(jid)
    out = folder/'output'
    out.mkdir(parents=True)
    try:
        routes = []
        config['route_source'] = 'kml'
        config['header_title'] = '输电线路候选路径报告'
        identical = True
        for sid, name, upload in entries:
            ext = Path(upload.filename or '').suffix.lower() if upload else ''
            if ext not in ('.kml','.json','.geojson'):
                raise ValueError('每条路线须为 KML 或线路 JSON 文件')
            target = out/sid
            target.mkdir()
            path = target/(name+ext)
            body = upload.read()
            if len(body) > 2*1024*1024 or not body:
                raise ValueError('每条路线文件须为非空 KML 或 JSON，最大 2 MB')
            path.write_bytes(body)
            record = dict(input_type='supplied_kml' if ext=='.kml' else 'supplied_geojson', source=str(path), sha256=file_hash(path))
            try:
                scheme = report_scheme(record, config, folder, snapshot)
                if len(scheme['path']) > 10000:
                    raise ValueError('每条路线最多支持一万个顶点')
                route = canonical_path(scheme, config.get('start') if not routes else routes[0]['path'][0])
            except (ParseError, IndexError, TypeError, OverflowError) as exc:
                raise ValueError('无法解析路线，请检查线路几何与经纬度坐标') from exc
            if not Polygon(snapshot['planning_bounds']).covers(route):
                raise ValueError(name+'超出当前工程规划地图范围')
            routes.append(dict(id=sid,path=list(route.coords)))
            write_json(target/'response.json',record)
            write_json(target/'request.json',{'source':str(path),'start_x':route.coords[0][0],'start_y':route.coords[0][1],
                                             'end_x':route.coords[-1][0],'end_y':route.coords[-1][1]})
            original = seed/sid/'response.json'
            identical = identical and original.exists() and read_json(original).get('sha256') == record['sha256']
        north = routes[0]
        definitions = [dict(id=sid,name=name) if named else dict(id=sid) for sid,name,_ in entries]
        label_schemes(routes, definitions)
        if not named and routes[0]['id'] != 'upper':
            raise ValueError('北方案位于南方案以南，请核对两个文件的选择顺序')
        config['schemes'] = definitions
        config['start'],config['end'] = north['path'][0],north['path'][-1]
        config['route_generation'] = {'enabled':False}
        config['output_dir'] = str(out)
        agents = config['agents']
        agents.update(output_dir=str(out/'agents'),enabled=['route_description','route_comparison','route_compliance'])
        agents.setdefault('assembly',{}).update(enabled=True,scheme_id=None,include_candidate_books=False)
        config.pop('_resolved_supplement',None)
        if not identical:
            config.update(project_title='多方案候选线路工程' if named else '南北候选线路工程',start_name='线路起点',end_name='线路终点',photos=[],materials=[])
            agents['supplemental_file']=None
            agents['assembly'].pop('section_notes',None)
        if case_name:
            config['project_title'] = case_name
        for name in ('map.json','map.raw.json.gz'):
            shutil.copy2(seed/name,out/name)
        if (seed/'tiles').is_dir():
            shutil.copytree(seed/'tiles',out/'tiles')
        if hasattr(manager, 'model_settings'):
            manager.model_settings.snapshot(config, folder, credentials)
        write_json(folder/'config.json',config)
        write_json(folder/'job.json',dict(id=jid,status='queued',account=account_snapshot(),**binding,source='kml',case_id=case_id or jid,retry_of=retry_of,created_at=datetime.now().astimezone().isoformat(timespec='microseconds'), title=config['project_title'],
            routes=[dict(id=r['id'],name=r['name'],km=LineString(r['path']).length/1000) for r in routes]))
        manager.pool.submit(manager.run,jid)
    except Exception:
        shutil.rmtree(folder)
        raise
    return jid


def retry_pair(manager, jid):
    # Serialize repeated clicks and preserve the original report and revisions.
    with manager.lock, ExitStack() as stack:
        folder = manager.folder(jid)
        job = read_json(folder/'job.json')
        if not is_report_case(job):
            raise ValueError('此任务没有可重新生成的线路案例。')
        if job['status'] not in {'failed', 'interrupted', 'cancelled', 'review_required'}:
            return jsonify(error='当前任务正在运行或已完成，无需重新生成。'), 409
        scopes = report_project_scopes()
        case_id,binding = case_record(manager,job)
        owner = effective_case_owner(binding,scopes)
        if owner != (binding.get('project_id',''),binding.get('project_version','')):
            abort(409, description='原工程已删除，请先将案例归入当前工程，再重新生成。')
        if job.get('retry_id'):
            followup = read_json(manager.folder(job['retry_id'])/'job.json')
            if followup['status'] in {'queued', 'running', 'cancelling'} and effective_case_owner(case_record(manager,followup)[1],scopes)==owner:
                return jsonify(id=followup['id'], status=followup['status']), 202
        config = read_json(folder/'config.json')
        for key in ('llm', 'vlm', 'quality_review'):
            if key in manager.base:
                config[key] = copy.deepcopy(manager.base[key])
        for name, options in manager.base.get('agents', {}).items():
            if isinstance(options, dict) and 'llm' in options:
                config.setdefault('agents', {}).setdefault(name, {})['llm'] = copy.deepcopy(options['llm'])
        if job.get('source') == 'planner':
            config['planner_url'] = manager.base.get('planner_url')
            next_id = manager.submit(dict(start=config['start'],end=config['end'],replan=True,
                                          caseName=job['title'],projectId=owner[0],projectVersion=owner[1]),
                                     retry_of=jid, case_id=case_id, base=config)
            job['retry_id'] = next_id
            write_json(folder/'job.json', job)
            return jsonify(id=next_id, status='queued'), 202
        named = any('name' in spec for spec in config['schemes'])
        from werkzeug.datastructures import MultiDict
        fields = MultiDict()
        fields.update({'projectId':owner[0],'projectVersion':owner[1],'caseName':job.get('title','')})
        uploads = MultiDict()
        for spec in config['schemes']:
            sid = spec['id']
            record = read_json(folder/'output'/sid/'response.json')
            path = Path(config.get('project_root', folder)) / record['source']
            uploads.add('routes' if named else sid, FileStorage(stack.enter_context(path.open('rb')), filename=path.name))
            if named:
                fields.add('routeName',spec['name'])
        next_id = submit_pair(manager, base=config, uploads=uploads, retry_of=jid, case_id=case_id,
                              project=fields)
        job['retry_id'] = next_id
        write_json(folder/'job.json', job)
        return jsonify(id=next_id, status='queued'), 202


@lru_cache(maxsize=64)
def result_preview(path, modified_ns, kind):
    data = read_json(path)
    if kind == 'quality':
        names={doc['id']:Path(doc['docx']).stem for doc in data.get('documents',[]) if doc.get('docx')}
        notes=[]
        for record in data.get('reviews',[]):
            source, _, page=record['id'].partition('_page_')
            label=names.get(source.removesuffix('_text'),source)
            if page: label+=f' 第{int(page)}页'
            if record.get('status')=='failed':
                notes.append({'source':label,'level':'failed','text':'审阅调用失败，请查看任务日志。'})
            for issue in (record.get('result') or {}).get('issues',[]):
                notes.append({'source':label,'level':issue.get('severity'),'text':issue.get('description','')})
        notes.extend({'source':'成稿校验','level':'blocking','text':check['check']}
                     for check in data.get('checks',[]) if not check['passed'])
        return dict(status=data['status'],failed=len(data.get('failed_reviews',[])),
                    blocking=len(data.get('blocking_reviews',[])),notes=notes)
    if kind == 'basemaps':
        return {k:sum(f.get('kind')==k for f in data) for k in ('vector_map','satellite_map')}
    if kind == 'description':
        return [[sid, v['paragraphs'][0]['text'].split('。')[0]+'。']
                for sid,v in data.items() if v.get('paragraphs')]
    if kind == 'comparison':
        fields = {'线路长度/km','海拔分布','穿越生态保护红线/km','重要跨越','重要交叉跨越'}
        return [row[:-1] for row in data['matrix']['rows'] if row[0] in fields]
    if kind == 'compliance':
        return [[s['name'],'推荐方案' if data.get('selection')==sid else '候选方案',
                 '、'.join(dict.fromkeys(c['category'] for c in s.get('crossings',[]) if c.get('presentation_included'))) or '—',
                 '、'.join(dict.fromkeys(e['label'] for e in s.get('ecology',[]) if e['inside_length_m']>.05)) or '—']
                for sid,s in data['schemes'].items() if data.get('selection') not in data['schemes'] or data['selection']==sid]
    return [dict(name=s['name'],km=round(s['metrics']['length_m']/1000,3),
                 counties=[item['name'] for item in s['counties']],tortuosity=round(s['metrics']['tortuosity'],3))
            for s in data['schemes']]


def register(app, manager):
    from .workbench_document import register_documents
    register_documents(app,manager,GROUPS)
    workbench = Path(__file__).resolve().parents[2]/'Workbench'
    dist = Path(__file__).resolve().parents[1]/'frontend_integration/route-planning-agent/dist'

    consultation_enabled = os.environ.get('RRA_ENABLE_CONSULTATION') == '1'
    consultation_assets = Path(__file__).resolve().parents[2]/'ConsultationLetters'/'dist'

    @app.get('/workbench/')
    def workspace():
        if app.config['WORKSPACE_AUTH']:
            return send_from_directory(workbench/'dist','index.html')
        if not (dist/'index.html').is_file():
            return '未安装 route-planning-agent 前端，请参阅 README。',503
        html = (dist/'index.html').read_text()
        if '/report-ui/routes.mjs' not in html:
            html = html.replace('</head>', '<link rel="stylesheet" href="/report-ui/style.css"></head>')
            html = html.replace('</body>', '<script type="module" src="/report-ui/routes.mjs"></script></body>')
        if consultation_enabled:
            html = html.replace('</body>', '<script type="module" src="/consultation-ui/rra-entry.mjs"></script></body>')
        return html

    if consultation_enabled:
        @app.get('/consultation-ui/rra-entry.mjs')
        def consultation_entry():
            return send_from_directory(consultation_assets, 'rra-entry.mjs', mimetype='text/javascript')

    @app.get('/workbench/<path:name>')
    def original_asset(name):
        folder, _, asset = name.partition('/')
        if folder in {'dist','modules','shared'} and asset:
            return send_from_directory(workbench/folder,asset)
        if app.config['WORKSPACE_AUTH']:
            # Older bookmarks can still download the public engineering input workbook.
            if folder=='assets':
                return send_from_directory(workbench/'modules/letters/assets',asset)
            if '/' not in name and (workbench/'dist'/name).is_file():
                return redirect('/workbench/dist/'+name)
            abort(404)
        return send_from_directory(dist,name)

    @app.get('/ConsultationLetters/dist/<name>')
    def letter_contract(name):
        # Browser and Node import the same project/letter data definitions.
        contracts = {'engine','letter-input-document','json-values','letter-search','letter-materials',
                     'letter-table','letter-rules','letters-core','letter-scenario'}
        if name not in {module+'.mjs' for module in contracts}:
            abort(404)
        return send_from_directory(consultation_assets,name)

    @app.get('/report-ui/<name>')
    def report_asset(name):
        if name not in {'reader.mjs','routes.mjs','style.css'}:
            abort(404)
        return redirect('/workbench/shared/reports/'+name)

    @app.get('/api/kml-jobs/recent')
    def recent():
        jobs = []
        for path in manager.root.glob('*/job.json'):
            job = read_json(path)
            if not is_report_case(job):
                continue
            case_id,binding = case_record(manager,job)
            if 'projectId' in request.args and effective_case_owner(binding,report_project_scopes()) != (
                    request.args['projectId'],request.args.get('projectVersion','')):
                continue
            created = job.get('created_at')
            if not created:
                progress = path.parent/'output/report_job.json'
                started = read_json(progress).get('started_at') if progress.is_file() else None
                stamp = datetime.fromisoformat(started) if started else datetime.fromtimestamp(path.stat().st_mtime)
                created = stamp.astimezone().isoformat(timespec='seconds')
            jobs.append(dict(id=job['id'], case_id=case_id, retry_of=job.get('retry_of'), routes=job.get('routes',[]), title=job.get('title'), status=job['status'], created_at=created,
                             has_facts=(path.parent/'output/route_facts.json').is_file(),
                             has_report=(path.parent/'output/agents/assembly/result.json').is_file()))
        jobs.sort(key=lambda job: datetime.fromisoformat(job['created_at']).timestamp(), reverse=True)
        if 'projectId' not in request.args:
            jobs = jobs[:30]
        return jsonify(ids=[job['id'] for job in jobs], jobs=jobs)

    @app.get('/api/kml-jobs/<jid>/project')
    def case_owner(jid):
        job=read_json(manager.folder(jid)/'job.json')
        if not is_report_case(job):
            abort(404)
        owner=effective_case_owner(case_record(manager,job)[1],report_project_scopes())
        return jsonify(project_id=owner[0], project_version=owner[1])

    @app.post('/api/kml-jobs/<jid>/project')
    def attach_case(jid):
        body = request.get_json() or {}
        owner = tuple(body.get(k) for k in ('projectId','projectVersion'))
        if not all(isinstance(v,str) and v.strip() and len(v)<=200 for v in owner):
            raise ValueError('请选择有效工程和版本')
        with manager.lock:
            path = manager.folder(jid)/'job.json'
            job = read_json(path)
            if not is_report_case(job):
                abort(404)
            generation = case_project_generation(owner)
            if body.get('projectGeneration') and body['projectGeneration']!=generation:
                abort(409, description='工程已重建，请重新选择工程。')
            case_id,binding = case_record(manager,job)
            existing = effective_case_owner(binding,report_project_scopes())
            if any(existing) and existing != owner:
                return jsonify(error='此案例已归入其他工程版本，请刷新列表。'),409
            write_json(manager.folder(case_id)/'case-project.json',dict(project_id=owner[0],project_version=owner[1],project_generation=generation))
        return jsonify(id=jid)

    @app.get('/api/kml-jobs/<jid>/letter-candidates')
    def letter_candidates(jid):
        from .letter_candidates import draft_matters
        folder = manager.folder(jid)
        job = read_json(folder/'job.json')
        if not is_report_case(job):
            abort(404)
        owner = effective_case_owner(case_record(manager,job)[1],report_project_scopes())
        if (app.config['WORKSPACE_AUTH'] and not owner[0]) or owner != (
                request.args.get('projectId',''),request.args.get('projectVersion','')):
            return jsonify(error='报告与当前工程或版本不一致，请切换到对应工程。'), 409
        path = folder/'output/route_facts.json'
        if not path.is_file():
            return jsonify(error='GIS 事实仍在生成，请稍后再导入。'), 409
        facts = read_json(path)
        return jsonify(job_id=jid, source_hash=file_hash(path),
                       schemes=[draft_matters(s, jid) for s in facts['schemes']])

    @app.get('/api/kml-jobs/<jid>/map')
    def overview(jid):
        folder = manager.folder(jid)
        if not is_report_case(read_json(folder/'job.json')):
            abort(404)
        return send_from_directory(folder/'output/figures','overview.jpg')

    @app.post('/api/kml-jobs')
    def upload():
        return jsonify(id=submit_pair(manager)),202

    @app.post('/api/kml-jobs/<jid>/retry')
    def retry(jid):
        return retry_pair(manager, jid)

    @app.get('/api/kml-jobs/<jid>')
    def state(jid):
        folder=manager.folder(jid)
        job=read_json(folder/'job.json')
        if not is_report_case(job):
            abort(404)
        job['case_id'],binding=case_record(manager,job)
        job['project_generation']=binding.get('project_generation')
        job['project_id'],job['project_version']=effective_case_owner(binding,report_project_scopes())
        out=folder/'output'
        if job.get('source') == 'planner' and job['status'] in {'failed','interrupted','cancelled','review_required'}:
            generation = out/'route_generation.json'
            job['retry_requires_planner'] = not generation.is_file() or read_json(generation).get('status') != 'completed'
        if (out/'recommendation.json').is_file():
            job['recommended_scheme_id']=read_json(out/'recommendation.json')['recommended_scheme_id']
        progress=out/'report_job.json'
        active=out/'agents/agent_run.json'
        groups={}
        for key,(plugin,stems) in job_groups(job).items():
            files=[]
            if (out/'agents'/plugin/'result.json').is_file() or (key=='description' and (out/'validation.json').is_file()):
                for stem in stems:
                    for ext in ('.pdf','.docx'):
                        name=stem+ext
                        if (out/name).is_file() and (out/name).stat().st_size:
                            files.append(name)
            groups[key]=files
        data=read_json(progress) if progress.exists() else {}
        previews={}
        for kind,name in [('description','narrative.json'),('comparison','agents/route_comparison/result.json'),
                          ('compliance','agents/route_compliance/result.json'),('summary','route_facts.json')]:
            path=out/name
            if path.is_file():
                previews[kind]=result_preview(path,path.stat().st_mtime_ns,kind)
        labels = {r['id']:r.get('name') for r in job.get('routes',[])}
        if 'description' in previews:
            previews['description'] = [[labels.get(sid) or {'upper':'北方案','lower':'南方案'}.get(sid,sid), text]
                                       for sid,text in previews['description'] if not job.get('recommended_scheme_id') or sid==job['recommended_scheme_id']]
        review_path = out/'quality_review.json'
        review = None
        if review_path.is_file():
            review = result_preview(review_path,review_path.stat().st_mtime_ns,'quality')
        book=task_reviewed_book(folder,out/(GROUPS['description'][1][0]+'.docx'),out/(job_groups(job)['assembly'][1][0]+'.docx'))
        error = job.get('failure_reason') or data.get('error')
        if not error and job['status']=='failed':
            error = '任务生成失败，请查看任务日志。'
        manifest=out/'figure_manifest.json'
        basemaps=result_preview(manifest,manifest.stat().st_mtime_ns,'basemaps') if manifest.is_file() else {}
        return jsonify(**job,basemaps=basemaps,review=review,reviewed_book=book,summary=previews.pop('summary',[]),previews=previews,has_map=(out/'figures/overview.jpg').is_file(),stage=data.get('stage'),error=error,active=read_json(active).get('active') if active.exists() else None,groups=groups)
