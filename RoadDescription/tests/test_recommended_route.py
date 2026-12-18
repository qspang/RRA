"""The evidence keeps all candidates while a publication follows one route."""

import math
import pytest
from docx import Document
from shapely.geometry import LineString, box

from report_agents.common.selection import rank_routes
from report_agents.assembly import unified_blocks
from road_description.route_story import turn_evidence, route_entries, summary_entry
from road_description.report_files import document_paths
from road_description.terminology import check_document
from road_description.presentation import published_crossing
from road_description.reviewed_book import scoped_paragraphs


class Map:
    def __init__(self, *features):
        self.features = features

    def nearby(self, shape, margin=0):
        return [f for f in self.features if shape.distance(f["geometry"]) <= margin]

    @staticmethod
    def bearing(a, b):
        return math.degrees(math.atan2(b[0] - a[0], b[1] - a[1])) % 360


def area(uid, label, rect):
    return dict(
        uid=uid, name=label, label=label, category="一级水源保护区", geometry=box(*rect)
    )


def test_turn_angle_strict_and_duplicate_points():
    for angle, expected in [(15, 0), (15.01, 1), (-14.9, 0), (-30, 1)]:
        r = math.radians(angle)
        path = LineString(
            [(0, 0), (0, 10), (0, 10), (math.sin(r) * 20, 10 + math.cos(r) * 20)]
        )
        assert len(turn_evidence(path, Map(), "route")) == expected


def test_turn_uses_actual_bypass_and_excludes_same_name_entered_elsewhere():
    route = LineString([(0, 0), (100, 0), (100, 100)])
    catalog = Map(
        area("a", "甲保护区", (40, 40, 60, 60)),
        area("b", "乙保护区", (95, 60, 105, 80)),
        area("c", "乙保护区", (35, 43, 57, 58)),
        area("d", "丙保护区", (150, 70, 180, 99)),
        area("e", "丁保护区", (110, -5, 150, 5)),
    )
    (turn,) = turn_evidence(route, catalog, "r", 100)
    assert (
        turn["angle_deg"] == 90 and turn["start_m"] == 100 and turn["direction"] == "北"
    )
    assert {o["source_uid"]: o["basis"] for o in turn["objects"]} == {
        "a": "shortcut",
        "e": "continuation",
        "d": "nearby",
    }
    assert all(o["label"] != "乙保护区" for o in turn["objects"])


def test_no_projection_or_parallel_counts_in_published_prose():
    facts = dict(
        id="a",
        name="甲方案",
        metrics={"length_m": 3000, "straight_distance_m": 2400, "tortuosity": 1.25},
        segments=[dict(fact_id="s", start_m=0, direction="东")],
        endpoint_sites={"start": "甲电厂"},
        events=[
            dict(
                category="高速公路",
                label=label,
                name=label,
                start_m=i * 10,
                relation="cross",
                fact_id=f"e{i}",
                tunnel=t,
            )
            for i, (label, t) in enumerate(
                [("甲高速", "T"), ("乙高速", "F"), ("乙高速", "F")]
            )
        ],
    )
    body = "".join(
        e["text"]
        for e in route_entries(facts, dict(start_name="线路起点", end_name="乙站"))
    )
    assert "从甲电厂起" in body and "接至乙站" in body and "甲高速" not in body
    assert (
        "跨越乙高速" in body
        and body.count("乙高速") == 1
        and not any(w in body for w in ["处", "米", "km", "投影"])
    )
    assert "曲折系数1.250" in summary_entry(facts)["text"]
    assert not published_crossing(dict(category="高速公路", tunnel=["T", "F"]))


def test_rank_and_publish_one_without_losing_other_candidates():
    north = dict(
        id="route1",
        name="北方案",
        length_m=41000,
        redline_m=9000,
        constraints=[],
        crossings=3,
        rejected=False,
    )
    south = dict(north, id="route2", name="南方案", length_m=43000, redline_m=4500)
    east = dict(south, id="route3", name="东方案")
    routes = [north, south, east]
    result = rank_routes(routes, {})
    assert result["text"].count("4.500km") == 1
    assert result["recommended_scheme_id"] == "route2" and "4.500km" in result["text"]
    assert (
        rank_routes([north, dict(south, rejected=True)], {})["recommended_scheme_id"]
        == "route1"
    )
    assert (
        rank_routes(routes, {"recommended_scheme_id": "route1"})[
            "recommended_scheme_id"
        ]
        == "route1"
    )
    with pytest.raises(ValueError):
        rank_routes([dict(r, rejected=True) for r in routes], {})
    parts = {r["id"]: dict(blocks=[{"text": r["name"]}]) for r in routes}
    blocks = unified_blocks(
        {"blocks": [], "recommendation": result},
        {"selection": "route2", "schemes": parts},
    )
    assert blocks == [{"text": "南方案"}] and len(parts) == 3
    job = dict(routes=routes, recommended_scheme_id="route2")
    assert set(document_paths(job)) == {
        "description",
        "comparison",
        "route2",
        "assembly",
    }
    assert len(document_paths(dict(routes=routes))) == 6


