from collections import Counter
import csv
import math

from shapely.geometry import LineString

from road_description.chapter_template import county_lengths, illustrated_blocks, wording
from road_description.figures import generate_figures
from road_description.presentation import reference_style,published_crossing,has_title
from road_description.narrative import compose
from road_description.model_runtime import parallel_map
from . import __doc__ as description
from ..common.gis import scheme_measurements, is_ecology
from ..common.report import heading, prose, table, organise, render_document
from ..common.supplement import survey, agreements
from ..common.specialists import COMPARISON_TOPICS, specialist
from ..common.selection import select_route
from road_description.route_story import endpoint, engineering_name
from road_description.materials import approved_materials
from ..common.coverage import inventory


def comparable_cost(ctx):
    signatures = []
    for fact in ctx.facts['schemes']:
        response = ctx.responses[fact['id']]
        analysis = ctx.schemes[fact['id']]['analysis']
        version = analysis.get('cost_model_version')
        evaluation = analysis.get('engineering_evaluation', {})
        cost = analysis.get('total_cost')
        if not version or not evaluation.get('version') or not isinstance(cost,(int,float)) or not math.isfinite(cost):
            return False
        params = response.get('params', {})
        signatures.append((version, {k:evaluation.get(k) for k in ('version','scope','cell_size_m','independent_of_search_resolution')},
            {k: params.get(k) for k in ('cost_max_tower_spacing', 'normal_max_tower_spacing',
             'min_tower_spacing', 'forbidden_crossing_max_tower_spacing', 'manual_relax_regions')},
            response.get('dem_loaded')))
    return all(s == signatures[0] for s in signatures[1:])


def quantities(value):
    if value['status'] != 'confirmed_input':
        return '待调查确认'
    if not value['records']:
        return '已确认调查记录为空；范围见来源'
    return '；'.join(f"{r['kind']}：{r['quantity']:g}{r['unit']}" for r in value['records'])


