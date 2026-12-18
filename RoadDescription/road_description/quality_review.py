"""Post-render fact checks and concurrent LLM/VLM review of actual documents."""
import base64
from collections import defaultdict
from pathlib import Path
from zipfile import ZipFile

from docx import Document
import pymupdf

from .io import read_json, write_json, file_hash
from .model_runtime import model_call, parallel_map, telemetry
from .facts import tunnel_mark
from .chapter_template import merged_intervals, distance_text
from .terminology import crossing_feature, internal_text
from .route_story import place


def collect_documents(out):
    facts_path=out/'route_facts.json'
    facts=read_json(facts_path) if facts_path.is_file() else {}
    count=1 if facts.get('recommendation',{}).get('recommended_scheme_id') else len(facts.get('schemes',[])) or 2
    route_sections=[f'3.3.{i+1}' for i in range(count)]
    documents=[{'id':'description','path':out/'路径方案描述_联调样章.docx','sections':route_sections}]
    job_path=out/'agents/agent_run.json'
    if job_path.exists():
        job=read_json(job_path)
        for agent,info in job['results'].items():
            result=read_json(info['result_json'])
            for index,item in enumerate(info['documents']):
                if any(Path(item['docx']).resolve()==Path(d['path']).resolve() for d in documents):
                    continue
                documents.append({'id':f'{agent}_{index}','path':Path(item['docx']),
                                  'sections':(['3.3',*route_sections,f'3.3.{count+1}'] if agent=='route_comparison' else result['agent']['sections'])})
    assembly=out/'agents/assembly/result.json'
    if assembly.exists():
        value=read_json(assembly)
        for item in value['documents']:
            documents.append({'id':'assembly_'+item['scheme_id'],'path':Path(item['docx']),'sections':value['sections']})
    return documents


def county_crossings(profile):
    """Pair each contiguous county change with the local village on either side."""
    from .administration import area_at
    county = profile.get("county") or {}
    village = profile.get("village") or {"runs": []}
    runs = county.get("runs", [])
    transitions = []
    for left, right in zip(runs, runs[1:]):
        if len(left["labels"]) != 1 or len(right["labels"]) != 1:
            continue
        at = right["start_m"]
        if abs(left["end_m"]-at) > .01:
            continue
        a, b = (county["areas"][r["labels"][0]]["name"] for r in (left,right))
        if a != b:
            transitions.append(dict(station_m=at, from_county=a, to_county=b,
                                    villages=list(dict.fromkeys(filter(None,
                                        (area_at(village, at-.01), area_at(village, at+.01)))))))
    return transitions


def segment_evidence(scheme):
    from .administration import area_at
    levels = scheme.get('administrative_profile') or {}
    return [dict(segment, start_areas={level:area_at(profile,segment['start_m'])
                 for level,profile in levels.items() if isinstance(profile,dict) and 'runs' in profile and 'areas' in profile})
            for segment in scheme['segments']]


def area_totals(events):
    """Give reviewers the same measured interval union used by route prose."""
    groups = defaultdict(list)
    for event in events:
        if event['relation'] == 'traverse' and not crossing_feature(event['category']):
            groups[event['label']].append(event)
    totals = []
    for label, records in groups.items():
        intervals = merged_intervals(records)
        length = sum(hi-lo for lo,hi in intervals)
        totals.append(dict(label=label, interval_count=len(intervals), length_m=length,
                           display_length=distance_text(length), intervals=intervals,
                           fact_ids=[event['fact_id'] for event in records]))
    return totals


def image_url(pix):
    return 'data:image/png;base64,'+base64.b64encode(pix.tobytes('png')).decode()


def empty_body_pages(pdf):
    """Ignore the running header/footer: those alone do not make a report page."""
    empty=[]
    for index,page in enumerate(pdf):
        lower,upper=75,page.rect.height-65
        text=any(lower<(b[1]+b[3])/2<upper and b[4].strip() for b in page.get_text('blocks') if b[6]==0)
        images=any(lower<(i['bbox'][1]+i['bbox'][3])/2<upper for i in page.get_image_info())
        if not text and not images:empty.append(index+1)
    return empty


