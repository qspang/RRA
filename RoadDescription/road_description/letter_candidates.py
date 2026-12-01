"""Build draft consultation matters from measured GIS events and source identifiers."""
from collections import defaultdict

from .chapter_template import merged_intervals
from .io import digest
from .presentation import major_event
from .terminology import crossing_feature

RELATIONS = {'cross':'跨越', 'traverse':'穿越', 'contact':'临近', 'overlap':'占用'}


def consultation_type(category):
    if any(word in category for word in ('高速','公路','国道','省道','县道','乡道')):
        return 'highway'
    if '铁路' in category:
        return 'railway'
    if any(word in category for word in ('河流','河道','水系')):
        return 'water'
    if '矿' in category:
        return 'mineral'
    if '军事' in category:
        return 'military'
    if '机场' in category or '民航' in category:
        return 'aviation'
    return 'general'


def draft_matters(scheme, jid):
    profile = scheme.get('administrative_profile', {}).get('county', {})
    groups = defaultdict(list)
    for event in scheme['events']:
        if not major_event(event) and not event.get('rule', {}).get('cross_forbidden'):
            continue
        if event['relation'] not in RELATIONS:
            continue
        codes = set()
        for run in profile.get('runs', []):
            if run['end_m'] < event['start_m'] or run['start_m'] > event['end_m']:
                continue
            for label in run['labels']:
                code = profile.get('areas', {}).get(label, {}).get('code')
                if code:
                    codes.add(str(code))
        relation = RELATIONS[event['relation']]
        if event['relation'] in ('cross','traverse') and crossing_feature(event['category']):
            relation = '跨越'
        # Boundary overlaps alone do not establish construction land occupation.
        if event['relation']=='overlap':
            relation = '临近'
        key = (event['feature_uid'], event['label'], consultation_type(event['category']), relation, tuple(sorted(codes)))
        groups[key].append(event)
    items = []
    for key, events in groups.items():
        feature, label, kind, relation, codes = key
        intervals = merged_intervals(events)
        points = {(e['start_m'], e['end_m']) for e in events if e['start_m']==e['end_m']
                  and not any(lo <= e['start_m'] <= hi for lo, hi in intervals)}
        ranges = sorted([*intervals, *points])
        scope = '、'.join(f'K{lo/1000:.3f}' if lo==hi else f'K{lo/1000:.3f}～K{hi/1000:.3f}' for lo,hi in ranges)
        ids = [e['fact_id'] for e in events]
        items.append(dict(id='GIS-'+digest([scheme['id'],key])[:24], featureId=feature,
                          featureName=label, type=kind, relationType=relation,
                          areaCodes=list(codes), scope=scope, segmentId=ids[0],
                          points=f'请核对线路{relation}{label}的管理范围、实施条件及需办理的手续。',
                          evidence=f'报告任务 {jid}，{scheme["name"]}，GIS 事件 '+ '、'.join(ids),
                          sourceJob=jid, sourceScheme=scheme['id'], eventIds=ids,
                          reviewed=False))
    return dict(id=scheme['id'], name=scheme['name'], items=items,
                summary=f'{scheme["name"]}线路长约{scheme["metrics"]["length_m"]/1000:.3f}km。')
