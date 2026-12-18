"""Geometric evidence at bends. A detour is not proof of design intent."""

import math
import re
from collections import Counter
from shapely.geometry import Point, LineString
from shapely.ops import nearest_points, substring
from .facts import compass
from .terminology import is_control_label

TURN_DEGREES = 15
MIN_INTERIOR_M = 5
STABILITY_RATIO = 0.9
DEFAULT_RADIUS_M = 1000
LOCAL_WINDOW_M = 500
MAX_PROXIMITY_M = 500
MAX_UNNAMED_PASS_M = 350
SENSITIVE = (
    "保护",
    "生态",
    "公园",
    "湿地",
    "矿",
    "水源",
    "电站",
    "农田",
    "建筑",
    "居民",
    "禁止建设",
    "林场",
    "学校",
    "文物",
)
BASIS_PRIORITY = {"shortcut": 0, "continuation": 1, "nearby": 2}
REASONS = {
    "control": "规划管控类别不作为走向地标",
    "intersects": "实际线路进入或触及该地物",
    "same_name": "实际线路进入或触及同名地物",
    "same_category": "当地有同类地块与线路相交，不能笼统写避开",
    "unstable": "缩短分析区间后直连未穿入，绕行依据不足",
    "too_far": "实际线路与地物相距较远",
    "no_barrier": "仅有邻近关系且无专名",
    "nearby_category": "同一地段已有同类无名地物的避让描述，保留侧向经过证据",
    "duplicate": "同一地物已在证据更充分的转角描述",
    "other": "本处优先描述其他地物",
    "no_object": "附近未找到适用的敏感面域",
}


def _identity(obj):
    """References can vary by source, so compare the actual name before the label."""
    return "".join((obj.get("name") or "").split())


def _interior_m(line, geom):
    # A shared edge or a point of tangency provides no evidence of entering an area.
    if not line.length or not line.relate_pattern(geom, "1********"):
        return 0.0
    return line.intersection(geom).difference(geom.boundary).length


def _closest(leg, geom, catalog, offset):
    near, edge = nearest_points(leg, geom)
    return dict(
        distance_m=near.distance(edge),
        station_m=offset + leg.project(near),
        side=compass(catalog.bearing(edge.coords[0], near.coords[0])),
        nearest_xy=list(near.coords[0]),
        boundary_xy=list(edge.coords[0]),
    )


def _turns(route, catalog, sid, radius):
    points = list(route.coords)
    path = [p for i, p in enumerate(points) if not i or p != points[i - 1]]
    distance = 0
    for i, (a, b, c) in enumerate(zip(path, path[1:], path[2:]), 1):
        distance += math.dist(a, b)
        incoming, outgoing = catalog.bearing(a, b), catalog.bearing(b, c)
        angle = abs((outgoing - incoming + 180) % 360 - 180)
        if angle > TURN_DEGREES + 1e-8:
            yield dict(
                fact_id=f"{sid}_TURN_{i}",
                xy=list(b),
                start_m=distance,
                angle_deg=angle,
                incoming_deg=incoming,
                outgoing_deg=outgoing,
                direction=compass(outgoing),
                radius_m=radius,
                approach_xy=list(a),
            )


def _evaluate(turn, route, window, catalog, entered, local_hits):
    at = turn["start_m"]
    start, stop = max(0, at - window), min(route.length, at + window)
    before, after = substring(route, start, at), substring(route, at, stop)
    local = substring(route, start, stop)
    a, b = turn["approach_xy"], turn["xy"]
    chord = LineString([before.coords[0], after.coords[-1]])
    # Recheck with a slightly shorter baseline so a corner clip at the
    # arbitrarily chosen window edge cannot decide a detour on its own.
    short = LineString(
        [
            route.interpolate(at - window * STABILITY_RATIO),
            route.interpolate(at + window * STABILITY_RATIO),
        ]
    )
    ray = LineString(
        [b, tuple(y + (y - x) * window / math.dist(a, b) for x, y in zip(a, b))]
    )
    turn.update(
        window_m=window,
        window_start_m=start,
        window_end_m=stop,
        chord_xy=list(chord.coords),
        short_chord_xy=list(short.coords),
        continuation_xy=list(ray.coords),
        selected_uid=None,
        objects=[],
        excluded=[],
    )
    for obj in catalog.nearby(Point(b), turn["radius_m"]):
        geom = obj["geometry"]
        if "Polygon" not in geom.geom_type or not any(
            k in obj["category"] for k in SENSITIVE
        ):
            continue
        name = _identity(obj)

        def exclude(reason, **details):
            turn["excluded"].append(
                dict(
                    source_uid=obj["uid"], label=obj["label"], reason=reason, **details
                )
            )

        if route.intersects(geom):
            exclude("intersects")
            continue
        if any(
            is_control_label(obj.get(k) or "") for k in ("category", "label", "name")
        ):
            exclude("control")
            continue
        if name and name in entered:
            exclude("same_name")
            continue
        if not name and obj["category"] in local_hits:
            exclude("same_category")
            continue
        incoming = _closest(before, geom, catalog, start)
        outgoing = _closest(after, geom, catalog, at)
        closest = min(incoming, outgoing, key=lambda v: v["distance_m"])
        if closest["distance_m"] > MAX_PROXIMITY_M:
            exclude("too_far")
            continue
        direct = _interior_m(chord, geom)
        straight = _interior_m(ray, geom)
        short_direct = _interior_m(short, geom)
        if min(direct, short_direct) > MIN_INTERIOR_M:
            basis = "shortcut"
        elif straight > MIN_INTERIOR_M and (
            name or closest["distance_m"] <= MAX_UNNAMED_PASS_M
        ):
            basis = "continuation"
        elif name:
            basis = "nearby"
        elif direct > MIN_INTERIOR_M:
            exclude(
                "unstable", chord_inside_m=direct, short_chord_inside_m=short_direct
            )
            continue
        else:
            exclude("no_barrier")
            continue
        turn["objects"].append(
            dict(
                label=obj["label"],
                category=obj["category"],
                source_uid=obj["uid"],
                named=bool(name),
                name_key=name,
                basis=basis,
                chord_inside_m=direct,
                short_chord_inside_m=short_direct,
                continuation_inside_m=straight,
                incoming=incoming,
                outgoing=outgoing,
                **closest,
            )
        )


