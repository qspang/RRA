"""Route writer contract: reorderings and unsupported relations fail closed."""

import json
from copy import deepcopy

import pytest

from road_description.route_story import (
    route_entries,
    summary_entry,
    representative_parallel,
)
from road_description.route_writer import check_prose, write_route, validate_draft


def paragraph(key, *expressions):
    return dict(
        id=key,
        group="route",
        fact_ids=[key, "source_" + key],
        text="，".join(expressions) + "。",
        outline=[dict(kind="cross", terms=[[t] for t in expressions])],
    )


def entries():
    return [
        paragraph("L1", "在甲村", "跨越乙线"),
        paragraph("L2", "折向西南", "穿越丙保护区"),
        dict(id="M", group="summary", text="路径长3.1km。", fact_ids=["M"]),
    ]


def test_model_authors_prose_and_repairs_only_bad_paragraph():
    requests = []

    def model(config, messages):
        requests.append((config["_purpose"], json.loads(messages[-1]["content"])))
        if len(requests) == 1:
            return {"L1": "线路在甲村附近跨越乙线。", "L2": "折向东，避让丙保护区。"}, {
                "total_tokens": 9
            }
        return {"L2": "随后折向西南，穿越丙保护区。"}, {"total_tokens": 5}

    draft = write_route(entries(), {"enabled": True}, model)
    assert [req[0] for req in requests] == ["route_draft", "route_revision"]
    assert set(requests[1][1]["事实"]) == {"L2"}
    assert draft["mode"] == "llm_authored" and draft["usage"]["total_tokens"] == 14
    assert [p["text"] for p in draft["paragraphs"]] == [
        "线路在甲村附近跨越乙线。",
        "随后折向西南，穿越丙保护区。",
        "路径长3.1km。",
    ]
    assert draft["paragraphs"][1]["fact_ids"] == ["L2", "source_L2"]
    broken = deepcopy(draft)
    broken["paragraphs"][-1]["text"] = "路径长3.2km。"
    with pytest.raises(ValueError):
        validate_draft(broken)
    draft["paragraphs"][0]["fact_ids"] = []
    with pytest.raises(ValueError):
        validate_draft(draft)


@pytest.mark.parametrize(
    "value",
    [
        "跨越乙线，在甲村。",
        "在甲村，未跨越乙线。",
        "在甲村，跨越乙线后再跨越乙线。",
        "在甲村，跨越乙线，避让丙村。",
        "在甲村，经丙镇跨越乙线。",
        "在甲村。跨越乙线。",
        "在甲村，为了避让学校，跨越乙线。",
        "在甲村，沿国道G123行进3km，跨越乙线。",
        "在甲村，跨越乙线，需复核。",
        ["L1"],
        None,
    ],
)
def test_added_names_intent_distance_wrong_order_or_missing_content_are_rejected(value):
    with pytest.raises(ValueError):
        check_prose(entries()[0], value)


def test_invalid_partial_or_offline_calls_keep_an_honest_fallback():
    def bad(config, messages):
        return {"L1": "在甲村附近跨越乙线。", "L2": "折向西南，绕开丙保护区。"}, {}

    r = write_route(entries(), {"enabled": True, "validation_retries": 0}, bad)
    assert r["mode"] == "llm_partial" and r["fallback_ids"] == ["L2"]
    assert r["paragraphs"][1]["text"] == "折向西南，穿越丙保护区。"

    def fail(*args):
        raise RuntimeError("secret")

    r = write_route(entries(), {"enabled": True}, fail)
    assert r["mode"] == "deterministic_after_model_failure" and "secret" not in str(r)
    r = write_route(entries(), {"enabled": False}, fail)
    assert r["mode"] == "deterministic" and not r["model_validation"]


def facts():
    return dict(
        id="n",
        name="北方案",
        metrics=dict(length_m=12000, straight_distance_m=10000, tortuosity=1.2),
        events=[],
        segments=[dict(fact_id="n_S1", start_m=0, direction="南")],
        turns=[],
    )


