import csv

from shapely.geometry import LineString

from road_description.figures import draw_map
from ..common.gis import scheme_measurements, overlap_length
from ..common.report import heading, prose, table, organise, render_document
from ..common.supplement import survey, agreements, finite_quantity
from .profiles import crossing_profile
from ..common.specialists import specialist
from road_description.materials import approved_materials
from road_description.presentation import reference_style
from road_description.terminology import feature_label
from .reference_scenes import render_scenes


def crossing_conflict_note(item):
    if item.get('angle_status') != 'conflict':return None
    return (f"跨越角限制：{item['label']}（{item['event_id']}，K{item['start_m']/1000:.3f}）"
            f"的图上跨越角为{item['angle_deg']:.2f}°，低于当前系统规则阈值{item['minimum_angle_deg']:g}°。"
            "该项尚未满足当前规则。"
            "该角度按现有线位量取，设计跨越角以跨越断面图为准。")


def confirmed_designs(ctx, facts, crossings):
    result = []
    known = {uid for c in crossings for uid in c['source_uids']}
    for item in ctx.supplied(facts['id']).get('crossing_designs', []):
        ids = item.get('source_uids', [])
        if not ids or not set(ids).issubset(known):
            raise ValueError('跨越设计资料必须关联本路线有效的跨越source_uids')
        matches = [c for c in crossings if set(ids).intersection(c['source_uids'])]
        if item.get('chainage_m') is not None:
            station = finite_quantity(item['chainage_m'])
            matches = [c for c in matches if c['start_m']-1 <= station <= c['end_m']+1]
        if len(matches)!=1:
            raise ValueError('跨越设计须唯一关联事件；同一地物多次跨越时填写chainage_m，容差1m')
        evidence = ctx.evidence(item)
        if evidence['verified']:
            for key in ('span_m', 'tension_length_m', 'design_angle_deg'):
                if key in item:
                    finite_quantity(item[key])
            if item.get('design_angle_deg', 0) > 90:
                raise ValueError('设计跨越锐角须在0～90度之间')
        result.append({'input': item if evidence['verified'] else {'source_uids':ids},
                       'crossing_start_m': matches[0]['start_m'],
                       'status': 'confirmed_input' if evidence['verified'] else 'pending', 'evidence':evidence})
    return result


DESIGN_FIELDS = [('tower_arrangement','跨越方式（塔型排列）',''), ('span_m','跨越档距','m'),
                 ('tension_length_m','耐张段长度','m'), ('design_angle_deg','设计跨越角','°'),
                 ('clearance_note','净空说明',''), ('joint_note','导地线接头要求','')]


def design_missing(design):
    data = design['input'] if design and design['status']=='confirmed_input' else {}
    return [title for key,title,_ in DESIGN_FIELDS if key!='design_angle_deg' and (data.get(key) is None or data.get(key)=='')]


def design_text(design):
    data = design['input'] if design and design['status']=='confirmed_input' else {}
    return '；'.join(f'{title}：{data[key]}{unit}' for key,title,unit in DESIGN_FIELDS
                    if data.get(key) is not None and data.get(key) != '')


def demolition_blocks(screen, survey_data):
    blocks = []
    if screen['feature_count'] and screen['polygon_overlap_m2'] > 0:
        blocks.append(prose(f"线路中心线两侧各{screen['screen_width_m']/2:g}m范围内，建筑物图斑面积合计约{screen['polygon_overlap_m2']:.1f}m²。"))
    if survey_data['status']=='confirmed_input' and survey_data['records']:
        rows = [[str(i),r['kind'],f"{r['quantity']:g}",'m²' if r['unit']=='m2' else r['unit']]
                for i,r in enumerate(survey_data['records'],1)]
        blocks.append(table('表3.4.9-1 沿线拆迁调查表',['序号','拆迁物名称','数量','单位'],rows,[1.5,6,5,3.5]))
    else:
        blocks.append(prose('沿线房屋拆迁范围根据导线与建筑物的安全距离及塔基用地界线确定，拆迁工程量以实地调查结果为准。'))
    return blocks


