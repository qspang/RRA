"""Route prose for preliminary design reports. Keep measurements in chainage order."""
from functools import lru_cache
from pathlib import Path

from .io import read_json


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
    from .route_story import route_entries
    return route_entries(facts,config)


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
                label=f'{caption}（{figure_count}）'
                if len(selected)==1 and selected[0].get('route_section'):
                    label=caption.replace('-1 ',f'-{figure_count} ',1)
                blocks.append(dict(type='figure_grid', images=selected, caption=label))
                remaining = [img for img in remaining if img not in selected]
    if remaining:
        blocks.append(dict(type='figure_grid', images=remaining,
                           caption=f'{caption}（{figure_count+1}）' if figure_count else caption))
    return blocks
