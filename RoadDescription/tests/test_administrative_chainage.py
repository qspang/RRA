import geopandas as gpd
from shapely.geometry import LineString, box
from road_description.administration import measure_level


def test_return_visits_overlap_gaps_and_point_contacts():
    areas = gpd.GeoDataFrame({'label':['A','B','C']}, geometry=[box(0,-1,3,1),box(2,-1,4,1),box(5,0,6,2)])
    result = measure_level(LineString([(0,0),(5,0),(0,0)]),areas)
    assert [(r['end_m'],r['labels']) for r in result['runs']]==[(2,['A']),(3,['A','B']),(4,['B']),(6,[]),(7,['B']),(8,['A','B']),(10,['A'])]
    assert result['unresolved_m']==4 and not result['complete']


def test_path_coincident_with_boundary_has_no_unique_interior():
    areas=gpd.GeoDataFrame({'label':['A']},geometry=[box(0,0,5,1)])
    result=measure_level(LineString([(0,0),(5,0)]),areas)
    assert result['unresolved_m']==5


def test_admin_layer_selection_preserves_place_and_empty_extent(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from road_description import administration
    path = tmp_path/'district.gpkg'
    area = gpd.GeoDataFrame({'name':['测试县']}, geometry=[box(0,0,10,10)], crs=3857)
    area.to_file(path,layer='county',driver='GPKG')
    monkeypatch.setattr(administration,'LAYERS',{'county':('county',['name'],None)})
    catalog = SimpleNamespace(offset=(0,0),crs='EPSG:3857',provenance={})
    inside = administration.guangdong_profile(LineString([(1,2),(8,2)]),catalog,path)['county']
    assert inside['complete'] and inside['runs'][0]['labels']==['测试县']
    outside = administration.guangdong_profile(LineString([(11,2),(18,2)]),catalog,path)['county']
    assert not outside['complete'] and outside['areas']=={} and outside['unresolved_m']==7
