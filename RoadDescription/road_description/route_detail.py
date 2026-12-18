"""Select measured features that explain a journey, independent of project and scheme names."""

from collections import defaultdict
from .administration import area_at
from .facts import tunnel_mark


def locality(facts, level, station):
    profile = (facts.get("administrative_profile") or {}).get(level)
    return area_at(profile, max(0, station)) if profile else ""


def corridor_places(facts, start, end):
    """Use a real intermediate village, never join two separated intervals."""
    first = locality(facts, "village", start)
    last = locality(facts, "village", end - 0.01)
    if not first or not last or first == last:
        return first, "", last
    villages = facts["administrative_profile"]["village"]
    choices = []
    for run in villages["runs"]:
        a, b = max(start, run["start_m"]), min(end, run["end_m"])
        if b - a < 500 or len(run["labels"]) != 1:
            continue
        name = area_at(villages, (a + b) / 2)
        if name and name not in (first, last):
            choices.append((b - a, name))
    return first, max(choices, default=(0, ""))[1], last


def eligible_runs(facts):
    return [
        r
        for r in facts.get("physical_parallel", [])
        if r.get("has_official_name")
        and r.get("fact_id")
        and r["end_m"] - r["start_m"] >= 1500
    ]


def representative_parallel(facts):
    return max(
        eligible_runs(facts), key=lambda r: r["end_m"] - r["start_m"], default=None
    )


def approach_corridor(facts, primary):
    """Select one continuous approach to a subsequent named crossing.

    When multiple lines share a corridor, only their intersection in chainage
    is described. Never turn separate visits to one line into a single run.
    """
    if not primary:
        return None
    crossings = defaultdict(list)
    for event in facts["events"]:
        if (
            event["relation"] == "cross"
            and "输电" in event["category"]
            and event.get("name")
            and tunnel_mark(event.get("tunnel")) is not True
        ):
            crossings[event["label"]].append(event)
    matches = []
    for run in eligible_runs(facts):
        if run["label"] == primary["label"]:
            continue
        a, b = run["start_m"], run["end_m"]
        if a < primary["end_m"] and b > primary["start_m"]:
            continue
        visits = crossings[run["label"]]
        if any(a <= e["start_m"] <= b for e in visits):
            continue
        if not any(0 < e["start_m"] - b <= 1000 for e in visits):
            continue
        first, _, last = corridor_places(facts, a, b)
        if first and last and first != last:
            matches.append(run)
    if not matches:
        return None
    anchor = max(matches, key=lambda r: r["end_m"] - r["start_m"])
    selected = [anchor]
    for other in matches:
        if other["label"] == anchor["label"]:
            continue
        lo = max(other["start_m"], anchor["start_m"])
        hi = min(other["end_m"], anchor["end_m"])
        if hi - lo >= 1500 and max(other["end_m"], anchor["end_m"]) - hi <= 200:
            first, _, last = corridor_places(facts, lo, hi)
            if first and last and first != last:
                selected.append(other)
                break
    return selected


def valley_landmarks(facts):
    """Choose one locally significant valley per journey segment, not a valley inventory."""
    choices = {}
    segments = facts["segments"]
    for v in facts.get("terrain", []):
        if (
            v.get("category") != "山谷"
            or v.get("relation") != "traverse"
            or not v.get("fact_id")
            or v["end_m"] - v["start_m"] < 100
        ):
            continue
        mid = (v["start_m"] + v["end_m"]) / 2
        name = locality(facts, "village", mid)
        if not name:
            continue
        # Where a river or road already locates this crossing, retain that
        # better landmark instead of inserting an extra generic feature.
        if any(
            v["start_m"] - 100 <= e["start_m"] <= v["end_m"] + 100
            and e["relation"] in ("cross", "traverse")
            and (e.get("name") or "河流" in e["category"] or "县道" in e["category"])
            for e in facts["events"]
        ):
            continue
        index = next(
            (
                i
                for i, s in enumerate(segments)
                if s["start_m"] <= mid < s.get("end_m", facts["metrics"]["length_m"])
            ),
            None,
        )
        if index is None:
            continue
        size = v["end_m"] - v["start_m"]
        if size > choices.get(index, (0,))[0]:
            choices[index] = (size, mid, name, v)
    used = set()
    for _, mid, name, v in sorted(choices.values(), key=lambda r: -r[0]):
        if name not in used:
            yield mid, name, v
            used.add(name)
        if len(used) >= 2:
            break