class RouteComparisonAgent:
    manifest = {'id': 'route_comparison', 'version': '0.2.0', 'name': '路径方案比选Agent',
                'sections': ['3.3', '3.3.1', '3.3.2'],
                'description': description, 'depends_on': [],
                'inputs': ['各方案最终响应', '原始地物与系统规则', '可选DEM/调查与协议资料'],
                'outputs': ['综合比较JSON/CSV', 'Word', 'PDF', '待补项']}

    def run(self, ctx):
        out = ctx.output/'route_comparison'
        out.mkdir(parents=True, exist_ok=True)
        facts = ctx.facts['schemes']
        from report_agents.common.specialists import description_profile
        measured = {f['id']: scheme_measurements(ctx, f) for f in facts}
        for f in facts:
            data = measured[f['id']]
            f['design_profile'] = description_profile(ctx, f, data)
        demolition = {f['id']: survey(ctx, f['id'], 'demolition') for f in facts}
        letters = {f['id']: agreements(ctx, f['id']) for f in facts}
        analysis = {f['id']: ctx.schemes[f['id']]['analysis'] for f in facts}
        specials = {f['id']:{key:specialist(ctx,f['id'],key) for key in ('terrain','traffic','military','mining',*COMPARISON_TOPICS)} for f in facts}
        compact=reference_style(ctx.config) or 'turns' in facts[0]
        columns = ['项目']+[f['name'] for f in facts]+['依据与限制']
        matrix = []
        def add(label, values, note):
            matrix.append([label, *values, note])
        add('线路长度/km', [f"{f['metrics']['length_m']/1000:.3f}" for f in facts], '按路径二维中心线几何量算')
        elevations = []
        for f in facts:
            e = measured[f['id']]['elevation']
            elevations.append(f"{e['min_m']:.0f}～{e['max_m']:.0f}m" if e.get('min_m') is not None else '待补DEM')
        add('海拔分布', elevations, 'DEM沿线采样；不是完整地形断面，高程基准待核')
        add('沿线高程起伏（辅助）', [f"累计上升{measured[f['id']]['relief']['ascent_m']:.0f}m、下降{measured[f['id']]['relief']['descent_m']:.0f}m；最大采样纵坡{measured[f['id']]['relief']['max_sample_grade_percent']:.1f}%" if measured[f['id']]['relief']['status']=='measured' else '无有效DEM采样' for f in facts], '相邻有效高程点计算，不能代替正式地形分类及比例')
        add('风冰区资料', ['；'.join(f"风速{r['wind_ms']:g}m/s、覆冰{r['ice_mm']:g}mm：{r['length_m']/1000:.3f}km" if r['wind_ms'] is not None and r['ice_mm'] is not None else '风/冰字段不完整' for r in measured[f['id']]['weather_zones']['records']) or '现有风冰图层未覆盖' for f in facts], '按五十年一遇原始风冰区图层；覆盖缺口见JSON，不用默认值填齐')
        add('曲折系数', [f"{f['metrics']['tortuosity']:.3f}" for f in facts], '路径长度/共同起终点平面直线距离')
        add('地形划分及比例', ['；'.join(f"{r['class']}：{r['length_m']/1000:.3f}km（{r['percent']:.1f}%）" for r in specials[f['id']]['terrain'].get('totals',[]))+('；分类未覆盖全线' if not specials[f['id']]['terrain'].get('complete') else '') if specials[f['id']]['terrain']['status']=='confirmed_input' else '待补地形分类资料' for f in facts], '采用有来源的人工分类分段；比例分母为全线长度')
        add('山谷图示范围相交', [str(len(f.get('terrain',[])))+'个事件' for f in facts], '原始山谷几何；不能代替丘陵/山地/高山分类')
        add('沿线矿产情况', [specials[f['id']]['mining']['text'] if specials[f['id']]['mining']['status']=='confirmed_input' else '；'.join(x['label'] for x in measured[f['id']]['mining']) or
            ('现有矿区图层未检出相交' if measured[f['id']]['mining_layer_present'] else '缺专项矿区图层，待核') for f in facts], '仅按明确矿区类别核查，其他禁建区不直接视为矿区')
        crossing_counts = {}
        for f in facts:
            crossing_counts[f['id']] = dict(Counter(x['category'] for x in measured[f['id']]['crossings'] if published_crossing(x)))
        add('重要跨越', ['；'.join(f'{k}：{v}次' for k,v in crossing_counts[f['id']].items()) or '现有图层未检出' for f in facts], '按原始地物几何事件统计；重复跨越分开计，同名碎片合并；不直接数费用条目')
        add('房屋拆迁面积/数量', [quantities(demolition[f['id']]) for f in facts], '只采用有来源且人工确认的调查；未调查不填0')
        add('建筑图斑筛查（辅助）', [f"{measured[f['id']]['building_screen']['feature_count']}个要素；相交面积{measured[f['id']]['building_screen']['polygon_overlap_m2']:.1f}m²" for f in facts], f"{ctx.options.get('building_screen_width_m',60):g}m总宽筛查带，不等于拆迁范围")
        add('穿越生态敏感区', ['；'.join(dict.fromkeys(x['label'] for x in measured[f['id']]['ecology'] if x['inside_length_m'] > .05)) or '现有图层未检出穿越' for f in facts], '原始敏感区边界相交；无交集不等于专题调查已完成')
        add('穿越生态保护红线/km', [f"{measured[f['id']]['ecological_redline_length_m']/1000:.3f}" for f in facts], '相交线段取并集，避免多个面重复累计')
        add('交通条件', [specials[f['id']]['traffic']['text'] if specials[f['id']]['traffic']['status']=='confirmed_input' else
            '现有地图识别到沿线道路；道路等级、路宽、承载和施工接入条件待调查' for f in facts], '道路存在或临近不直接推定运输条件好坏')
        add('军事设施', [specials[f['id']]['military']['text'] for f in facts], '当前分类数据不能证明“无军事设施”')
        add('有关单位意见', ['；'.join(f"{x['region']}{x['department']}：{x['status_label']}" for x in letters[f['id']]['records']) or '未提供复函资料' for f in facts], '不复制参考PDF中的政府意见')
        cost_ok = comparable_cost(ctx)
        add('模型总成本/万元', [f"{analysis[f['id']]['total_cost']:.2f}" if analysis[f['id']].get('total_cost') is not None else '缺失' for f in facts], '当前统计塔模型计价，非工程概算；'+('同口径可比' if cost_ok else '口径未统一，不自动排序'))
        add('杆塔数量/个', [str(analysis[f['id']].get('total_tower_count', '缺失')) for f in facts], 'API统计数量，直线塔未必逐塔定位')
        check_names={'forbidden_polygons':'禁行范围','no_tower_polygons':'已定位塔位'}
        check_status={'pass':'未检出冲突','partial':'资料不完整','review':'终端塔位置待核实','conflict':'存在需复核冲突','pending':'待核查'}
        add('现有图层约束核查', ['；'.join(check_names[k]+'：'+check_status[v['status']] for k,v in measured[f['id']]['rule_checks'].items()) for f in facts], '仅限已提供图层与塔位；不等于正式合规批准')

        unconfirmed = []
        for topic, title in COMPARISON_TOPICS.items():
            values = [specials[f['id']][topic] for f in facts]
            if any(v['status'] == 'confirmed_input' for v in values):
                add(title, [v['text'] if v['status']=='confirmed_input' else '待核' for v in values], '依本方案已确认的专项资料')
            else:
                unconfirmed.append(title)

        decision=select_route(ctx)
        winner=decision['recommended_scheme_id']
        conflicts=decision['conflict_scheme_ids']
        better_length=min(facts,key=lambda f:f['metrics']['length_m'])
        shortest=[f for f in facts if f['metrics']['length_m']-better_length['metrics']['length_m']<=.1]
        economic=None
        if cost_ok:
            costs=sorted((analysis[f['id']]['total_cost'],f['id']) for f in facts)
            if costs[1][0]-costs[0][0]>.01:economic=costs[0][1]
        if compact:
            keep={'线路长度/km','海拔分布','曲折系数','风冰区资料','穿越生态敏感区','穿越生态保护红线/km',
                  '重要跨越',*COMPARISON_TOPICS.values()}
            if cost_ok:keep.add('模型总成本/万元')
            for topic,label in [('terrain','地形划分及比例'),('traffic','交通条件'),('military','军事设施'),('mining','沿线矿产情况')]:
                if all(specials[f['id']][topic]['status']=='confirmed_input' for f in facts):keep.add(label)
            if any(m['mining'] for m in measured.values()):keep.add('沿线矿产情况')
            if all(v['status']=='confirmed_input' for v in demolition.values()):keep.add('房屋拆迁面积/数量')
            if any(v['records'] for v in letters.values()):keep.add('有关单位意见')
            matrix=[row for row in matrix if row[0] in keep]
            for row in matrix:
                if row[0]=='重要跨越':
                    for i,f in enumerate(facts,1):
                        row[i]='、'.join(dict.fromkeys(engineering_name(e['label']) for e in measured[f['id']]['crossings']
                            if published_crossing(e) and has_title(e))) or '—'
                    row[-1]='按线路方向列出具名的主要跨越对象'
        observations=[decision['text']]
        if decision['status']=='confirmed_professional_opinion':
            name=next(f['name'] for f in facts if f['id']==winner)
            observations=[f'根据工程选线意见，推荐采用{name}。']
        narrative, mode = organise(ctx, 'route_comparison', observations)

        radius = float(ctx.options.get('factor_nearby_m', 1000))
        if radius <= 0:
            raise ValueError('factor_nearby_m必须为正')
        grouped = {'生态敏感点': {}, '道路与铁路': {}, '电力线路': {}, '矿区': {}, '河流与水域': {}, '建筑及其他限制地物': {}}
        for f in facts:
            for obj in ctx.catalog.nearby(LineString(f['path']), radius):
                category = obj['category']
                group = '生态敏感点' if is_ecology(obj) else '电力线路' if '输电' in category else '矿区' if '矿' in category else '道路与铁路' if any(k in category for k in ('高速','公路','道路','国道','省道','县道','乡道','铁路')) else '河流与水域' if any(k in category for k in ('河流','水域')) else '建筑及其他限制地物' if any(k in category for k in ('建筑','房屋','基本农田','禁建','禁止')) else None
                if group:
                    label = obj['label'] if obj['name'] else category+'（缺专名）'
                    grouped[group].setdefault(label,set()).add(obj['uid'])
        factors = [{'type': k, 'labels': list(v), 'source_uids': sorted({uid for ids in v.values() for uid in ids})} for k,v in grouped.items()]
        coverage=inventory(ctx.catalog,facts,radius)
        from road_description.io import write_json
        write_json(out/'图层覆盖与距离.json',coverage)
        start,end=endpoint(facts[0],ctx.config),endpoint(facts[0],ctx.config,True)
        blocks=[heading('3.3 路径方案比选'),
                prose(f"本工程线路起于{start}，止于{end}。结合沿线地形、主要跨越及生态敏感区分布，拟定"+'、'.join(f['name'] for f in facts)+'进行比较。')]
        if all(f.get('administrative_profile') for f in facts):
            from road_description.administration import outline
            if compact:
                blocks.append(table('各方案沿线行政区域对照', ['方案','已识别县区及境内长度','沿线乡镇'],
                    [[f['name'], county_lengths(f['counties']) or '境内长度待核', outline(f['administrative_profile']['town']) or '待核']
                     for f in facts], [2,7,7]))
            else:
                blocks.append(table('各方案沿线行政区域对照', ['方案','图示县区','图示乡镇','沿线村级区域（按首次经过排列）'],
                    [[f['name']] + [outline(f['administrative_profile'][level]) or '待核' for level in ('county','town','village')] for f in facts], [2,3,4,7]))
        # Reuse the same drawing and description tools, without relying on the
        # description agent having previously rendered a Word document.
        if ctx.cache.get('route_maps'):
            figures = list(ctx.cache['route_maps'])
            for f in facts:
                f['figure_ids'] = [im['id'] for im in figures if im.get('scheme_id') == f['id']]
        else:
            figures = generate_figures(ctx.catalog, ctx.facts, out/'figures')
        materials=approved_materials(ctx.config,ctx.root,ctx.facts,out,'comparison')
        figures.extend(materials)
        for fact in facts:
            fact['figure_ids'].extend(m['id'] for m in materials if m['scheme_id']==fact['id'])
        by_id = {f['id']: f for f in figures}
        blocks.append({'type':'figure', 'path': figures[0]['path'], 'caption':'图3.3-1 各方案路径示意图'})
        descriptions = {}
        description_config = dict(ctx.config, llm=ctx.options.get('route_comparison', {}).get('llm', ctx.config.get('llm', {})))
        prior = ctx.cache.get('description_narratives', {})
        if prior:
            drafts = [prior[f['id']] for f in facts]
        else:
            drafts = parallel_map(lambda f: compose(f, description_config), facts,
                                  description_config.get('llm', {}).get('max_concurrency', 15))
        for f,value in zip(facts,drafts):
            descriptions[f['id']] = value
            if f['id']!=winner:continue
            blocks.append(heading(f"3.3.1 推荐方案（{f['name']}）路径"))
            blocks.extend(illustrated_blocks(value['paragraphs'], [by_id[x] for x in f['figure_ids']],
                                              f"图3.3.1-1 {f['name']}路径走向示意图", compact))
        for left, right in ctx.facts['comparison'].get('duplicate_geometries', []):
            blocks.append(prose(f'{left}与{right}采用相同线位，对应的几何量算相同。'))
        blocks += [heading('3.3.2 综合技术经济比较'),
                   table(wording()['comparison_table'].format(section='3.3.2'), columns[:-1] if compact else columns, [r[:-1] for r in matrix] if compact else matrix, ([4]+[12/len(facts)]*len(facts)) if compact else ([3]+[8/len(facts)]*len(facts)+[5]))]
        redline_names = sorted({name for m in measured.values() for name in m['ecological_redline_by_name_m']})
        if redline_names:
            blocks.append(prose('生态保护红线涉及'+'、'.join(redline_names)+'。'))
        blocks.extend(narrative)
        document = render_document(ctx, out/'路径方案比选.docx', blocks, '路径方案比选', 17)
        with (out/'综合比较表.csv').open('w', encoding='utf-8-sig', newline='') as stream:
            writer = csv.writer(stream); writer.writerow(columns); writer.writerows(matrix)
        gaps = [f['name']+'：'+label for f in facts for key,label in COMPARISON_TOPICS.items()
                if specials[f['id']][key]['status'] != 'confirmed_input']
        for f in facts:
            for key,label in [('terrain','正式地形分类及比例'),('traffic','施工交通调查'),('military','军事设施专项核查'),('mining','矿权专题资料')]:
                value=specials[f['id']][key]
                if value['status']!='confirmed_input' or (key=='terrain' and not value.get('complete')):
                    gaps.append(f['name']+'：'+label)
        if not decision['recommended_scheme_id']:gaps.append('综合推荐的专业审查意见')
        if any(v['status']!='confirmed_input' for v in demolition.values()):
            gaps.append('实际拆迁调查')
        if any(v['status']!='recorded_closed' for v in letters.values()):
            gaps.append('完整协议清单与部门意见')
        (out/'待补资料.txt').write_text('\n'.join(gaps)+'\n', encoding='utf-8')
        return {'status':'draft_pending_evidence', 'documents':[document], 'factors':factors,'coverage':coverage,
                'matrix':{'columns':columns,'rows':matrix}, 'measurements':measured, 'agreements':letters,
                'demolition':demolition, 'model':mode, 'descriptions':descriptions,
                'specialists':specials, 'recommendation':{**decision,
                    'preferred_by_length':better_length['id'] if len(shortest)==1 else None,
                    'preferred_by_model_cost':economic, 'cost_comparable':cost_ok, 'conflict_scheme_ids':conflicts},
                'missing':gaps, 'blocks':blocks, 'figures':figures}
