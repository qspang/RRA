"""Project-independent coverage for route prose beyond bend points."""

from math import atan2, degrees
from shapely.geometry import LineString, box
from report_agents.common.environment import county_weather
from road_description.route_detail import (
    approach_corridor,
    corridor_places,
    county_transition,
    nearby_landmarks,
    representative_parallel,
    valley_landmarks,
)
from road_description.route_story import route_entries, summary_entry
from road_description.route_writer import check_prose, write_route


class Features:
    def __init__(self, *items):
        self.items = items

    def nearby(self, route, margin):
        return [
            item for item in self.items if item["geometry"].distance(route) <= margin
        ]

    @staticmethod
    def bearing(a, b):
        return degrees(atan2(b[0] - a[0], b[1] - a[1])) % 360


def landmark(uid, label, x, y, category="水库"):
    return dict(
        uid=uid,
        name=label,
        label=label,
        category=category,
        geometry=box(x, y, x + 50, y + 50),
    )


def profile(*runs):
    return dict(
        complete=True,
        areas={k: dict(name=k) for a, b, k in runs},
        runs=[dict(start_m=a, end_m=b, labels=[k]) for a, b, k in runs],
    )


def facts():
    return dict(
        id="alt_8",
        name="沿湖方案",
        events=[],
        turns=[],
        segments=[dict(start_m=0, end_m=10000, fact_id="seg", direction="东")],
        metrics=dict(length_m=10000, straight_distance_m=10000, tortuosity=1),
        administrative_profile={
            "village": profile(
                (0, 3000, "甲村"),
                (3000, 5500, "乙村"),
                (5500, 6200, "丙村"),
                (6200, 10000, "丁村"),
            )
        },
    )


def test_straight_route_places_distinct_features_in_order_without_inventing_intent():
    route = LineString([(0, 0), (10000, 0)])
    data = facts()
    catalog = Features(
        landmark(1, "远山水库", 7400, 100),
        landmark(2, "青石大桥", 500, -400, "乡道"),
        landmark(3, "石门水库", 3000, 200),
        landmark(4, "石门水库", 4600, -20),
        landmark(5, "学校甲", 2400, 1300, "学校"),
        landmark(6, "禁止建设区", 1600, 10),
        landmark(7, "远山水库", 8500, 300),
        landmark(8, "青溪水库", 9000, -50),
    )
    selected = nearby_landmarks(route, catalog, data)
    assert [(m["label"], m["side"]) for m in selected] == [
        ("青石大桥", "北"),
        ("远山水库", "南"),
    ]
    assert len(nearby_landmarks(route, catalog, data, 200)) == 1
    data["nearby_landmarks"] = selected
    entries = route_entries(data, {"start_name": "甲站", "end_name": "乙站"})
    result = write_route(entries, {}, None)
    text = "".join(p["text"] for p in result["paragraphs"])
    assert "从青石大桥北侧经过" in text and "从远山水库南侧经过" in text
    assert text.index("青石大桥") < text.index("远山水库")
    assert "避让" not in text and "跨越" not in text
    for entry in entries:
        assert check_prose(entry, entry["text"]) == entry["text"]
    # An unrelated route that crosses the reservoir must not inherit this side.
    moved = LineString([(10000, 120), (0, 120)])
    assert not any(
        m["label"] == "远山水库" for m in nearby_landmarks(moved, catalog, data)
    )


def test_corridor_ends_before_real_crossing_and_uses_common_span():
    f = facts()
    f["physical_parallel"] = [
        dict(fact_id=k, label=k, has_official_name=True, start_m=a, end_m=b)
        for a, b, k in [
            (0, 3200, "干线"),
            (4700, 6600, "茶园线"),
            (4800, 6500, "湖滨线"),
        ]
    ]
    f["events"] = [
        dict(
            fact_id="e" + k,
            start_m=at,
            label=k,
            name=k,
            category="输电线路",
            relation="cross",
        )
        for k, at in [("茶园线", 7000), ("湖滨线", 7300)]
    ]
    main = representative_parallel(f)
    assert len(approach_corridor(f, main)) == 2
    assert corridor_places(f, 4800, 6500) == ("乙村", "丙村", "丁村")
    text = "".join(p["text"] for p in route_entries(f, {}))
    assert "从乙村经丙村至丁村一带" in text
    assert text.index("茶园线和湖滨线大致平行") < text.index("先后跨越茶园线和湖滨线")
    f["events"][0]["tunnel"] = True
    f["events"][1]["start_m"] = 5900
    assert approach_corridor(f, main) is None


def test_valley_requires_measured_traverse_and_named_locality():
    f = facts()
    f["terrain"] = [
        dict(fact_id=k, category="山谷", start_m=a, end_m=b, relation=r)
        for k, a, b, r in [("a", 3200, 3650, "traverse"), ("b", 5000, 5500, "contact")]
    ]
    assert [(place, v["fact_id"]) for _, place, v in valley_landmarks(f)] == [
        ("乙村", "a")
    ]
    f["administrative_profile"] = {}
    assert not list(valley_landmarks(f))


def test_weather_requires_all_county_visits_and_disallows_mixed_zones():
    route = LineString([(0, 0), (100, 0)])
    admin = {"county": profile((0, 30, "甲县"), (30, 90, "乙县"), (90, 100, "甲县"))}
    groups = {
        (22, 5): [box(-10, -10, 30, 10), box(90, -10, 110, 10)],
        (27, 0): [box(30, -10, 90, 10)],
    }
    records = county_weather(route, admin, groups)
    assert [row["wind_ms"] for row in records] == [22, 27]
    f = facts()
    f["design_profile"] = {
        "weather_zones": dict(status="measured", records=records, by_county=records)
    }
    assert "甲县境内风速为22m/s" in summary_entry(f)["text"]
    groups[(27, 0)].append(box(91, -10, 101, 10))
    assert county_weather(route, admin, groups) == []


def test_town_names_require_matching_county_parents():
    town = profile((0, 3000, "松园镇"), (3000, 4000, "白石镇"))
    f = {"administrative_profile": {"town": town}}
    assert county_transition(f, "甲县", "乙县", 3000) == "由甲县进入乙县"
    town["areas"]["松园镇"]["parents"] = ["甲县"]
    town["areas"]["白石镇"]["parents"] = ["乙县"]
    assert county_transition(f, "甲县", "乙县", 3000) == "由甲县松园镇进入乙县白石镇"


def test_review_uses_published_references_instead_of_ranking_features_again():
    from road_description.route_detail import cited_details
    import pytest

    f = facts()
    f["physical_parallel"] = [
        dict(fact_id="main", start_m=100, end_m=4100, label="一线"),
        dict(fact_id="other", start_m=4500, end_m=6600, label="二线"),
    ]
    f["terrain"] = [
        dict(fact_id="v1", start_m=1000, end_m=2000),
        dict(fact_id="v2", start_m=4000, end_m=4150),
    ]
    draft = dict(
        candidates=[
            dict(
                outline=[
                    dict(kind="parallel", fact_ids=["main", "other"]),
                    dict(kind="valley", fact_ids=["v2"]),
                ]
            )
        ]
    )
    reviewed = cited_details(f, draft)
    assert [r["label"] for r in reviewed["physical_parallel"]] == ["一线", "二线"]
    assert reviewed["physical_parallel"][1]["via_place"] == "丙村"
    assert [r["place"] for r in reviewed["terrain"]] == ["乙村"]
    f["terrain"].pop()
    with pytest.raises(ValueError, match="v2"):
        cited_details(f, draft)