def county_transition(facts, before, after, at):
    """Resolve each side independently, since township and county boundaries can differ."""
    level = (facts.get("administrative_profile") or {}).get("town", {})
    if level:
        names = []
        for county, station in ((before, at - 5), (after, at + 5)):
            run = next(
                (r for r in level["runs"] if r["start_m"] <= station < r["end_m"]), None
            )
            if not run or len(run["labels"]) != 1:
                break
            town = level["areas"][run["labels"][0]]
            if not town.get("parents") or town["parents"][-1] != county:
                break
            names.append(county + town["name"])
        if len(names) == 2:
            return "由" + names[0] + "进入" + names[1]
    return "由" + before + "进入" + after


def nearby_landmarks(route, catalog, facts, radius=1000):
    """Find places along the entire route, including bends without a proven detour."""
    import math
    import re
    from shapely.ops import nearest_points
    from .avoidance import selected_object
    from .facts import compass
    from .terminology import is_control_label, internal_text

    if not math.isfinite(radius) or radius < 0:
        raise ValueError("landmark_radius_m 必须是非负有限距离")
    if not radius:
        return []

    # Use names across all fragments, including those where the route touches
    # the feature. Exclude names already used as a terminal or at a bend.
    def identity(value):
        return re.sub(r"\s+", "", value or "")

    near = catalog.nearby(route, radius)
    used = {identity(v) for v in facts.get("endpoint_sites", {}).values()}
    for turn in facts.get("turns", []):
        obj = selected_object(turn)
        if obj:
            used.update([identity(obj.get("name_key")), identity(obj["label"])])
    for feature in near:
        if feature.get("name") and route.intersects(feature["geometry"]):
            used.update([identity(feature["name"]), identity(feature["label"])])
    choices = []
    for feature in near:
        name, label = identity(feature.get("name")), identity(feature["label"])
        category = feature["category"]
        if (
            not name
            or name in used
            or label in used
            or name == category
            or is_control_label(category + label)
            or internal_text(label)
            or tunnel_mark(feature.get("tunnel")) is True
            or any(x in label for x in ("待核", "未命名", "补充，", "不详"))
        ):
            continue
        if any(
            x in category + name
            for x in (
                "保护区",
                "保护红线",
                "湿地",
                "水库",
                "公园",
                "林场",
                "矿区",
                "景区",
                "电厂",
                "变电站",
                "学校",
                "文物",
                "水源",
            )
        ):
            priority = 0
        elif any(x in name for x in ("大桥", "特大桥", "枢纽", "互通", "水坝", "港口")):
            priority = 1
        elif any(
            x in category
            for x in (
                "铁路",
                "高速",
                "河流",
                "国道",
                "省道",
                "电站",
                "厂区",
                "村庄",
                "居民点",
            )
        ):
            priority = 2
        else:
            continue
        a, b = nearest_points(route, feature["geometry"])
        distance = a.distance(b)
        if not 0.05 < distance <= radius:
            continue
        station = route.project(a)
        point, edge = list(a.coords[0]), list(b.coords[0])
        entry = dict(
            label=feature["label"],
            category=category,
            source_uid=feature["uid"],
            station_m=station,
            nearest_xy=point,
            feature_xy=edge,
            side=compass(catalog.bearing(edge, point)),
            distance_m=distance,
            place=locality(facts, "village", min(station, route.length - 0.01)),
            basis="nearby",
        )
        choices.append((priority, distance, name, entry))
    selected = []
    for _, _, name, entry in sorted(choices, key=lambda c: (c[0], c[1], c[2])):
        if name in used or identity(entry["label"]) in used:
            continue
        if any(abs(e["station_m"] - entry["station_m"]) < 600 for e in selected):
            continue
        selected.append(entry)
        used.update((name, identity(entry["label"])))
    selected.sort(key=lambda e: e["station_m"])
    for i, entry in enumerate(selected, 1):
        entry["fact_id"] = f"{facts['id']}_NEAR_{i:03d}"
    return selected


def cited_details(facts, draft):
    """Review exactly the features cited by the writer, using original GIS rows."""
    types = {
        "parallel": "physical_parallel",
        "valley": "terrain",
        "landmark": "nearby_landmarks",
    }
    indexes = {
        k: {r["fact_id"]: r for r in facts.get(k, []) if r.get("fact_id")}
        for k in types.values()
    }
    result = {k: [] for k in indexes}
    for entry in draft.get("candidates", []):
        for event in entry.get("outline", []):
            key = types.get(event["kind"])
            if not key:
                continue
            for ref in event["fact_ids"]:
                if ref not in indexes[key]:
                    raise ValueError(f"路径描述引用的地物 {ref} 在 {key} 中不存在")
                row = indexes[key][ref].copy()
                if key == "physical_parallel":
                    first, via, last = corridor_places(
                        facts, row["start_m"], row["end_m"]
                    )
                    row.update(start_place=first, via_place=via, end_place=last)
                elif key == "terrain":
                    row["place"] = locality(
                        facts, "village", (row["start_m"] + row["end_m"]) / 2
                    )
                result[key].append(row)
    return result