def test_keep_one_continuous_parallel_and_repeat_real_crossings_only():
    f = facts()

    def event(i, station, name="甲高速", tunnel="F"):
        return dict(
            name=name,
            category="高速公路" if name else "通航河流",
            label=name or "通航河流",
            start_m=station,
            relation="cross",
            fact_id=str(i),
            tunnel=tunnel,
        )

    f["events"] = [
        event(1, 500),
        event(2, 520),
        event(3, 3100, tunnel="T"),
        event(4, 7000),
        event(5, 7100, ""),
        event(6, 11200, ""),
    ]
    f["physical_parallel"] = [
        dict(
            fact_id="P" + str(i),
            label=n,
            start_m=lo,
            end_m=hi,
            has_official_name=bool(n),
        )
        for i, (n, lo, hi) in enumerate(
            [
                ("", 100, 9900),
                ("甲线", 500, 1600),
                ("甲线", 2400, 3600),
                ("乙线", 4000, 6200),
            ]
        )
    ]
    assert representative_parallel(f)["fact_id"] == "P3"
    legs = route_entries(f, {})
    s = "".join(e["text"] for e in legs)
    assert s.count("甲高速") == 2 and s.count("再次跨越甲高速") == 1
    assert s.count("大致平行") == 1 and "与乙线大致平行" in s
    assert "再次跨越通航河流" not in s and "甲线" not in s and "km" not in s
    assert "P3" in legs[0]["fact_ids"]


def test_summary_is_bound_to_measured_and_confirmed_data():
    f = facts()
    f["design_profile"] = dict(
        elevation=dict(min_m=2, max_m=450, highest_place="甲村"),
        weather_zones=dict(
            status="measured",
            layers=["五十年一遇风区与五十年一遇冰区"],
            records=[dict(wind_ms=25, ice_mm=0)],
        ),
        vegetation=dict(status="pending", text="测试植被"),
        pollution=dict(status="confirmed_input", text="沿线经过B级污区。"),
        terrain=dict(
            complete=True,
            totals=[
                dict(length_m=7000, **{"class": "丘陵"}),
                dict(length_m=5000, **{"class": "山地"}),
            ],
        ),
    )
    s = summary_entry(f)["text"]
    assert all(
        k in s
        for k in ["五十年一遇", "甲村", "丘陵", "部分区段为山地", "0mm", "B级污区"]
    )
    assert "测试植被" not in s
    f["design_profile"]["weather_zones"]["status"] = "partial"
    assert "有风冰资料的区段" in summary_entry(f)["text"]


def test_final_leg_must_not_depart_the_origin_again():
    with pytest.raises(ValueError, match="起点"):
        check_prose(entries()[0], "出线后在甲村跨越乙线。")


def test_repeated_crossing_review_pairs_real_visits_not_carriageways():
    from road_description.quality_review import repeat_evidence

    f = facts()
    f["events"] = [
        dict(
            fact_id=str(i),
            category="高速公路",
            label="甲高速G123",
            name="甲高速",
            relation="cross",
            start_m=m,
            tunnel=mark,
        )
        for i, (m, mark) in enumerate(
            [(300, "F"), (318, "F"), (2100, "T"), (8300, "F"), (8315, "F")]
        )
    ]
    draft = {"candidates": route_entries(f, {})}
    (pair,) = repeat_evidence(f, draft)
    assert [pair[k]["station_m"] for k in ("previous", "current")] == [300, 8300]
    assert sum(x["text"].count("再次跨越") for x in draft["candidates"]) == 1


def test_nearest_feature_at_endpoint_does_not_establish_connection():
    f = facts()
    obj = dict(
        label="甲变电站",
        side="东",
        source_uid="station",
        station_m=12000,
        basis="nearby",
    )
    f["turns"] = [
        dict(
            fact_id="turn",
            direction="西",
            start_m=11700,
            objects=[obj],
            selected_uid="station",
        )
    ]
    f["departure_direction"] = "南"
    text = "".join(e["text"] for e in route_entries(f, dict(end_name="终点")))
    assert "地处甲变电站东侧" in text and "接至甲变电站" not in text


def test_story_groups_a_chain_of_crossings_but_keeps_restrictions_in_evidence():
    f = facts()
    for i, (name, category, relation) in enumerate(
        [
            ("禁止建设区", "禁止建设区", "traverse"),
            ("甲高速", "高速公路", "cross"),
            ("乙湿地", "湿地公园", "traverse"),
            ("丙江", "通航河流", "cross"),
        ]
    ):
        f["events"].append(
            dict(
                fact_id=f"e{i}",
                label=name,
                name=name,
                category=category,
                start_m=i * 20,
                end_m=i * 20 + 5,
                relation=relation,
                rule={"cross_forbidden": i in (0, 2)},
            )
        )
    before = deepcopy(f)
    (entry,) = route_entries(f, {})
    assert f == before
    assert "禁止建设区" not in str(entry) and "穿越" not in entry["text"]
    assert "先后跨越甲高速、乙湿地和丙江" in entry["text"]
    assert entry["outline"][1]["fact_ids"] == ["e1", "e2", "e3"]
    assert check_prose(entry, entry["text"]) == entry["text"]


