"""Route prose for preliminary design reports. Keep measurements in chainage order."""
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

from .administration import area_at
from .facts import tunnel_mark
from .io import read_json
from .presentation import major_event
from .terminology import crossing_feature


@lru_cache(maxsize=1)
def wording():
    return read_json(Path(__file__).resolve().parents[1]/'templates/route_chapters.json')


def merged_intervals(records):
    """Union measured chainages; separated visits must never include the gap."""
    merged = []
    for lo, hi in sorted((r['start_m'], r['end_m']) for r in records):
        if hi <= lo:
            continue
        if merged and lo <= merged[-1][1] + 1e-6:
            merged[-1][1] = max(merged[-1][1], hi)
        else:
            merged.append([lo, hi])
    return merged


def distance_text(metres):
    return f'{metres:.0f}米' if metres < 1000 else f'{metres / 1000:.2f}公里'


def reference_route(facts, config):
    entries = []
    def add(key, text, refs, group):
        entries.append(dict(id=key, text=text, fact_ids=list(dict.fromkeys([key, *refs])), group=group))

    admin = facts.get('administrative_profile') or {}
    villages = admin.get('village', {})
    areas = defaultdict(list)
    first_segment = {}
    events = {e['fact_id']: e for e in facts['events']}
    previous_direction = None
    previous_village = None
    for i, segment in enumerate(facts['segments']):
        direction = segment['direction']
        village = area_at(villages, segment['start_m']) if villages else ''
        place = '在'+village+'境内' if village and village != previous_village else ''
        if i == 0:
            lead = wording()['departure'].format(scheme=facts['name'], start=config['start_name'], direction=direction)
        else:
            key = 'continue' if direction == previous_direction else 'turn'
            lead = wording()[key].format(place=place, direction=direction)
        previous_direction, previous_village = direction, village
        text = lead + '，走线约' + distance_text(segment['length_m'])
        refs, crossings, contacts, boundaries = [], [], [], []
        for e in sorted((events[k] for k in segment['event_ids'] if k in events), key=lambda e:e['start_m']):
            if not major_event(e) and not e.get('rule', {}).get('cross_forbidden'):
                continue
            label, relation = e['label'], e['relation']
            if relation in ('cross', 'traverse') and crossing_feature(e['category']):
                crossings.append(label + ('隧道段（平面投影）' if tunnel_mark(e.get('tunnel')) is True else ''))
            elif relation == 'traverse':
                areas[label].append(e)
                first_segment.setdefault(label, i)
                refs.append(e['fact_id'])
                continue
            elif relation == 'cross':
                boundaries.append(label)
            else:
                contacts.append(label)
            refs.append(e['fact_id'])
        if crossings:
            counts = Counter(crossings)
            names = [label + (f'（{n}处）' if n > 1 else '') for label,n in counts.items()]
            text += '，沿途跨越' + '、'.join(names)
        if boundaries:
            text += '，经过'+'、'.join(dict.fromkeys(boundaries))+'的图示线位，是否穿越其范围待核'
        if contacts:
            text += '，临近'+'、'.join(dict.fromkeys(contacts))+'（仅触及图示边界）'
        add(segment['fact_id'], text+'。', refs, 'route')

    for label, records in areas.items():
        intervals = merged_intervals(records)
        if not intervals:
            continue
        distance = sum(hi-lo for lo,hi in intervals)
        location = area_at(villages, intervals[0][0]) if villages else ''
        if intervals[0][0] <= 1e-6:
            first = '，起点位于该范围内' if not location else '，起点位于'+location+'境内的该范围内'
        else:
            first = ('，起始位置在'+location+'境内') if location else ''
        amount = f'共{len(intervals)}段，累计约' if len(intervals)>1 else '长度约'
        text = f'线路穿越{label}图示范围，{amount}{distance_text(distance)}{first}。'
        if any(e.get('rule', {}).get('cross_forbidden') for e in records):
            text += '该处与现行禁行规则存在冲突，线位需复核。'
        entry = entries[first_segment[label]]
        entry['text'] += text
        entry['fact_ids'] = list(dict.fromkeys([*entry['fact_ids'], *(r['fact_id'] for r in records)]))
    if entries:
        entries[-1]['text'] += '线路最终'+wording()['arrival'].format(end=config['end_name'])+'。'

    parallels = defaultdict(list)
    for run in sorted(facts.get('physical_parallel', []), key=lambda r:r['start_m']):
        parallels[run['label']].append(run)
    if parallels:
        parts, refs = [], []
        for label, records in parallels.items():
            intervals = merged_intervals(records)
            if not intervals:
                continue
            total = sum(hi-lo for lo,hi in intervals)
            label += '（图层未标名）' if all(r.get('has_official_name') is False for r in records) else ''
            parts.append(f'{label}（{len(intervals)}段，合计约{distance_text(total)}）')
            refs.extend(r['fact_id'] for r in records)
        if parts:
            add(refs[0], '按沿线距离和走向核查，线路在部分区段临近并大致平行于'+'、'.join(parts)+'。', refs, 'rule')
    return entries


def county_lengths(counties):
    return '、'.join(f"{c['name']}约{distance_text(c['length_m'])}" for c in counties if 'length_m' in c)


def design_summary(measurements):
    parts = []
    heights = measurements.get('elevation', {})
    if heights.get('min_m') is not None and heights.get('max_m') is not None:
        parts.append(f"沿线DEM有效样点高程约{heights['min_m']:.0f}～{heights['max_m']:.0f}米")
    weather = measurements.get('weather_zones', {})
    if weather.get('records'):
        spans = []
        for field, title, unit in [('wind_ms','风速','m/s'), ('ice_mm','覆冰厚度','mm')]:
            values = sorted({r[field] for r in weather['records'] if r.get(field) is not None})
            if values:
                spans.append(title+'、'.join(f'{v:g}' for v in values)+unit)
        if spans:
            parts.append('按现有风冰区图层，已覆盖区段的'+'，'.join(spans))
    return '。'.join(parts)+'。' if parts else ''


def illustrated_blocks(paragraphs, images, caption, inline):
    """Place each map after the paragraph that cites its evidence."""
    remaining = list(images)
    blocks = []
    figure_count = 0
    for paragraph in paragraphs:
        sources = paragraph['fact_ids']
        blocks.append(dict(type='paragraph', text=paragraph['text'], sources=sources))
        if inline:
            selected = [img for img in remaining if
                        (img['segment_id'] in sources if img.get('segment_id')
                         else bool(set(img.get('fact_ids', [])).intersection(sources)))]
            if selected:
                figure_count += 1
                blocks.append(dict(type='figure_grid', images=selected, caption=f'{caption}（{figure_count}）'))
                remaining = [img for img in remaining if img not in selected]
    if remaining:
        blocks.append(dict(type='figure_grid', images=remaining,
                           caption=f'{caption}（{figure_count+1}）' if figure_count else caption))
    return blocks