def test_reviewed_book_preserves_recommended_route_scope():
    doc = Document()
    for text in [
        "3.3.2 综合技术经济比较",
        "比较。",
        "南方案路径合规性分析",
        "3.4.8 主要跨越",
        "南线跨越甲河。",
    ]:
        doc.add_paragraph(text)
    keys = [
        key for _, key, _ in scoped_paragraphs(doc, "assembly", {"南方案": "route2"})
    ]
    assert ("3.4.8", "route2", "南线跨越甲河。") in keys


@pytest.mark.parametrize(
    "phrase", ["线位需复核", "走不通", "平面投影", "（ 4 处 ）", "现行禁行规则"]
)
def test_publication_guard_checks_split_table_runs(phrase):
    doc = Document()
    p = doc.add_table(rows=1, cols=1).cell(0, 0).paragraphs[0]
    p.add_run(phrase[:2])
    p.add_run(phrase[2:])
    with pytest.raises(ValueError):
        check_document(doc)


def test_reader_opens_route_instead_of_empty_parent():
    from road_description.workbench_document import content
    from road_description.workbench_assistant import chapter_evidence

    doc = Document()
    for text in ("3.3  路径方案", "3.3.1  南方案路径", "线路经甲村。"):
        doc.add_paragraph(text)
    blocks = content(doc)
    assert blocks[0]["text"] == "3.3.1  南方案路径"
    assert "线路经甲村" in str(chapter_evidence(blocks, {}, 0))


def test_shortcut_must_cut_interior_in_both_windows():
    from road_description.avoidance import selected_object, relation_phrase, _interior_m

    route = LineString([(0, 0), (100, 0), (100, 100)])
    # A 100 m chord just clips the corner. A 90 m chord misses it completely.
    narrow = area("n", "保护区A", (45, 45, 51, 51))
    (t,) = turn_evidence(route, Map(narrow), "r", 100)
    obj = selected_object(t)
    assert obj["chord_inside_m"] > 5 and obj["short_chord_inside_m"] == 0
    assert obj["basis"] == "nearby" and "绕" not in relation_phrase(obj)
    assert _interior_m(LineString([(0, 0), (80, 0)]), box(10, 0, 60, 40)) == 0
    assert _interior_m(LineString([(0, 0), (50, 50)]), box(10, 20, 20, 30)) == 0


def test_shortcut_does_not_span_the_next_turn():
    from road_description.avoidance import selected_object

    route = LineString([(0, 0), (100, 0), (100, 10), (200, 10)])
    turns = turn_evidence(route, Map(area("a", "甲保护区", (60, 2, 85, 8))), "r", 100)
    assert len(turns) == 2
    for t in turns:
        assert t["window_m"] == 10
        assert selected_object(t) is None or selected_object(t)["basis"] != "shortcut"


def test_unnamed_parcels_are_not_a_category_wide_bypass():
    route = LineString([(0, 0), (100, 0), (100, 100)])

    def farm(uid, rect):
        return dict(area(uid, "基本农田", rect), name="", category="基本农田")

    (t,) = turn_evidence(
        route, Map(farm("a", (40, 40, 60, 60)), farm("b", (95, 60, 105, 70))), "r", 100
    )
    assert t["selected_uid"] is None
    assert {(x["source_uid"], x["reason"]) for x in t["excluded"]} == {
        ("a", "same_category"),
        ("b", "intersects"),
    }


def test_both_sides_are_measured_and_ray_alone_is_never_a_bypass():
    from road_description.avoidance import relation_phrase, selected_object

    route = LineString([(0, 0), (100, 0), (100, 100)])
    (t,) = turn_evidence(
        route,
        Map(
            area("a", "甲保护区", (40, 40, 60, 60)),
            area("b", "乙保护区", (110, -5, 125, 5)),
        ),
        "r",
        100,
    )
    assert t["selected_uid"] == "a"
    obj = selected_object(t)
    assert relation_phrase(obj) == "为避让甲保护区，由其南侧转至东侧"
    assert obj["incoming"]["station_m"] < 100 < obj["outgoing"]["station_m"]
    ray = next(o for o in t["objects"] if o["source_uid"] == "b")
    assert ray["basis"] == "continuation" and "经过" in relation_phrase(ray)
    assert not any(w in relation_phrase(ray) for w in ("绕", "避开", "沿"))