def _priority(obj):
    return (
        BASIS_PRIORITY[obj["basis"]],
        not obj["named"],
        "农田" in obj["category"],
        -obj["chord_inside_m"],
        obj["distance_m"],
        str(obj["source_uid"]),
    )


def selected_object(turn):
    return next(
        (o for o in turn["objects"] if o["source_uid"] == turn.get("selected_uid")),
        None,
    )


def turn_evidence(route, catalog, sid, radius=DEFAULT_RADIUS_M):
    """Keep all bends. Only an obstructed local shortcut supports 绕行."""
    if not 0 < radius <= 5000:
        raise ValueError("转角分析半径须在0至5000米之间")
    turns = list(_turns(route, catalog, sid, radius))
    stations = [0] + [t["start_m"] for t in turns] + [route.length]
    entered = {_identity(o) for o in catalog.nearby(route) if o.get("name")}
    for i, turn in enumerate(turns, 1):
        # The comparison must isolate this bend, never cut across the next bend.
        window = min(
            radius, stations[i] - stations[i - 1], stations[i + 1] - stations[i]
        )
        # Keep the exclusion area fixed even when a shorter chord is tried.
        at = turn["start_m"]
        local = substring(route, max(0, at - window), min(route.length, at + window))
        local_hits = {
            obj["category"]
            for obj in catalog.nearby(local)
            if "Polygon" in obj["geometry"].geom_type
        }
        _evaluate(turn, route, window, catalog, entered, local_hits)
        turn["tested_windows_m"] = [window]
        if window > LOCAL_WINDOW_M and not any(
            o["basis"] == "shortcut" for o in turn["objects"]
        ):
            # A long chord can miss a small parcel on the inside of the bend.
            short_turn = turn.copy()
            _evaluate(short_turn, route, LOCAL_WINDOW_M, catalog, entered, local_hits)
            turn["tested_windows_m"].append(LOCAL_WINDOW_M)
            if any(o["basis"] == "shortcut" for o in short_turn["objects"]):
                turn.update(short_turn)

        turn["objects"].sort(key=_priority)

    # Resolve competing candidates across the route before writing in chainage order.
    claimed = set()
    detours = {}
    for turn, obj in sorted(
        ((t, o) for t in turns for o in t["objects"]),
        key=lambda pair: _priority(pair[1]),
    ):
        identity = (
            ("name", obj["name_key"]) if obj["named"] else ("uid", obj["source_uid"])
        )
        # Two different unnamed polygons may share a category label. Never
        # conflate IDs or side measurements. Retain the weaker one in the audit.
        if (
            not obj["named"]
            and obj["basis"] != "shortcut"
            and any(
                abs(at - obj["station_m"]) <= LOCAL_WINDOW_M
                for at in detours.get(obj["label"], ())
            )
        ):
            obj["omitted"] = "nearby_category"
        elif identity in claimed:
            obj["omitted"] = "duplicate"
        elif turn["selected_uid"] is not None:
            obj["omitted"] = "other"
        else:
            turn["selected_uid"] = obj["source_uid"]
            claimed.add(identity)
            if not obj["named"] and obj["basis"] == "shortcut":
                detours.setdefault(obj["label"], []).append(obj["station_m"])
    return turns


def relation_phrase(obj):
    """Use both measured sides only when the route actually moves between them."""
    name = obj["label"]
    if obj["basis"] != "shortcut":
        return "从" + name + obj["side"] + "侧经过"
    before, after = obj["incoming"], obj["outgoing"]
    if (
        before["side"] != after["side"]
        and max(before["distance_m"], after["distance_m"]) <= MAX_PROXIMITY_M
        and before["station_m"] + 1 < after["station_m"]
    ):
        return f"为避让{name}，由其{before['side']}侧转至{after['side']}侧"
    return f"为避让{name}，从其{obj['side']}侧通过"