def check_review_consistency(config, result):
    """Reject self-contradictory review labels, preserving both model opinions."""
    blocking=[i for i,x in enumerate(result['issues']) if x['severity']=='blocking']
    if not blocking:return result,None
    decision,usage=model_call(dict(config,_purpose='review_consistency'),[
        {'role':'system','content':'你复核校对意见自身的逻辑一致性，不审批线路、不重新评判工程风险。仅当某条blocking意见的描述本身明确认定成稿准确、如实披露、不构成错误时，判为self_contradictory；若已承认事实/数值准确，仅建议重复提示、换表头、增加脚注或避免读者可能误解，判为suggestion_only（降为minor，保留建议）；如果指出真实错误数值、冒称合规或未披露实际冲突，或仍不确定，必须保留为coherent。不得因为缺工程资料就认定校对意见错误。按输入blocking索引逐一返回JSON：{"decisions":[{"index":0,"classification":"self_contradictory、suggestion_only或coherent","reason":"引述该条意见中自相矛盾的具体词句，或保留原因"}]}。'},
        {'role':'user','content':__import__('json').dumps({'review':result,'blocking_indices':blocking},ensure_ascii=False)}])
    rows=decision.get('decisions',[])
    if len(rows)!=len(blocking) or {x.get('index') for x in rows}!=set(blocking):
        raise ValueError('审阅一致性复核未逐项返回有效索引')
    if any(x.get('classification') not in ('self_contradictory','suggestion_only','coherent') or not x.get('reason') for x in rows):
        raise ValueError('审阅一致性复核格式无效')
    removed={x['index'] for x in rows if x['classification']=='self_contradictory'}
    import copy
    revised=copy.deepcopy(result);revised['issues']=[x for i,x in enumerate(result['issues']) if i not in removed]
    for old_index,issue in enumerate(result['issues']):
        if any(x['index']==old_index and x['classification']=='suggestion_only' for x in rows):
            next(x for x in revised['issues'] if x['description']==issue['description'])['severity']='minor'
    revised['verdict']='needs_review' if any(x['severity']=='blocking' for x in revised['issues']) else 'pass'
    return revised,{'original_review':result,'decisions':rows,'usage':usage,
                    'scope':'仅复核校对意见自身是否自相矛盾；未改变报告内容、几何冲突或工程状态'}


def repeat_evidence(fact, draft):
    """Pair separate published visits, excluding lane duplicates and tunnels."""
    events = {e['fact_id']:e for e in fact['events']}
    visits, pairs = {}, []
    for entry in draft.get('candidates', []):
        for item in entry.get('outline', []):
            if item['kind'] not in ('cross', 'repeat'):
                continue
            for ref in item['fact_ids']:
                e = events[ref]
                key = (e['category'], e.get('name') or e['label'])
                point = dict(fact_id=ref, label=e['label'], station_m=e['start_m'],
                             place=place(fact, e['start_m']))
                if item['kind'] == 'repeat':
                    prev = visits.get(key)
                    if prev is None or point['station_m'] - prev['station_m'] < 1500:
                        raise ValueError('再次跨越缺少相互独立的前后事件')
                    pairs.append(dict(previous=prev, current=point))
                visits[key] = point
    return pairs