def agreement_blocks(letters, crossings, ecology):
    # Only documented correspondence is an outcome. Keep the full ledger in the evidence.
    records = [r for r in letters['records'] if r['status'] != 'pending']
    topics = []
    for words, topic in [(('公路','国道','省道','县道','乡道'),'公路'), (('铁路',),'铁路'),
                         (('河流','河道',),'河道'), (('输电','电力线'),'电力线路')]:
        if any(e['presentation_included'] and any(w in e['category'] for w in words) for e in crossings):
            topics.append(topic)
    scope = ['、'.join(topics)+'跨越'] if topics else []
    if ecology:
        scope.append('生态敏感区保护')
    result = []
    if scope:
        result.append(prose('本工程涉及'+'及'.join(scope)+'等事项，具体要求以有关主管部门和产权单位的书面意见为准。'))
    elif not records:
        result.append(prose('线路走廊及沿线设施的保护要求以有关主管部门和产权单位的书面意见为准。'))
    if records:
        rows = [[r['region'],r['department'],r['status_label'],
                 '；'.join(dict.fromkeys(x for x in (r['conditions'],r['reference']) if x))] for r in records]
        cols=['行政区域','部门','函件及意见','条件及文号']
        if not any(row[-1] for row in rows):
            cols.pop()
            for row in rows:row.pop()
        result.append(table('表3.5-1 路径协议情况汇总表',cols,rows,
                            [2.5,4,3.5,6] if len(cols)==4 else [4,7,5]))
    return result


def ecological_measure(record):
    if record['inside_length_m'] > .05:
        if record['rule']['cross_forbidden']:
            return '线路进入限制通行范围，与该处选线条件冲突。'
        if record['rule']['tower_forbidden']:
            return '该范围内不得立塔，能否一档跨越取决于两侧塔位和跨越档距。'
        if record.get('located_tower_count',0):
            return '已有定位塔位落入图示范围，宜调整塔位，塔基、便道及牵张场宜布置在保护范围外。'
        return '现有已定位塔位均在图示范围外，施工临时用地宜避开保护范围。'
    if record['relation'] in ('边界接触','临近（仅接触边界）'):
        return '线路与图示边界接触，实际用地范围以塔位和施工布置为准。'
    return '线路位于图示边界外，施工临时用地宜避开保护范围。'


