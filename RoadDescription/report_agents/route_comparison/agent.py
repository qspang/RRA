from collections import Counter
import csv
import math

from shapely.geometry import LineString

from road_description.chapter_template import county_lengths, illustrated_blocks, wording
from road_description.figures import generate_figures
from road_description.terminology import feature_label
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
    if value['status'] == 'confirmed_input' and value['records']:
        return '；'.join(f"{r['kind']}：{r['quantity']:g}{r['unit']}" for r in value['records'])


def comparison_row(label, values, note):
    """Omit wholly unsupported indicators, retaining all measured values, including zero."""
    if any(v is not None and v != '' for v in values):
        return [label, *['—' if v is None or v == '' else v for v in values], note]


def weather_summary(records):
    values = []
    for r in records:
        items = [title+f"{r[key]:g}"+unit for key,title,unit in
                 [('wind_ms','风速','m/s'), ('ice_mm','覆冰','mm')] if r.get(key) is not None]
        if items:
            values.append('、'.join(items)+f"：{r['length_m']/1000:.3f}km")
    return '；'.join(values)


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
            row = comparison_row(label, values, note)
            if row:
                matrix.append(row)
        add('线路长度/km', [f"{f['metrics']['length_m']/1000:.3f}" for f in facts], '按路径二维中心线几何量算')
        elevations = []
        for f in facts:
            e = measured[f['id']]['elevation']
            elevations.append(f"{e['min_m']:.0f}～{e['max_m']:.0f}m" if e.get('min_m') is not None else None)
        add('海拔分布', elevations, '高程取自沿线数字高程模型，反映地面起伏')
        add('沿线高程起伏（辅助）', [f"累计上升{measured[f['id']]['relief']['ascent_m']:.0f}m、下降{measured[f['id']]['relief']['descent_m']:.0f}m；最大采样纵坡{measured[f['id']]['relief']['max_sample_grade_percent']:.1f}%" if measured[f['id']]['relief']['status']=='measured' else None for f in facts], '相邻有效高程点计算，不能代替正式地形分类及比例')
        add('风冰区资料', [weather_summary(measured[f['id']]['weather_zones']['records']) for f in facts],
            '按五十年一遇风区、冰区分布统计有记录的区段')
        add('曲折系数', [f"{f['metrics']['tortuosity']:.3f}" for f in facts], '路径长度/共同起终点平面直线距离')
        add('地形划分及比例', ['；'.join(f"{r['class']}：{r['length_m']/1000:.3f}km（{r['percent']:.1f}%）" for r in specials[f['id']]['terrain'].get('totals',[]))+('；按已划分区段统计' if not specials[f['id']]['terrain'].get('complete') else '') if specials[f['id']]['terrain']['status']=='confirmed_input' else None for f in facts], '采用有来源的人工分类分段；比例分母为全线长度')
        add('山谷图示范围相交', [str(len(f.get('terrain',[])))+'个事件' for f in facts], '原始山谷几何；不能代替丘陵/山地/高山分类')
        add('沿线矿产情况', [specials[f['id']]['mining']['text'] if specials[f['id']]['mining']['status']=='confirmed_input' else '；'.join(x['label'] for x in measured[f['id']]['mining']) or
            ('线路位于图示矿区外' if measured[f['id']]['mining_layer_present'] else None) for f in facts], '按矿区边界和矿权资料统计')
        crossing_counts = {}
        for f in facts:
            crossing_counts[f['id']] = dict(Counter(feature_label(x['category']) for x in measured[f['id']]['crossings'] if published_crossing(x)))
        add('重要跨越', ['；'.join(f'{k}：{v}次' for k,v in crossing_counts[f['id']].items()) or None for f in facts], '同一地物在不同区段的跨越分别统计')
        add('房屋拆迁面积/数量', [quantities(demolition[f['id']]) for f in facts], '按拆迁调查表统计')
        add('建筑图斑筛查（辅助）', [f"{measured[f['id']]['building_screen']['feature_count']}个要素；相交面积{measured[f['id']]['building_screen']['polygon_overlap_m2']:.1f}m²" for f in facts], f"{ctx.options.get('building_screen_width_m',60):g}m总宽筛查带，不等于拆迁范围")
        add('穿越生态敏感区', ['；'.join(dict.fromkeys(x['label'] for x in measured[f['id']]['ecology'] if x['inside_length_m'] > .05)) or None for f in facts], '按沿线生态敏感区边界量算')
        add('穿越生态保护红线/km', [f"{measured[f['id']]['ecological_redline_length_m']/1000:.3f}" for f in facts], '相交线段取并集，避免多个面重复累计')
        add('交通条件', [specials[f['id']]['traffic']['text'] if specials[f['id']]['traffic']['status']=='confirmed_input' else
            None for f in facts], '道路存在或临近不直接推定运输条件好坏')
        add('军事设施', [specials[f['id']]['military']['text'] if specials[f['id']]['military']['status']=='confirmed_input' else None for f in facts], '按军事设施专项资料列示')
        add('有关单位意见', ['；'.join(f"{x['region']}{x['department']}：{x['status_label']}" for x in letters[f['id']]['records'] if x['status']!='pending') or None for f in facts], '按归档复函列示')
        cost_ok = comparable_cost(ctx)
        add('模型总成本/万元', [f"{analysis[f['id']]['total_cost']:.2f}" if analysis[f['id']].get('total_cost') is not None else None for f in facts], '当前统计塔模型计价，非工程概算；'+('同口径可比' if cost_ok else '口径未统一，不自动排序'))
        add('杆塔数量/个', [analysis[f['id']].get('total_tower_count') for f in facts], '按规划方案统计，不代表逐塔定位成果')
        check_names={'forbidden_polygons':'线路走廊','no_tower_polygons':'已定位塔位'}
        check_status={'pass':'位于图示限制范围外','review':'仅固定终端塔位于限制范围内','conflict':'存在空间冲突'}
        add('沿线空间约束', ['；'.join(check_names[k]+'：'+check_status[v['status']]
            for k,v in measured[f['id']]['rule_checks'].items() if v['status'] in check_status)
            for f in facts], '按现有边界和已定位塔位量算')

        unconfirmed = []
        for topic, title in COMPARISON_TOPICS.items():
            values = [specials[f['id']][topic] for f in facts]
            if any(v['status'] == 'confirmed_input' for v in values):
                add(title, [v['text'] if v['status']=='confirmed_input' else None for v in values], '依本方案已确认的专项资料')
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
                        row[i]='、'.join(dict.fromkeys(engineering_name(feature_label(e['label'])) for e in measured[f['id']]['crossings']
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
            fields = [('县区及境内长度', lambda f:county_lengths(f['counties'])),
                      ('沿线乡镇', lambda f:outline(f['administrative_profile']['town']))]
            if not compact:
                fields.append(('沿线村级区域',lambda f:outline(f['administrative_profile']['village'])))
            fields = [(title,fn) for title,fn in fields if any(fn(f) for f in facts)]
            if fields:
                blocks.append(table('各方案沿线行政区域对照', ['方案',*[title for title,_ in fields]],
                    [[f['name'],*[fn(f) or '—' for _,fn in fields]] for f in facts],
                    [2]+[14/len(fields)]*len(fields)))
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
