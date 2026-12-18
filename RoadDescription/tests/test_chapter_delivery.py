from types import SimpleNamespace
import requests
import pytest
from road_description.planner import PlannerClient, PlannerError
from road_description.narrative import candidates
from road_description.quality_review import collect_documents
from road_description.io import write_json


def test_every_crossing_is_retained_in_description_even_same_name():
    events=[{'fact_id':f'E{i}','label':'同一条道路','relation':'cross','start_m':i*10} for i in range(5)]
    facts={'id':'n','name':'北方案','events':events,'segments':[{'fact_id':'S','event_ids':[e['fact_id'] for e in events],
           'direction':'西','length_m':100}],'constraints':[],'counties':[],
           'metrics':{'length_m':100,'straight_distance_m':100,'tortuosity':1}}
    result=candidates(facts,{'start_name':'起点','end_name':'终点'})
    assert set(e['fact_id'] for e in events).issubset(result[0]['fact_ids'])
    assert result[0]['text'].count('同一条道路')==5


@pytest.mark.parametrize('failure',[requests.Timeout(),ValueError(),[]])
def test_planner_transport_and_json_errors_have_diagnostics(failure):
    client=PlannerClient('http://fixture')
    def request(*a,**k):
        if isinstance(failure,requests.Timeout):raise failure
        def decode():
            if isinstance(failure,ValueError):raise failure
            return failure
        return SimpleNamespace(ok=True,status_code=200,json=decode)
    client.session.request=request
    with pytest.raises(PlannerError):client.call('GET','/api/health')
    assert client.last_failure['error_type'] in ('Timeout','InvalidJSON','InvalidShape')


def test_registering_description_does_not_double_count_document_review(tmp_path):
    doc=tmp_path/'路径方案描述_联调样章.docx'
    result=tmp_path/'agents/route_description/result.json'
    write_json(result,{'agent':{'sections':['3.3.1','3.3.2']}})
    write_json(tmp_path/'agents/agent_run.json',{'results':{'route_description':{
        'result_json':str(result),'documents':[{'docx':str(doc)}]}}})
    assert len(collect_documents(tmp_path))==1


def test_dem_profile_preserves_station_and_nodata_instead_of_bridging_gap(tmp_path):
    import numpy as np
    import rasterio
    from rasterio.transform import from_origin
    from shapely.geometry import LineString
    from report_agents.common.gis import elevation
    path=tmp_path/'dem.tif'
    with rasterio.open(path,'w',driver='GTiff',width=4,height=1,count=1,dtype='float32',
                       crs='EPSG:4548',transform=from_origin(100,110,10,10),nodata=-9999) as ds:
        ds.write(np.array([[10,-9999,30,40]],dtype='float32'),1)
    ctx=SimpleNamespace(options={'dem_path':str(path),'elevation_step_m':10},root=tmp_path,cache={},
                        catalog=SimpleNamespace(crs='EPSG:4548',offset=[-100,-100]))
    result=elevation(ctx,LineString([(5,5),(35,5)]))
    assert result['status']=='partial' and result['valid_samples']==3
    assert result['profile']==[{'chainage_m':0.,'height_m':10.},{'chainage_m':10.,'height_m':None},
                               {'chainage_m':20.,'height_m':30.},{'chainage_m':30.,'height_m':40.}]
    assert result['min_m']==10 and result['max_m']==40 and result['sha256']


def test_partial_crossing_design_does_not_hide_remaining_requirements():
    from report_agents.route_compliance.agent import design_text,design_missing
    design={'status':'confirmed_input','input':{'span_m':500}}
    assert set(design_missing(design))=={'跨越方式（塔型排列）','耐张段长度','净空说明','导地线接头要求'}
    # The reference-facing report does not require an unprovided design angle.
    assert '设计跨越角' not in design_text(design)
    text=design_text(design)
    assert '500m' in text and '耐张段长度' in text and '净空' in text and '待设计资料确认' in text


def test_report_page_with_only_header_and_footer_is_empty():
    import pymupdf
    from road_description.quality_review import empty_body_pages
    pdf=pymupdf.open()
    page=pdf.new_page(width=595,height=842)
    page.insert_text((70,45),'Header');page.insert_text((290,800),'37')
    assert empty_body_pages(pdf)==[1]
    page.insert_text((70,120),'Report body')
    assert empty_body_pages(pdf)==[]
    pdf.close()


def test_reference_deduplicates_disjoint_and_overlapping_intervals_without_bridging_gaps():
    from road_description.chapter_template import reference_route
    events = [dict(fact_id=f'e{i}', label='甲保护区', category='水源保护区', relation='traverse',
                   start_m=a, end_m=b) for i,(a,b) in enumerate([(100,300),(250,400),(700,800)])]
    parallel = [dict(fact_id=f'p{i}', label='乙线', has_official_name=True, start_m=a, end_m=b)
                for i,(a,b) in enumerate([(0,300),(200,500),(800,900)])]
    f = dict(id='n',metrics={'length_m':1000},name='北方案', events=events, physical_parallel=parallel, segments=[
        dict(fact_id='s', start_m=0, direction='西南', length_m=1000, event_ids=[e['fact_id'] for e in events])])
    values = reference_route(f,dict(start_name='起点',end_name='终点'))
    text = ''.join(e['text'] for e in values)
    from road_description.chapter_template import merged_intervals
    assert merged_intervals(events)==[[100,400],[700,800]]
    assert merged_intervals(parallel)==[[0,500],[800,900]]
    assert text.count('甲保护区')==1 and '跨越甲保护区' in text
    assert all(term not in text for term in ('乙线','累计','米','合计','段，'))


def test_reference_places_images_with_evidence_and_retains_unmatched_material():
    from road_description.chapter_template import illustrated_blocks
    paras = [dict(text='沿线走向。',fact_ids=['s']),dict(text='穿越保护范围。',fact_ids=['e'])]
    imgs = [dict(id='map',fact_ids=['s']),dict(id='reserve',fact_ids=['e']),dict(id='site')]
    blocks = illustrated_blocks(paras,imgs,'图3.3-2 北方案沿线情况', True)
    assert [b['type'] for b in blocks] == ['paragraph','figure_grid','paragraph','figure_grid','figure_grid']
    assert [img['id'] for b in blocks for img in b.get('images',[])] == ['map','reserve','site']