def test_link_matching_handles_overlapping_words_and_keeps_the_village():
    entry = paragraph("L", "行至乙村", "跨越甲河")
    entry["style"] = "continuous_route"
    entry["outline"][0]["terms"][0].append("至乙村")
    text = "线路继续前行至乙村，并在此跨越甲河。"
    assert check_prose(entry, text) == text
    for bad in ("在乙村跨越甲河。", "行至乙村，跨越甲河。", "线路行至丙村，跨越甲河。"):
        with pytest.raises(ValueError):
            check_prose(entry, bad)


@pytest.mark.parametrize(
    "bad",
    [
        "在甲村折向西，跨越乙线。",
        "线路穿越丙保护区。",
        "线路从基本农田南侧绕过。",
        "线路经甲村，短暂进入乙县后返回甲县。",
        "线路跨越禁止建设区。",
        "线路折向西，跨越乙线。",
        "线路经甲村。线路跨越乙线。",
        "线路经甲村。在乙村跨越丙线。",
    ],
)
def test_initial_design_style_gate(bad):
    from road_description.route_writer import check_style

    with pytest.raises(ValueError):
        check_style(bad)


def test_short_county_reentry_uses_measured_boundaries():
    f = facts()
    f["administrative_profile"] = {
        "county": dict(
            areas={"a": {"name": "甲县"}, "b": {"name": "乙区"}},
            runs=[
                dict(start_m=a, end_m=b, labels=[c])
                for a, b, c in [(0, 4000, "a"), (4000, 4300, "b"), (4300, 12000, "a")]
            ],
        )
    }
    txt = "".join(e["text"] for e in route_entries(f, {}))
    assert "两次跨越甲县与乙区的县界" in txt
    assert "返回" not in txt and "短暂" not in txt


def test_across_two_maps_the_line_does_not_arrive_in_the_same_village_twice():
    f = facts()
    f["departure_direction"] = "南"
    f["turns"] = [dict(fact_id="b", start_m=6500, direction="西", objects=[])]
    f["administrative_profile"] = {
        "village": dict(
            areas={"a": {"name": "初村"}, "b": {"name": "乙村"}},
            runs=[
                dict(start_m=0, end_m=5000, labels=["a"]),
                dict(start_m=5000, end_m=12000, labels=["b"]),
            ],
        )
    }
    f["events"] = [
        dict(
            fact_id="a",
            label="甲高速",
            name="甲高速",
            category="高速公路",
            relation="cross",
            start_m=6000,
        )
    ]
    first, second = route_entries(f, {})
    assert "行至乙村" in first["text"]
    assert second["text"].startswith("线路在乙村附近")
    assert "行至乙村" not in second["text"]
    assert check_prose(second, second["text"]) == second["text"]


def test_compact_farm_avoidance_still_requires_the_measured_side():
    from road_description.avoidance import published_relation

    obj = dict(
        label="基本农田",
        category="基本农田",
        basis="shortcut",
        side="北",
        incoming=dict(side="北"),
        outgoing=dict(side="北"),
        source_uid="a",
    )
    turn = dict(direction="西", fact_id="turn", objects=[obj], selected_uid="a")
    phrase = "为避让基本农田，改从其北侧向西走线"
    paragraph = dict(fact_ids=["turn"], text="线路" + phrase + "。")
    assert published_relation(turn, [paragraph]) == phrase
    paragraph["text"] = paragraph["text"].replace("北侧", "南侧")
    with pytest.raises(ValueError):
        published_relation(turn, [paragraph])


def test_farmland_does_not_collapse_different_approach_and_departure_sides():
    from road_description.avoidance import relation_forms

    obj = dict(
        label="基本农田",
        category="基本农田",
        basis="shortcut",
        side="北",
        incoming=dict(side="北", distance_m=125, station_m=100),
        outgoing=dict(side="西北", distance_m=145, station_m=235),
    )
    variants = relation_forms(obj, "转向西南")
    assert all("由其北侧转至西北侧" in s and "西南" in s for s in variants)