class RouteComplianceAgent:
    manifest = {'id':'route_compliance', 'version':'0.2.0', 'name':'路径合规性分析Agent',
                'sections':['3.4.8','3.4.9','3.4.10','3.4.11','3.5'], 'depends_on':[],
                'inputs':['最终路径/已定位塔位','GIS原始及约束图层','可选调查、跨越设计、停电和协议资料'],
                'outputs':['逐项核查JSON/CSV','各方案Word/PDF','资料缺口清单'],
                'scope':'按现有工程数据和系统规则进行证据核查，不把规划可行性等同于法定审批完成'}

    def run(self, ctx):
        out = ctx.output/'route_compliance'
        out.mkdir(parents=True, exist_ok=True)
        from ..common.selection import select_route
        selected=select_route(ctx)['recommended_scheme_id']
        facts=ctx.facts['schemes']
        results, documents = {}, []
        for fact in facts:
            result = self.run_scheme(ctx, fact, out/fact['id'],publish=fact['id']==selected)
            results[fact['id']] = result
            if result['document']:documents.append(result['document'])
        return {'status':'draft_pending_evidence', 'documents':documents, 'schemes':results,
                'selection':selected}

    def run_scheme(self, ctx, fact, out, publish=True):
        out.mkdir(parents=True, exist_ok=True)
        sid = fact['id']; route = LineString(fact['path'])
        m = scheme_measurements(ctx, fact)
        supplied = ctx.supplied(sid)
        designs = confirmed_designs(ctx, fact, m['crossings'])
        demolition = survey(ctx, sid, 'demolition')
        forestry = survey(ctx, sid, 'forestry')
        letters = agreements(ctx, sid)
        ecology_opinion = specialist(ctx,sid,'ecology')
        outage = supplied.get('outage', {})
        outage_source = ctx.evidence(outage)
        issues = []
        checks = []
        blocks=[heading(f"{fact['name']}路径合规性分析")]
        for key,label in [('forbidden_polygons','禁行图层核查'),('no_tower_polygons','禁立塔图层核查')]:
            item=m['rule_checks'][key]
            checks.append({'topic':label,**item})
            if item['status']!='pass':issues.append(label+'：'+item['status'])
        if ctx.responses[sid].get('dem_loaded') is False:
            issues.append('规划响应未加载DEM，地形相关校核范围待确认')
        compact=reference_style(ctx.config) or 'turns' in fact
        blocks += [heading('3.4.8 主要跨越及停电方案'), heading('3.4.8.1 主要跨越概况')]
        from road_description.presentation import published_crossing, crossing_names, crossing_rows
        rows, crossing_records = [], []
        for index, crossing in enumerate(m['crossings'], 1):
            design = next((d for d in designs if d['status']=='confirmed_input' and
                           abs(d['crossing_start_m']-crossing['start_m'])<.01 and
                           set(d['input']['source_uids']).intersection(crossing['source_uids'])), None)
            item = dict(crossing, label=feature_label(crossing['label']), category=feature_label(crossing['category']), event_id=f'{sid}_CROSS_{index:03d}', design=design)
            if fact.get('administrative_profile'):
                from road_description.administration import area_at
                item['admin_location'] = '、'.join(filter(None, (area_at(fact['administrative_profile'][level], crossing['start_m']) for level in ('county','town','village'))))
            item['presentation_included']=published_crossing(item)
            crossing_records.append(item)
            rows.append([str(index),item['category'],item['label']+('（隧道段图示）' if crossing.get('tunnel_status')=='tunnel' else ''),
                         f"K{crossing['start_m']/1000:.3f}",'1处'])
            checks.append({'topic':item['event_id']+'跨越角','status':crossing['angle_status'],
                           'angle_deg':crossing['angle_deg'],'minimum_angle_deg':crossing['minimum_angle_deg'],
                           'source_uids':crossing['source_uids']})
            if design_missing(design):
                issues.append(item['event_id']+'：待补'+ '、'.join(design_missing(design)))
        locations = [e for e in crossing_records if e.get('admin_location') and e['presentation_included']]
        if locations and not compact:
            blocks.append(table('主要跨越属地（按交点或相交起始里程）', ['线路里程','地物','县区、乡镇与村级图示位置'],
                [[f"K{e['start_m']/1000:.3f}", e['label'], e['admin_location']] for e in locations], [3,6,7]))
        main_rows=crossing_rows(crossing_records) if compact else rows
        if compact:
            if main_rows:
                # Use the measured type when a feature has no proper name.
                formatted = [[category if title=='—' else title, place] for category,title,place in main_rows]
                if all(row[1]=='—' for row in formatted):
                    blocks.append(prose('线路主要跨越'+'、'.join(dict.fromkeys(row[0] for row in formatted))+'。'))
                else:
                    blocks.append(table('表3.4.8-1 主要跨越一览表',['被跨越物','所在地区'],formatted,[9,7]))
        elif rows:
            blocks.append(prose('沿线主要跨越按线路走向列于下表。同一被跨越物在不同区段分别列示。'))
            blocks.append(table('表3.4.8-1 主要跨越一览表',
                                ['序号','类别','被跨越物','路径里程','事件数'], rows, [1,3.5,6,3,2]))
        if not main_rows:
            blocks.append(prose('跨越工程的档距和净空按被跨越物的等级、设计标高及导线弧垂确定。'))
        for item in crossing_records:
            note=crossing_conflict_note(item)
            if note:issues.append(note)
        if m['contacts']:
            issues.append('线状地物接触/重叠关系待复核')
        materials=approved_materials(ctx.config,ctx.root,ctx.facts,out,'compliance',crossing_records,scheme_id=sid)
        figures = [];minor_figures=[]
        configured_limit = ctx.options.get('route_compliance', {}).get('max_crossing_figures')
        max_figures = len(crossing_records) if configured_limit is None else int(configured_limit)
        if max_figures < 0:
            raise ValueError('max_crossing_figures不能为负')
        if compact:
            scene_blocks,figures=render_scenes(ctx,fact,[e for e in crossing_records if e['presentation_included']],out)
            blocks.extend(scene_blocks)
            for material in materials:
                figures.append(material)
                blocks.append({'type':'figure','path':material['path'],'caption':material['title']})
        else:
            for index, item in enumerate(crossing_records, 1):
                if item.get('tunnel_status')=='tunnel':continue
                minor=('乡道' in item['category'] or item['category']=='道路') and not item['design']
                if not minor:
                    detail = design_text(item['design'])
                    location = f"（{index}）{item['label']}：跨越位置在K{item['start_m']/1000:.3f}附近。"
                    blocks.append(prose(location+(detail+'。' if detail else ''),item['source_uids']))
                if index <= max_figures:
                    x,y=item['xy']; radius=800
                    figure=draw_map(ctx.catalog,[fact],out/'figures'/f'crossing_{index:03d}.png',
                                    item['label']+'跨越位置',bounds=[x-radius,y-radius,x+radius,y+radius],focus=item,
                                    overview=True,show_local_roads=True)
                    figure.update(event_id=item['event_id'], source_uids=item['source_uids'])
                    figures.append(figure)
                    if minor:
                        minor_figures.append(dict(figure,title=f"{item['label']}（K{item['start_m']/1000:.3f}）"))
                    else:blocks.append({'type':'figure','path':figure['path'],
                                   'caption':f"图3.4.8-{index}a {item['label']}跨越位置（"+('天地图影像叠加路线' if figure['kind']=='satellite_map' else 'GIS平面示意')+'）'})
                    profile=crossing_profile(m['elevation'], item, out/'figures'/f'profile_{index:03d}.png') if ctx.options.get('route_compliance',{}).get('include_dem_profiles',False) else None
                    if profile:
                        figures.append(profile)
                        blocks.append({'type':'figure','path':profile['path'],
                                       'caption':f"图3.4.8-{index}b {item['label']}附近地形剖面（DEM采样，非设计断面）"})
                for material in materials:
                    if material['event_id']==item['event_id']:
                        figures.append(material)
                        blocks.append({'type':'figure','path':material['path'],
                                       'caption':f"图3.4.8-{index}资料 {material['title']}"})
            if minor_figures:
                blocks += [prose('一般道路及补充小路跨越位置集中列示如下，里程与上表对应。图中道路位置不代表施工车辆通行条件。'),
                           {'type':'figure_grid','images':minor_figures,'caption':'图3.4.8-道路索引 一般道路及补充小路跨越位置（影像/矢量图源见各图）'}]
            if len(crossing_records)>max_figures:
                issues.append('3.4.8.1：配置限制导致部分跨越图未绘制，完整交付应取消max_crossing_figures限制')
        issues.append('3.4.8.1：跨越工程断面待补（杆塔、导地线弧垂、被跨物标高及净空）；DEM地形剖面不能替代')
        blocks.append(heading('3.4.8.2 停电方案'))
        if outage_source['verified'] and outage.get('text'):
            blocks.append(prose(outage['text']))
        else:
            electrical=crossing_names([item for item in crossing_records if '输电' in item['category'] and item.get('name') and item['presentation_included']])
            if electrical:
                blocks.append(prose('本段线路跨越'+'、'.join(electrical)+'。跨越施工的停电范围和时段以调度部门批复为准。'))
            else:
                blocks.append(prose('停电范围及施工时段以调度部门批复为准。'))
            issues.append('3.4.8.2：停电方案与调度依据待补')

        blocks.append(heading('3.4.9 沿线拆迁情况'))
        blocks.extend(demolition_blocks(m['building_screen'],demolition))
        if not demolition['records']:
            issues.append('3.4.9：分类拆迁调查、建筑层数/用途及确认范围待补')

        blocks.append(heading('3.4.10 林木砍伐情况'))
        forests=[f for f in ctx.catalog.features if any(k in f['category'] for k in ('林地','林木','树种'))]
        forest_length=overlap_length(route,forests) if forests else None
        if forestry.get('forest_length_m') is not None:
            blocks.append(prose(f"据林业调查，线路经过林区约{forestry['forest_length_m']/1000:.3f}km。"))
        elif forest_length:
            blocks.append(prose(f'按林地边界量算，线路经过林区约{forest_length/1000:.3f}km。'))
        blocks.append(prose('林木砍伐范围按导线弧垂、树木自然生长高度及通道净空要求确定。'))
        if forestry['status']=='confirmed_input' and forestry['records']:
            forestry_rows=[[str(i),r['species'],f"{r['height_m']:g}",f"{r['felling_area_m2']:g}"] for i,r in enumerate(forestry['records'],1)]
            blocks.append(table('表3.4.10-1 林木砍伐调查表',['序号','林木种类','自然生长高度/m','砍伐面积/m²'],forestry_rows,[1.5,4.5,5,5]))
        else:
            issues.append('3.4.10：林业图层、树种树高、跨越净空及砍伐设计量待补')
        blocks.append(heading('3.4.11 对生态敏感点的影响及处理措施'))
        ecology_rows=[];ecology_context=[]
        for index,item in enumerate(m['ecology'],1):
            position='穿越' if item['inside_length_m']>.05 else '临近'
            effect=f"穿越长度约{item['inside_length_m']/1000:.3f}km" if position=='穿越' else f"最近距离约{item['distance_m']:.0f}m"
            if item.get('located_tower_count'):effect+=f"，范围内有{item['located_tower_count']}基已定位杆塔"
            checks.append({'topic':'生态对象空间核查：'+item['label'],'status':item['geometry_status'],'source_uid':item['source_uid'],
                           'inside_length_m':item['inside_length_m'],'located_tower_ids':item['located_tower_ids']})
            if item['geometry_status']=='conflict':issues.append('生态对象与现有同类禁行/禁塔规则存在冲突：'+item['label'])
            confirmed=[r['measure'] for r in ecology_opinion['records'] if item['source_uid'] in r['source_uids']]
            if not confirmed:issues.append('3.4.11：'+item['label']+'缺逐对象确认处理措施')
            ecology_rows.append([str(index),item['label'],position,effect,'；'.join(confirmed) if confirmed else ('塔基及施工便道宜避开保护范围' if position=='穿越' else '施工临时用地宜布置在保护范围外')])
        if ecology_rows:
            from road_description.chapter_template import merged_intervals
            grouped={}
            for item,row in zip(m['ecology'],ecology_rows):
                grouped.setdefault((row[1],row[2]),[]).append((item,row))
            ecology_rows=[]
            for (label,relation),entries in grouped.items():
                intervals=merged_intervals([interval for e,_ in entries for interval in e.get('intervals',[])])
                total=sum(b-a for a,b in intervals)
                if relation=='穿越':
                    effect=f'线路长约{total/1000:.3f}km' if intervals else entries[0][1][3]
                else:
                    effect=f"最近距离约{min(e['distance_m'] for e,_ in entries):.0f}m"
                towers={tid for e,_ in entries for tid in e.get('located_tower_ids',[])}
                if towers:effect+=f'，范围内有{len(towers)}基已定位杆塔'
                measures='；'.join(dict.fromkeys(row[4] for _,row in entries))
                ecology_rows.append([str(len(ecology_rows)+1),label,relation,effect,measures])
            blocks.append(table('表3.4.11-1 线路对生态敏感点的影响及处理措施',
                                ['序号','生态敏感区','位置关系','线路影响','处理措施及建议'],ecology_rows,[1,4,2,4,5]))
        for index,item in enumerate((x for x in m['ecology'] if not compact and x['inside_length_m']>.05),1):
            x,y=item['xy'];radius=max(900,min(2500,item['inside_length_m']))
            figure=draw_map(ctx.catalog,[fact],out/'figures'/f'ecology_{index:03d}.png',
                            item['label']+'相交位置',bounds=[x-radius,y-radius,x+radius,y+radius],focus=item,overview=True)
            figure.update(source_uids=[item['source_uid']],ecology_source_uid=item['source_uid'])
            figures.append(figure)
            blocks.append({'type':'figure','path':figure['path'],'caption':f"图3.4.11-{index} {item['label']}与本方案的空间关系（非施工占地范围）"})
        if not compact:blocks.append(prose(f"另按现有基本农田图层测得线路相交长度约{m['farmland_length_m']:.1f}m。该长度仅表示线路经过的范围，塔基和临时用地面积按实际用地界线计。"))
        if ecology_opinion['status']=='confirmed_input':
            blocks.append(prose('生态保护措施如下。'+ecology_opinion['text']))
        else:
            issues.append('3.4.11：施工临时占地、保护范围完整性及正式措施/专题意见待核')
        blocks.append(heading('3.5 协议情况'))
        blocks.extend(agreement_blocks(letters,crossing_records,m['ecology']))
        if letters['status']!='recorded_closed':
            issues.append('3.5：协议清单/复函尚未闭合（附条件意见不自动转为全部通过）')

        status='conflict_requires_review' if any(c['status']=='conflict' for c in checks) or letters['status']=='rejected' else 'pending_evidence'
        names=list(dict.fromkeys(e['label'] for e in m['ecology'] if e['inside_length_m']>.05))
        summary=[f"{fact['name']}穿越"+'、'.join(names)+'。'] if names else [('线路临近'+'、'.join(dict.fromkeys(e['label'] for e in m['ecology']))+'。' if m['ecology'] else '塔基、施工便道及牵张场的布置宜避开生态敏感区。')]
        if m['ecological_redline_length_m']>.05:
            portions=m['ecological_redline_by_name_m']
            area=f"线路穿越生态保护红线共{m['ecological_redline_length_m']/1000:.3f}km"
            if len(portions)>1:
                area+='，其中'+ '、'.join(f'{name}内约{value/1000:.3f}km' for name,value in portions.items())
                if sum(portions.values())>m['ecological_redline_length_m']+.1:
                    area+='，重叠部分按一次计入总长'
            summary=[area+'。']

        paragraphs,model=organise(ctx,'route_compliance',summary)
        idx=next(i for i,b in enumerate(blocks) if b.get('text','').startswith('3.4.11 '))
        blocks[idx+1:idx+1]=paragraphs
        document=render_document(ctx,out/f"{fact['name']}_路径合规性分析.docx",blocks,f"{fact['name']}路径合规性分析",30) if publish else None
        with (out/'跨越核查.csv').open('w',encoding='utf-8-sig',newline='') as stream:
            writer=csv.writer(stream);writer.writerow(['事件ID','地物','里程m','角度deg','系统阈值deg','角度状态','原始ID'])
            for item in crossing_records:
                writer.writerow([item['event_id'],item['label'],item['start_m'],item['angle_deg'],item['minimum_angle_deg'],item['angle_status'],';'.join(item['source_uids'])])
        (out/'待补资料.txt').write_text('\n'.join(issues)+'\n',encoding='utf-8')
        return {'status':status,'scheme_id':sid,'name':fact['name'],'document':document,'checks':checks,
                'crossings':crossing_records,'contacts':m['contacts'],'demolition':demolition,'forestry':forestry,
                'outage':{'status':'confirmed_input' if outage_source['verified'] and outage.get('text') else 'pending','evidence':outage_source},
                'redline':dict(all_redline_union_m=m['ecological_redline_length_m'],by_feature_name_union_m=m['ecological_redline_by_name_m']),
                'ecology':m['ecology'],'ecology_context':ecology_context,'ecology_opinion':ecology_opinion,'building_screen':m['building_screen'],'farmland_length_m':m['farmland_length_m'],
                'agreements':letters,'missing':issues,'model':model,'blocks':blocks,'figures':figures}