def relation_forms(obj, movement=""):
    """Keep the turn, purpose and side together for both writing and audit."""
    base = relation_phrase(obj)
    side, label = obj["side"], obj["label"]
    if obj["basis"] != "shortcut":
        return [
            base,
            f"经{label}{side}侧",
            f"由{label}{side}侧经过",
        ]
    purpose, path = base.split("，", 1)
    if not movement:
        return [base, "为了" + base[1:]]
    forms = [
        f"{purpose}，{movement}，{path}",
        f"为了避让{label}，{movement}，{path}",
    ]
    direction = re.fullmatch(r"改向([东西南北])行进|转向([东西南北]{2})", movement)
    if direction:
        heading = direction.group(1) or direction.group(2)
        if path.startswith("从其"):
            forms.insert(0, f"为避让{label}，改从其{side}侧向{heading}走线")
        else:
            forms.insert(0, f"为避让{label}，{path}，继续向{heading}行进")
            forms.append(f"为了避让{label}，{path}，向{heading}走线")
    return forms


def turn_movements(direction):
    return [
        f"转向{direction}" if len(direction) > 1 else f"改向{direction}行进",
        f"折向{direction}继续行进",
        f"改向{direction}走线",
        f"向{direction}转折",
        f"转向{direction}行进",
        f"折向{direction}继续走线",
        f"转向{direction}继续走线",
    ]


def published_relation(turn, paragraphs):
    obj = selected_object(turn)
    if not obj:
        return ""
    for paragraph in paragraphs:
        if turn["fact_id"] not in paragraph["fact_ids"]:
            continue
        text = "".join(paragraph["text"].split())
        forms = relation_forms(obj)
        if obj["basis"] == "shortcut":
            for move in [
                *turn_movements(turn["direction"]),
                "继续向" + turn["direction"] + "行进",
            ]:
                forms.extend(relation_forms(obj, move))
        else:
            forms.extend(
                [
                    "在" + obj["label"] + obj["side"] + "侧",
                    "地处" + obj["label"] + obj["side"] + "侧",
                ]
            )
        for form in forms:
            if "".join(form.split()) in text:
                return form
    raise ValueError(f"{turn['fact_id']} 的转角地物证据与正文不一致")


def write_turn_audit(out, facts, narratives):
    """Internal evidence table, deliberately outside the client report."""
    import csv
    from .route_story import place

    with (out / "转角与绕行依据.csv").open(
        "w", encoding="utf-8-sig", newline=""
    ) as stream:
        writer = csv.writer(stream)
        writer.writerow(
            [
                "方案",
                "转角ID",
                "里程m",
                "转角地点",
                "角度°",
                "转后走向",
                "单侧分析长度m",
                "正文关系",
                "地物",
                "地物ID",
                "直连进入m",
                "缩短10%直连进入m",
                "延长进入m",
                "实际最近距离m",
                "转前方位",
                "转后方位",
                "采用文字",
                "未采用原因",
                "尝试的单侧长度m",
            ]
        )
        for f in facts["schemes"]:
            counts = Counter()
            for t in f["turns"]:
                obj = selected_object(t)
                reason = Counter(e["reason"] for e in t["excluded"])
                reason.update(o["omitted"] for o in t["objects"] if "omitted" in o)
                if not obj and not reason:
                    reason.update(["no_object"])
                mode = (
                    "绕行"
                    if obj and obj["basis"] == "shortcut"
                    else "侧向经过" if obj else "未写地物"
                )
                counts[mode] += 1
                phrase = published_relation(t, narratives[f["id"]]["paragraphs"])
                writer.writerow(
                    [
                        f["name"],
                        t["fact_id"],
                        round(t["start_m"], 1),
                        place(f, t["start_m"]),
                        round(t["angle_deg"], 2),
                        t["direction"],
                        round(t["window_m"], 1),
                        mode,
                        *(
                            [
                                obj["label"],
                                obj["source_uid"],
                                round(obj["chord_inside_m"], 2),
                                round(obj["short_chord_inside_m"], 2),
                                round(obj["continuation_inside_m"], 2),
                                round(obj["distance_m"], 2),
                                obj["incoming"]["side"],
                                obj["outgoing"]["side"],
                            ]
                            if obj
                            else [""] * 8
                        ),
                        phrase,
                        "；".join(
                            f"{REASONS[k]} × {n}" for k, n in sorted(reason.items())
                        ),
                        " / ".join(
                            f"{w:.1f}"
                            for w in t.get("tested_windows_m", [t["window_m"]])
                        ),
                    ]
                )
            print(
                f"[转角分析] {f['name']} 大于15°共{len(f['turns'])}处，绕行{counts['绕行']}处，侧向经过{counts['侧向经过']}处",
                flush=True,
            )
