"""Combine nearby major objects into illustrated scenes, not inferred engineering spans."""
from shapely.geometry import LineString
from road_description.presentation import crossing_scenes, crossing_names
from road_description.figures import draw_map
from ..common.report import prose


def render_scenes(ctx,fact,events,out):
    blocks=[];figures=[];route=LineString(fact['path'])
    for index,group in enumerate(crossing_scenes(events),1):
        names='、'.join(crossing_names(group))
        a,b=group[0]['start_m'],group[-1]['start_m'];station=f'K{a/1000:.3f}' if b-a<1 else f'K{a/1000:.3f}～K{b/1000:.3f}'
        places=list(dict.fromkeys(e['admin_location'].split('、')[-1] for e in group if e.get('admin_location')))
        where='在'+'、'.join(places)+'一带' if places else ''
        blocks.append(prose(f'（{index}）线路{where}跨越{names}。'))
        xs=[e['xy'][0] for e in group];ys=[e['xy'][1] for e in group]
        focus=dict(group[0],label='主要跨越场景',xy=list(route.interpolate((a+b)/2).coords[0]))
        figure=draw_map(ctx.catalog,[fact],out/'figures'/f'scene_{index:02d}.png',f'主要跨越位置 {station}',
            bounds=[min(xs)-900,min(ys)-900,max(xs)+900,max(ys)+900],focus=focus,overview=False)
        for e in group:
            figures.append(dict(figure,event_id=e['event_id'],scene_id=fact['id']+f'_scene_{index}',
                scene_event_ids=[x['event_id'] for x in group],source_uids=e['source_uids']))
        blocks.append({'type':'figure','width_cm':11.2,'path':figure['path'],'caption':f'图3.4.8-{index} {names}位置示意'})
    return blocks,figures