def document_evidence(evidence, document_id):
    # A description chapter is not a compliance decision; avoid asking the model
    # to treat unrelated JSON findings as statements in that document.
    if document_id == 'description':
        scoped={k:evidence[k] for k in ('schemes','presentation') if k in evidence}
        if evidence.get('recommended_scheme_id'):
            scoped['schemes']=[s for s in scoped['schemes'] if s['id']==evidence['recommended_scheme_id']]
        return scoped
    if document_id.startswith('route_compliance_'):
        sid=list(evidence.get('compliance',{}))[int(document_id.rsplit('_',1)[1])]
        return {'schemes':[x for x in evidence['schemes'] if x['id']==sid],
                'compliance':{sid:evidence['compliance'][sid]},
                'document_scope':{'scheme_id':sid,'note':'本分册只描述此方案，不要求披露其他方案内容'},
                **({'presentation':evidence['presentation']} if 'presentation' in evidence else {})}
    if document_id.startswith('route_comparison'):

        return {k:v for k,v in evidence.items() if k != 'compliance'}
    return evidence


def review_reports(config, out, retry_ids=None):
    out=Path(out);folder=out/'quality_review';folder.mkdir(parents=True,exist_ok=True)
    prior=read_json(out/'quality_review.json') if retry_ids is not None else None
    facts=read_json(out/'route_facts.json')
    comparisons=out/'agents/route_comparison/result.json'
    compliance=out/'agents/route_compliance/result.json'
    evidence={'schemes':[{'id':s['id'],'name':s['name'],'metrics':s['metrics'],
                          'administrative_profile':s.get('administrative_profile',{}),'counties':s['counties'],'villages':s.get('villages',[]),'admin_complete':s['admin_complete'],
                          'segments':segment_evidence(s),'terrain':s.get('terrain',[]),'nearby_landmarks':s.get('nearby_landmarks',[]),'physical_parallel':s.get('physical_parallel',[]),
                          'turns':s.get('turns',[]),'departure_direction':s.get('departure_direction'),'endpoint_sites':s.get('endpoint_sites',{}),'design_profile':s.get('design_profile',{}), 'shared_ends':s.get('shared_ends',{}),
                          'area_totals':area_totals(s['events']),
                          'display_values':{'description_length_km':f"{s['metrics']['length_m']/1000:.1f}",
                                            'description_straight_km':f"{s['metrics']['straight_distance_m']/1000:.1f}",
                                            'description_tortuosity':f"{s['metrics']['tortuosity']:.3f}",
                                            'comparison_length_km':f"{s['metrics']['length_m']/1000:.3f}",
                                            'comparison_tortuosity':f"{s['metrics']['tortuosity']:.3f}"},
                          'events':[dict({k:e.get(k) for k in ('fact_id','label','category','start_m','end_m','length_m','relation','tunnel','source_uids')},tunnel_is_true=tunnel_mark(e.get('tunnel')),start_place=place(s,e['start_m'])) for e in s['events']]}
                         for s in facts['schemes']]}
    if config.get('report_style')=='reference':
        evidence['presentation']={'style':'reference','scope':'正文按参考报告介绍主要道路、电力线、铁路、河流和生态范围；普通乡道、小路、技术明细留在JSON/CSV，正文无需逐项复述。crossings中presentation_included=false的事件不计入正文主要跨越数；同图幅可涵盖多个临近事件，不代表同一工程跨越档。未在正文重复辅助指标或每个事件不是事实错误。'}
    evidence['recommended_scheme_id']=facts.get('recommendation',{}).get('recommended_scheme_id')
    if comparisons.exists():
        result=read_json(comparisons)
        redlines={sid:{'all_redline_union_m':row['ecological_redline_length_m'],
                      'by_feature_name_union_m':row.get('ecological_redline_by_name_m',{})}
                  for sid,row in result.get('measurements',{}).items()}
        evidence['comparison']={'redline_lengths_by_scheme':redlines,'duplicate_geometries':facts.get('comparison',{}).get('duplicate_geometries',[]),'matrix':result['matrix'],'recommendation':result['recommendation'],'specialists':result.get('specialists',{}),'coverage':result.get('coverage',[])}
    if compliance.exists():
        result=read_json(compliance)
        evidence['compliance']={k:{'status':v['status'],'checks':v['checks'],'redline':v.get('redline',{}),
                                    'missing':v['missing'],'agreements':v['agreements'],
                                    'demolition':v['demolition'],'forestry':v['forestry'],'ecology_opinion':v.get('ecology_opinion'),
                                    'ecology':v.get('ecology',[]),'ecology_context':v.get('ecology_context',[]),'crossings':v['crossings']}
                                for k,v in result['schemes'].items() if result.get('selection') not in result['schemes'] or k==result['selection']}
    if evidence['recommended_scheme_id']:
        # Keep every original measurement on disk. Limit the review request to
        # facts behind printed sections so 3–6 alternatives fit in context.
        from .presentation import published_crossing
        for item in evidence['schemes']:
            item['county_crossings']=county_crossings(item.get('administrative_profile') or {})
            item['events']=[e for e in item['events'] if published_crossing(e) or e['relation']=='traverse']
            for turn in item['turns']:
                turn.pop('excluded',None)
                turn['turn_place']=place(item,turn['start_m'])
                turn['objects']=[dict({k:o.get(k) for k in ('label','side','basis','source_uid','station_m','distance_m','chord_inside_m','short_chord_inside_m')},
                    approach_side=o.get('incoming',{}).get('side'),departure_side=o.get('outgoing',{}).get('side'))
                    for o in turn['objects'] if 'selected_uid' not in turn or o['source_uid']==turn['selected_uid']]
            if item['id']!=evidence['recommended_scheme_id']:
                for key in ('turns','events','segments','area_totals','villages','shared_ends','physical_parallel','nearby_landmarks','terrain'):
                    item.pop(key,None)
        evidence.get('comparison',{}).pop('coverage',None)
        for value in evidence.get('compliance',{}).values():
            value['crossings']=[{k:e.get(k) for k in ('label','category','admin_location','start_m','design','angle_status')}
                                for e in value['crossings'] if e.get('presentation_included')]
            value['checks']=[dict(topic=e['topic'],status=e['status']) for e in value['checks'] if e['status']=='conflict']
            value['missing']=[issue for issue in value['missing'] if '_CROSS_' not in issue]
    modes=read_json(out/'narrative.json')
    from .route_writer import validate_draft
    for fact,item in zip(facts['schemes'], evidence['schemes']):
        draft=modes[fact['id']]
        if draft.get('candidates'):
            validate_draft(draft)
            if fact['id']==evidence['recommended_scheme_id']:
                from .route_detail import cited_details
                item.update(cited_details(fact,draft))
                item['repeat_crossings']=repeat_evidence(fact, draft)
    expected = [s.get('name') for s in config['schemes']]
    names = [s['name'] for s in facts['schemes']]
    names_ok = names == expected if all(expected) else set(names) == {'北方案','南方案'}
    checks=[{'check':'all_named_schemes','passed':len(names)>=2 and len(set(names))==len(names) and names_ok},
            {'check':'description_real_model','passed':all(v['mode'] in ('llm_authored','llm_constrained') for v in modes.values()) if config.get('llm',{}).get('enabled') else True}]
    if comparisons.exists():
        r=read_json(comparisons)
        checks.append({'check':'comparison_real_model','passed':r['model']['mode']=='llm_constrained' and all(v['mode'] in ('llm_authored','llm_constrained') for v in r['descriptions'].values()) if config.get('llm',{}).get('enabled') else True})
    if compliance.exists():
        r=read_json(compliance)
        checks.append({'check':'compliance_real_model','passed':all(v['model']['mode']=='llm_constrained' for v in r['schemes'].values()) if config.get('llm',{}).get('enabled') else True})
    documents=[];jobs=[]
    ref=pymupdf.open(config['reference_pdf'])
    reference_style={'page_size_pt':[ref[min(3,len(ref)-1)].rect.width,ref[min(3,len(ref)-1)].rect.height],
                     'body_font':'SimSun / 宋体','body_size_pt':12,'line_spacing_pt':24,
                     'source_pages':[p for p in [4,6,17,23,24] if p<=len(ref)] or [1],
                     'reference_page_count':len(ref),
                     'reference_scope':'当前参考PDF仅包含停电补充页；其余章节按已有模板核查' if len(ref)<4 else '更新后的完整参考章节PDF（含停电补充页）',
                     'comparison_scope':'页面尺寸、声明字体、图表布局；新路线内容/图源/分页允许与参考不同'}
    max_pages=int(config.get('quality_review',{}).get('max_pages',24))
    count=0
    for document in collect_documents(out):
        path=document['path'];doc=Document(path)
        headings='\n'.join(p.text for p in doc.paragraphs)
        with ZipFile(path) as archive:
            xml=archive.read('word/document.xml').decode()
        section_ok=all(section in headings for section in document['sections'])
        winner = evidence.get('recommended_scheme_id')
        if winner in modes and document['id'].startswith(('description','route_comparison','assembly')):
            chapter = ''.join(headings.split())
            checks.append({'check':document['id']+'_shared_description',
                           'passed':all(''.join(p['text'].split()) in chapter for p in modes[winner]['paragraphs'])})
        checks.append({'check':document['id']+'_sections_and_fonts','passed':section_ok and '宋体' in xml and 'Times New Roman' in xml})
        pdf_path=path.with_suffix('.pdf');pdf=pymupdf.open(pdf_path)
        actual_text='\n'.join(page.get_text() for page in pdf)
        checks.append({'check': document['id']+'_pdf_relation_terms',
                       'passed': not internal_text(actual_text) and all(
                           not internal_text(pdf.metadata.get(key) or '') for key in ('title','subject','keywords'))})
        record={'id':document['id'],'docx':str(path),'pdf':str(pdf_path),'pages':len(pdf),
                'docx_sha256':file_hash(path),'pdf_sha256':file_hash(pdf_path),'tables':len(doc.tables)}
        documents.append(record)
        overflow=[]
        for n,page in enumerate(pdf):
            for block in page.get_text('dict')['blocks']:
                if block.get('type')!=0:continue
                for line in block['lines']:
                    for span in line['spans']:
                        x0,y0,x1,y1=span['bbox']
                        if x0 < -1 or y0 < -1 or x1>page.rect.width+1 or y1>page.rect.height+1:
                            overflow.append({'page':n+1,'bbox':[x0,y0,x1,y1]})
        checks.append({'check':document['id']+'_page_bounds','passed':not overflow,'details':overflow})
        empty=empty_body_pages(pdf)
        checks.append({'check':document['id']+'_no_empty_body_pages','passed':not empty,'details':empty})
        checks.append({'check':document['id']+'_reference_a4','passed':all(abs(page.rect.width-reference_style['page_size_pt'][0])<2 and abs(page.rect.height-reference_style['page_size_pt'][1])<2 for page in pdf)})
        if config.get('llm',{}).get('enabled'):
            text_limit = config.get('quality_review',{}).get('max_tokens',config['llm'].get('max_tokens',3000))
            jobs.append({'id':document['id']+'_text','kind':'text','config':dict(config['llm'],_purpose='review_text',max_tokens=text_limit),
                'messages':[{'role':'system','content':'你是输电线路报告事实校对员。仅核对提供的证据和成稿，不补造业务事实。路径正文和合规仅展示推荐方案，比选表列全方案。篇末路径长度与直线距离取一位小数，曲折系数和比选长度取三位。首末位置依据endpoint_sites及行政区，经确认的start_terminal和end_terminal优先于地物名称。沿线高低点看design_profile.elevation的highest_place和lowest_samples，风冰区看weather_zones.layers和by_county，县区长度按counties取两位小数。terrain列出山谷，nearby_landmarks只支持在最近位置按side从地物一侧经过，不代表避让。physical_parallel仅支持对应起止区段大致平行。再次跨越按repeat_crossings的previous和current核对两处里程、村名与地物，同一处双幅路面的两条记录和隧道不另计。县界变更按county_crossings逐次判断，区分首次进入与后续两次跨界，不能跳过中间区段。同一村可能多次进出，逐个跨越点按events.start_place和对应起始里程所在的行政区间判断，转角按turns.turn_place判断。side为实际线路位于地物的方位，只有shortcut支持描述绕行，转前、转后方位分别为approach_side、departure_side。continuation和nearby只支持按station_m在最近位置侧向经过，不能推断设计意图。正文不逐项列出里程、次数、隧道、并行线统计和内部规则提示。以线路实际进入的敏感区、穿越长度和各专项结论为准。红线总长度使用all_redline_union_m，分项用by_feature_name_union_m，湿地公园等名称未含红线字样的对象也可能属于红线。返回纯JSON：{"verdict":"pass或needs_review","issues":[{"severity":"blocking或minor","description":"具体矛盾及位置"}],"summary":"简述"}。自然语言内部引用只能用中文「」或不加引号，不能有未转义的英文双引号。只判断document_text中的实际陈述，evidence中的JSON键值不是成稿原文。校对报告是否如实记录风险，不负责批准路线；报告包含真实规则冲突不是报告写错。不要求披露内部规则、跨越角阈值或复核用语。客观写明穿越对象并非宣告合规。证据冲突、错误数值、冒称已批准，以及成稿中明确出现的未完成、待做、人工复核、补资料指令或模板占位符均为blocking。正式写明计量依据、审批依据、反对意见或客观工程限制不属于占位。无实质问题时issues必须为空数组，正确、一致、允许的取整不得列为问题。'},
                            {'role':'user','content':__import__('json').dumps({'evidence':document_evidence(evidence,document['id']),'document_text':actual_text},ensure_ascii=False)}]})
        if config.get('quality_review',{}).get('vision') and config.get('vlm',{}).get('enabled'):
            for n,page in enumerate(pdf):
                if count>=max_pages:break
                count+=1
                page_limit = config.get('quality_review',{}).get('max_tokens',config['vlm'].get('max_tokens',3000))
                page_id=document['id']+f'_page_{n+1:02d}'
                if retry_ids is not None and page_id not in retry_ids:
                    # Keep all job IDs for validation, but do not rasterize unused pages.
                    jobs.append({'id': page_id})
                    continue
                zoom = 2.5 if retry_ids is not None else 1.6
                jobs.append({'id':page_id,'kind':'vision','config':dict(config['vlm'],_purpose='review_page',max_tokens=page_limit),
                    'messages':[{'role':'system','content':'你只检查一张实际Word预览页面的可读性，不审核工程内容完整性。检查明显文字重叠、裁切、无法阅读、图题与图片挤压；只报告眼睛能看到的问题。检查图内注记、表格、页眉页脚和正文是否出现未完成、待做、资料催办、人工复核等编写提示或占位符。仅对清晰可辨认的此类字样逐字引用并指出位置。不得根据模糊字形猜测文字，地图中的地名和地物类别是正常注记。GIS矢量图、留白、与别的报告不同的地名和页码都是允许的，不得要求卫星图/现场照片或复制其他报告的内容。返回JSON：{"verdict":"pass或needs_review","issues":[{"severity":"blocking或minor","description":"具体位置和可见问题"}],"summary":"简述"}。明显影响阅读的可见缺陷和明确的内部工作提示为blocking，真实工程限制及审批条件不是缺陷。裁切必须看到字形被页面边界或遮挡截断，不能根据语意猜测图题还应多几个字。同一章节分别列出各方案的同名表格是允许的，重复内容不属于视觉排版错误。'},
                                {'role':'user','content':[{'type':'text','text':f"请检查当前文档{document['id']}第{n+1}页的排版及可见编写提示。这是正式初步设计报告，目标为A4、宋体12pt正文、规范图题表头；参考PDF样式参数已由程序单独对照。不得根据照片数量推断工程资料完整性。只输出上述JSON对象。"},
                                  {'type':'image_url','image_url':{'url':image_url(page.get_pixmap(matrix=pymupdf.Matrix(zoom,zoom)))}}]}]})
        pdf.close()
    ref.close()
    def execute(job):
        try:
            result,usage=model_call(job['config'],job['messages'])
            if result.get('verdict') not in ('pass','needs_review') or not isinstance(result.get('issues'),list):
                raise ValueError('审阅响应格式无效')
            for issue in result['issues']:
                if issue.get('severity') not in ('blocking','minor') or not isinstance(issue.get('description'),str):
                    raise ValueError('审阅问题格式无效')
            consistency=None
            if job['kind']=='text':result,consistency=check_review_consistency(job['config'],result)
            value={'id':job['id'],'kind':job['kind'],'status':'completed','result':result,'usage':usage}
            if consistency:value['consistency_review']=consistency
        except Exception as exc:
            value={'id':job['id'],'kind':job['kind'],'status':'failed','error_type':type(exc).__name__}
        write_json(folder/(job['id']+'.json'),value)
        print('审阅完成',job['id'],value['status'],flush=True)
        return value
    print(f'[审阅] 本批 {len(jobs) if retry_ids is None else len(retry_ids)} 项，并发上限 {config.get("llm", {}).get("max_concurrency", 15)}。', flush=True)
    if retry_ids is not None:
        # Explicit targeted retry only; never reuse reviews after any document changes.
        if prior['documents'] != documents:
            raise ValueError('成稿哈希/页数已改变，不能仅重试部分审阅')
        wanted=set(retry_ids);known={j['id'] for j in jobs}
        if not wanted <= known:raise ValueError('重试审阅ID不存在')
        saved={r['id']:r for r in prior['reviews']}
        if any(j['id'] not in saved for j in jobs if j['id'] not in wanted):
            raise ValueError('缺少可复用的原审阅记录')
        history=folder/'history';history.mkdir(exist_ok=True)
        import time
        stamp=str(time.time_ns())
        write_json(history/('quality_review_'+stamp+'.json'),prior)
        fresh=parallel_map(execute,[j for j in jobs if j['id'] in wanted],config.get('llm',{}).get('max_concurrency',15))
        saved.update({r['id']:r for r in fresh});results=[saved[j['id']] for j in jobs]
    else:
        results=parallel_map(execute,jobs,config.get('llm',{}).get('max_concurrency',15))
    blocked=[r['id'] for r in results if r['status']=='completed' and any(i['severity']=='blocking' for i in r['result']['issues'])]
    failed=[r['id'] for r in results if r['status']!='completed']
    missing_pages=max(0,sum(d['pages'] for d in documents)-count)
    if config.get('quality_review',{}).get('vision') and config.get('vlm',{}).get('enabled'):
        checks.append({'check':'all_document_pages_reviewed','passed':missing_pages==0})
    result={'status':'passed' if all(c['passed'] for c in checks) and not blocked and not failed else 'needs_review',
            'checks':checks,'documents':documents,'reviews':results,'blocking_reviews':blocked,'failed_reviews':failed,
            'vision_pages_reviewed':count,'vision_pages_not_reviewed':missing_pages,
            'scope':'报告事实与可读性检查，不代替缺失的工程调查和正式审批',
            'reference_style':reference_style,
            'reference_pdf':config['reference_pdf'],'reference_pdf_sha256':file_hash(config['reference_pdf'])}
    write_json(out/'quality_review.json',result)
    model_log=out/('model_calls_review_retry.json' if retry_ids is not None else 'model_calls.json')
    if model_log.exists():
        import time
        history=out/'model_call_history';history.mkdir(exist_ok=True)
        write_json(history/(model_log.stem+'_'+str(time.time_ns())+'.json'),read_json(model_log))
    write_json(model_log,telemetry())
    return result