def test_same_name_references_and_touched_objects_do_not_produce_detours():
    route = LineString([(0, 0), (100, 0), (100, 100)])
    first = dict(area("a", "甲保护区", (40, 40, 60, 60)), label="甲保护区（A）")
    second = dict(area("b", "甲 保护区", (100, 30, 150, 90)), label="甲保护区（B）")
    (t,) = turn_evidence(route, Map(first, second), "r", 100)
    assert t["selected_uid"] is None
    assert {o["reason"] for o in t["excluded"]} == {"same_name", "intersects"}


def test_turn_audit_refuses_mismatched_paragraphs(tmp_path):
    from road_description.avoidance import write_turn_audit

    line = LineString([(0, 0), (100, 0), (100, 100)])
    turns = turn_evidence(line, Map(area("a", "甲保护区", (40, 40, 60, 60))), "r", 100)
    f = dict(id="r", name="甲方案", turns=turns)
    with pytest.raises(ValueError, match="转角地物证据与正文不一致"):
        write_turn_audit(tmp_path, dict(schemes=[f]), {"r": {"paragraphs": []}})


def test_road_number_cannot_migrate_to_another_village():
    from road_description.presentation import crossing_rows

    event = dict(
        category="县道",
        label="县道（X072）",
        admin_location="大埔县、莲塘村",
        presentation_included=True,
    )
    other = dict(event, label="县道", admin_location="大埔县、坑头村")
    assert crossing_rows(
        [event, event, other, dict(other, presentation_included=False)]
    ) == [["县道", "县道X072", "莲塘村"], ["县道", "—", "坑头村"]]


def test_long_bend_can_find_a_bypass_beyond_old_distance_limit():
    from road_description.avoidance import selected_object

    route = LineString([(0, 0), (1000, 0), (1000, 1000)])
    (turn,) = turn_evidence(
        route, Map(area("a", "甲保护区", (480, 390, 590, 530))), "r"
    )
    assert turn["tested_windows_m"] == [1000]
    obj = selected_object(turn)
    assert obj["basis"] == "shortcut" and obj["distance_m"] == 390


def test_local_bypass_uses_its_own_chords_and_respects_radius():
    from road_description.avoidance import selected_object

    route = LineString([(0, 0), (1000, 0), (1000, 1000)])
    catalog = Map(area("a", "甲保护区", (720, 190, 790, 280)))
    (turn,) = turn_evidence(route, catalog, "r")
    assert turn["tested_windows_m"] == [1000, 500]
    assert turn["window_m"] == 500
    obj = selected_object(turn)
    assert obj["basis"] == "shortcut"
    assert min(obj["chord_inside_m"], obj["short_chord_inside_m"]) > 5
    assert turn["chord_xy"] == [(500, 0), (1000, 500)]
    (limited,) = turn_evidence(route, catalog, "r", radius=200)
    assert limited["tested_windows_m"] == [200]
    assert selected_object(limited) is None


def test_shorter_window_keeps_original_same_category_exclusions():
    route = LineString([(0, 0), (1000, 0), (1000, 1000)])
    a = dict(area("a", "基本农田", (720, 190, 790, 280)), name="", category="基本农田")
    b = dict(area("b", "基本农田", (990, 750, 1020, 790)), name="", category="基本农田")
    (turn,) = turn_evidence(route, Map(a, b), "r")
    assert turn["tested_windows_m"] == [1000, 500]
    assert turn["selected_uid"] is None
    assert {ex["reason"] for ex in turn["excluded"]} == {"same_category", "intersects"}


def test_verified_avoidance_cites_side_and_audits_the_motion():
    from road_description.avoidance import published_relation

    line = LineString([(0, 0), (100, 0), (100, 100)])
    (turn,) = turn_evidence(
        line,
        Map(
            area("a", "甲保护区", (40, 40, 60, 60)),
            area("b", "禁止建设区", (30, 30, 70, 70)),
        ),
        "r",
        100,
    )
    assert turn["selected_uid"] == "a"
    assert any(e["reason"] == "control" for e in turn["excluded"])
    f = dict(
        id="r",
        name="测试方案",
        metrics=dict(length_m=200),
        turns=[turn],
        segments=[dict(fact_id="s", start_m=0, direction="东")],
        events=[],
    )
    entries = route_entries(f, {})
    phrase = published_relation(turn, entries)
    assert "为避让甲保护区" in phrase and "由其南侧转至东侧" in phrase
    assert "绕" not in phrase and "禁止建设区" not in str(entries)
