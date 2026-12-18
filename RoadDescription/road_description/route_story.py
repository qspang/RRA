"""Turn-by-turn evidence and preliminary design prose, ordered by route chainage."""

import re
from collections import defaultdict
from .avoidance import (
    selected_object,
    relation_forms,
    turn_movements,
    turn_evidence as turn_evidence,
)
from .administration import area_at
from .route_detail import (
    approach_corridor,
    corridor_places,
    county_transition,
    representative_parallel as representative_parallel,
    valley_landmarks,
)
from .facts import compass, tunnel_mark
from .presentation import major_event
from .terminology import crossing_feature, is_control_label


def place(f, station, levels=("village", "town", "county")):
    profile = f.get("administrative_profile") or {}
    for level in levels:
        if profile.get(level):
            name = area_at(profile[level], max(0, station))
            if name:
                return name
    return ""


def endpoint(f, config, end=False):
    key = "end" if end else "start"
    station = max(0, f["metrics"]["length_m"] - 0.01) if end else 0
    location = "".join(
        dict.fromkeys(
            place(f, station, (level,)) for level in ("county", "town", "village")
        )
    )
    terminal = f.get("design_profile", {}).get(key + "_terminal", {})
    name = (
        terminal["text"]
        if terminal.get("status") == "confirmed_input"
        else config.get(key + "_name") or ""
    ).strip()
    if name in ("起点", "终点", "线路起点", "线路终点", "路径起点", "路径终点", ""):
        name = f.get("endpoint_sites", {}).get(key, "")
    if location and name and location not in name and not location.endswith(name):
        return location + "的" + name
    return name or location or ("线路终点" if end else "线路起点")


def engineering_name(label):
    label = re.sub(r"(\d+kV)\s+", r"\1", label)
    return re.sub(r"（([GSXY]\d+(?:/[GSXY]\d+)*)）", r"\1", label)


def _join_names(names):
    return names[0] if len(names) == 1 else "、".join(names[:-1]) + "和" + names[-1]


def route_sentences(outline):
    """Join events into journeys, not isolated captions. This draft also works offline."""
    sentences, sentence = [], ""
    previous = ""
    for item in outline:
        kind = item["kind"]
        words = [t[0] for t in item["terms"]]
        if kind == "turn" and len(words) > 1:
            anchor = words[0] if words[0].endswith("附近") else words[0] + "附近"
            phrase = anchor + "，" + words[1]
        elif (
            kind in ("cross", "area", "repeat", "landmark", "valley") and len(words) > 1
        ):
            phrase = words[0] + "，" + words[1]
        else:
            phrase = "".join(words)
        separate = kind in ("parallel", "end_side") or previous == "parallel"
        # Break on a new leg of travel, never between a turn and its crossings.
        restart = len(sentence) >= 50 and (
            kind in ("town", "via", "border")
            or (kind == "turn" and len(words) > 1)
            or (kind in ("cross", "area") and len(words) > 1 and len(sentence) > 90)
        )
        if sentence and (separate or restart or len(sentence) + len(phrase) > 150):
            sentences.append(sentence)
            sentence = ""
        if not sentence:
            if kind not in ("move", "end_side", "parallel"):
                lead = "线路"
                if sentences:
                    lead = "此后，线路" if len(sentences) == 1 else "线路继续前行，"
                    if phrase.startswith("为避让") and item.get("place"):
                        lead = "线路"
                    if phrase.startswith("行至"):
                        if len(sentences) == 1 and "继续前行至" not in sentences[-1]:
                            phrase = "继续前行至" + phrase[2:]
                            lead = "线路"
                        else:
                            lead = "此后，线路" if len(sentences) == 1 else "随后，线路"
                phrase = lead + phrase
        elif (
            kind == "landmark"
            and len(words) == 1
            and previous in ("cross", "repeat", "move")
        ):
            phrase = "随后" + phrase
        elif kind == "turn" and not phrase.startswith(("随即", "为", "继续")):
            if previous == "turn":
                phrase = ("再" if not phrase.startswith("改向") else "随后") + phrase
            elif len(words) == 1:
                phrase = "然后" + phrase
        elif kind in ("cross", "area", "repeat") and previous in (
            "cross",
            "repeat",
            "area",
        ):
            if phrase.startswith("行至"):
                phrase = (
                    "继续前行至" if "继续前行至" not in sentence else "经"
                ) + phrase[2:]
                if "先后跨越" in sentence and "，先后跨越" in phrase:
                    phrase = phrase.replace("，先后跨越", "，跨越", 1)
            else:
                phrase = "继而" + phrase
        elif kind in ("town", "via") and previous in ("cross", "repeat", "area"):
            phrase = "途" + phrase
        sentence += ("，" if sentence else "") + phrase
        previous = kind
    if sentence:
        sentences.append(sentence)
    return sentences


def route_entries(f, config):
    """Build an ordered evidence outline and an independently usable offline draft."""
    length = f["metrics"]["length_m"]
    items = []

    def add(station, kind, value, *refs):
        items.append((station, kind, value, refs))

    turns = f.get("turns", [])
    start = endpoint(f, config)
    heading = f.get("departure_direction") or (
        compass(turns[0]["incoming_deg"]) if turns else f["segments"][0]["direction"]
    )
    from .chapter_template import wording

    add(
        0,
        "move",
        wording()["departure"].format(scheme=f["name"], start=start, direction=heading),
    )
    last_turn = 0
    turn_objects = {}
    end_neighbor = None
    for turn in turns:
        at = turn["start_m"]
        village = place(f, at)
        obj = selected_object(turn)
        if obj:
            turn_objects[turn["fact_id"]] = obj
        if obj and obj["basis"] != "shortcut":
            station = min(length - 0.01, obj["station_m"])
            near_place = place(f, station)
            qualifier = (
                "在" + near_place + "附近"
                if near_place and near_place != village and length - station > 100
                else ""
            )
            if abs(obj["station_m"] - length) < 0.05 and not end_neighbor:
                end_neighbor = turn["fact_id"]
            else:
                add(station, "passing", qualifier, turn["fact_id"])
            obj = None
        direction = turn["direction"]
        if not obj and ((last_turn and at - last_turn < 300) or direction == heading):
            continue
        move = (
            "折向" + direction
            if direction != heading
            else "继续向" + direction + "行进"
        )
        if at < 150 and village == place(f, 0):
            move = "随即" + move
        add(at, "turn", move, turn["fact_id"])
        last_turn, heading = at, direction
    parallel = representative_parallel(f)
    for runs in ([parallel] if parallel else None, approach_corridor(f, parallel)):
        if not runs:
            continue
        a = max(r["start_m"] for r in runs)
        b = min(r["end_m"] for r in runs)
        first, middle, last = corridor_places(f, a, b)
        line = _join_names([engineering_name(r["label"]) for r in runs])
        if first and last and first != last:
            scope = f"从{first}" + ("经" + middle if middle else "") + f"至{last}一带"
        elif first and first == last:
            scope = f"在{first}附近"
        else:
            scope = "在这一段"
        heading = runs[0].get("direction") if len(runs) == 1 else None
        onward = "，总体向" + heading + "行进" if heading else ""
        add(
            b - 0.01,
            "parallel",
            scope + "，线路与" + line + "大致平行" + onward,
            *(r["fact_id"] for r in runs),
        )
    for obj in f.get("nearby_landmarks", []):
        at = min(length - 0.01, obj["station_m"])
        label = engineering_name(obj["label"])
        add(at, "landmark", "从" + label + obj["side"] + "侧经过", obj["fact_id"])
    for at, village, valley in valley_landmarks(f):
        add(at, "valley", "跨越山谷", valley["fact_id"])
    profile = f.get("administrative_profile") or {}
    counties = profile.get("county", {})
    runs = counties.get("runs", [])
    for index, (before, after) in enumerate(zip(runs, runs[1:])):
        if (
            index
            and before["end_m"] - before["start_m"] < 500
            and runs[index - 1]["labels"] == after["labels"]
        ):
            continue
        if len(before["labels"]) != 1 or len(after["labels"]) != 1:
            continue
        old, new = [counties["areas"][r["labels"][0]]["name"] for r in (before, after)]
        if old == new:
            continue
        at = after["start_m"]
        village = place(f, at, ("village",))
        if (
            index + 2 < len(runs)
            and after["end_m"] - at < 500
            and runs[index + 2]["labels"] == before["labels"]
        ):
            add(
                at,
                "border",
                ("在" + village + "附近" if village else "")
                + "两次跨越"
                + old
                + "与"
                + new
                + "的县界",
            )
            continue
        add(
            at,
            "border",
            ("在" + village + "附近" if village else "")
            + county_transition(f, old, new, at),
        )
    # Town names anchor long straight stretches without listing every village.
    for run in profile.get("town", {}).get("runs", [])[1:]:
        at = run["start_m"]
        if run["end_m"] - at < 1500 or any(abs(x[0] - at) < 600 for x in items):
            continue
        town = place(f, at, ("town",))
        if town:
            add(at, "town", "经" + town + place(f, at, ("village",)))
    named = {
        e["category"]
        for e in f["events"]
        if e.get("name") and tunnel_mark(e.get("tunnel")) is not True
    }
    visited = {}
    for e in sorted(f["events"], key=lambda e: e["start_m"]):
        if (
            e["relation"] not in ("cross", "traverse")
            or tunnel_mark(e.get("tunnel")) is True
        ):
            continue
        if not major_event(e) and not e.get("rule", {}).get("cross_forbidden"):
            continue
        # Planning-control categories are not geographic landmarks. Keep
        # their intersections in the source, constraints and audit exports.
        if any(
            is_control_label(e.get(field) or "")
            for field in ("category", "label", "name")
        ):
            continue
        label = engineering_name(e["label"])
        linear = crossing_feature(e["category"])
        if (
            linear
            and not e.get("name")
            and (e["category"] in named or "输电" in e["category"])
        ):
            continue
        if not linear and e["relation"] != "traverse":
            continue
        at = e["start_m"]
        # A named road may change its route number along the way. Anonymous
        # rivers and unnumbered roads cannot establish a second visit by name.
        key = (e["category"], e.get("name") or label)
        previous = visited.get(key)
        named_object = bool(e.get("name") or re.search(r"[GSXY]\d+", label))
        if previous is not None:
            if not linear or at - previous < (1500 if named_object else 600):
                continue
        visited[key] = at
        kind = "repeat" if previous is not None and named_object else "cross"
        add(at, kind if linear else "area", label, e["fact_id"])
    end = endpoint(f, config, True)
    end_named = (
        f.get("endpoint_sites", {}).get("end")
        or f.get("design_profile", {}).get("end_terminal")
        or config.get("end_name") not in (None, "", "终点", "线路终点", "路径终点")
    )
    if end_neighbor and not end_named:
        add(length, "end_side", "终点位于" + end, end_neighbor)
    else:
        if end_neighbor:
            add(max(0, length - 0.01), "passing", "", end_neighbor)
        add(length, "end", wording()["arrival"].format(end=end))
    # One village can orient the reader in a long stretch without a major event.
    ordered = sorted(items, key=lambda v: v[0])
    villages = profile.get("village", {}).get("runs", [])
    for left, right in zip(ordered, ordered[1:]):
        lo, hi = left[0], right[0]
        if hi - lo < 2500 or right[1] in ("town", "parallel"):
            continue
        options = []
        for r in villages:
            a, b = max(lo, r["start_m"]), min(hi, r["end_m"])
            if b - a < 600 or len(r["labels"]) != 1:
                continue
            mid = (a + b) / 2
            village = place(f, mid, ("village",))
            if village and village not in (place(f, lo), place(f, hi - 0.01)):
                options.append((b - a, mid, village))
        if options:
            _, at, village = max(options)
            add(at, "via", "经" + village)
    items.sort(key=lambda v: v[0])
    # Build geographic paragraphs, keeping consecutive crossings in travel order.
    groups = [[]]
    span = max(5500, length / 5)
    for item in items:
        at, kind, value, refs = item
        group = groups[-1]
        if group and kind == "via" and group[-1][1] == "town":
            group[-1][2][0] += "、" + value[1:]
            group[-1][4][0] = place(f, at)
            continue
        if (
            group
            and kind in ("turn", "border", "town")
            and at - group[0][0] >= span
            and length - at > 1800
            and len(groups) < 6
        ):
            groups.append([])
            group = groups[-1]
        if (
            kind in ("cross", "area")
            and group
            and group[-1][1] in ("area", "cross")
            and at - group[-1][0] < 1700
            and place(f, at) == place(f, group[-1][0])
        ):
            if kind == "cross":
                group[-1][1] = "cross"
            group[-1][2].append(value)
            group[-1][3].extend(refs)
            group[-1][4].append(place(f, at))
        else:
            group.append([at, kind, [value], list(refs), [place(f, at)]])
    result = []
    for i, group in enumerate(groups):
        refs, outline = [], []
        previous_place = ""
        for at, kind, values, sources, locations in group:
            refs.extend(sources)
            value, village = values[0], locations[0]
            terms = []
            obj = None
            if len(set(locations)) > 1:
                terms.append(["在" + "、".join(dict.fromkeys(locations)) + "一带"])
            elif (
                kind in ("turn", "area", "cross", "repeat", "landmark", "valley")
                and village
                and village != previous_place
            ):
                terms.append(
                    [
                        "行至" + village,
                        "前行至" + village,
                        "行进至" + village,
                        "行经" + village,
                        "行进至" + village + "附近",
                        "经" + village,
                        "在" + village + "附近",
                        "至" + village,
                        "在" + village,
                    ]
                )
                if not outline and i and village == groups[i - 1][-1][4][-1]:
                    # At a map break the line is already in this village.
                    # Resume at the bend instead of narrating its arrival twice.
                    terms[0] = ["在" + village + "附近", "在" + village]
            if kind in ("area", "cross", "repeat"):
                verb = {
                    "area": "先后跨越" if len(values) > 1 else "跨越",
                    "repeat": "再次跨越",
                    "cross": "先后跨越" if len(values) > 1 else "跨越",
                }[kind]
                names = "、".join(values)
                variants = [verb + _join_names(values), verb + names]
                if len(values) > 1 and kind in ("cross", "area"):
                    variants += ["跨越" + _join_names(values), "跨越" + names]
                if any("、" in name for name in values):
                    variants = [verb + names]
                    if verb == "先后跨越":
                        variants.append("跨越" + names)
                terms.append(variants)
            elif kind == "turn":
                direction = value.removeprefix("随即").removeprefix("折向")
                moves = (
                    [value] if value.startswith("继续") else turn_movements(direction)
                )
                obj = turn_objects.get(sources[0])
                if len(moves) > 1 and not obj:
                    # Pair successive headings with a leg of travel, not a list of angles.
                    previous = outline[-1]["kind"] if outline else None
                    preferred = (
                        3
                        if not previous or previous == "move"
                        else (
                            2
                            if previous == "turn"
                            else 1 if previous in ("cross", "repeat", "area") else 0
                        )
                    )
                    moves.insert(0, moves.pop(preferred))
                if value.startswith("随即"):
                    moves = ["随即" + m for m in moves]
                if obj and obj["basis"] == "shortcut":
                    moves = [m.removeprefix("随即") for m in moves]
                    terms.append(
                        [form for m in moves for form in relation_forms(obj, m)]
                    )
                else:
                    terms.append(moves)
            elif kind == "landmark":
                terms.append([value, "由" + value[1:]])
            elif kind == "passing":
                terms.append(
                    [
                        value + phrase
                        for phrase in relation_forms(turn_objects[sources[0]])
                    ]
                )
            elif kind == "move":
                terms.append(
                    [value, value.replace("从" + start + "起", "自" + start + "起")]
                )
            elif kind in ("town", "via"):
                terms.append(
                    [
                        value,
                        "经由" + value[1:],
                        "行至" + value[1:],
                        "经" + value[1:] + "一带",
                    ]
                )
            elif (
                kind == "border"
                and village
                and village == previous_place
                and value.startswith("在" + village + "附近由")
            ):
                terms.append([value[len("在" + village + "附近") :]])
            elif kind == "parallel":
                terms.append([value])
            elif kind == "end_side":
                neighbor = turn_objects[sources[0]]
                side = neighbor["label"] + neighbor["side"] + "侧"
                terms.append([value + "，地处" + side, value + "，在" + side])
            elif kind == "end":
                terms.append(
                    [value, "终点位于" + endpoint(f, config, True)]
                    if not end_named
                    else [value]
                )
            else:
                terms.append([value])
            terms = [list(dict.fromkeys(t)) for t in terms]
            outline.append(
                dict(
                    kind=kind,
                    station_m=at,
                    place=village,
                    terms=terms,
                    fact_ids=sources,
                )
            )
            previous_place = village
        sentences = route_sentences(outline)
        stop = groups[i + 1][0][0] if i + 1 < len(groups) else length + 0.01
        refs.extend(
            s["fact_id"] for s in f["segments"] if group[0][0] <= s["start_m"] < stop
        )
        key = f"{f['id']}_LEG_{i + 1}"
        result.append(
            dict(
                id=key,
                start_m=group[0][0],
                end_m=min(stop, length),
                group="route",
                outline=outline,
                style="continuous_route",
                text="。".join(sentences) + "。",
                fact_ids=[key, *dict.fromkeys(refs)],
            )
        )
    return result


def summary_entry(f):
    m = f["metrics"]
    data = f.get("design_profile", {})
    heights = data.get("elevation", {})
    text = f"{f['name']}路径长{m['length_m'] / 1000:.1f}km"
    if heights.get("min_m") is not None and heights.get("max_m") is not None:
        text += f"，沿线海拔{heights['min_m']:.0f}～{heights['max_m']:.0f}m"
    text += f"，起终点直线距离{m['straight_distance_m'] / 1000:.1f}km，曲折系数{m['tortuosity']:.3f}。"
    if (
        heights.get("highest_place")
        and heights.get("max_m", 0) - heights.get("min_m", 0) >= 100
    ):
        lows = list(
            dict.fromkeys(s["place"] for s in heights.get("lowest_samples", []))
        )
        if 0 < len(lows) <= 2 and all(lows) and heights["highest_place"] not in lows:
            text += f"沿线地势最低处位于{_join_names(lows)}一带，最高处位于{heights['highest_place']}附近。"
        else:
            text += f"线路在{heights['highest_place']}附近达到最高海拔。"

    def confirmed(key):
        item = data.get(key, {})
        return (
            item.get("text", "").strip().rstrip("。")
            if item.get("status") == "confirmed_input"
            else ""
        )

    if confirmed("pollution"):
        text += confirmed("pollution") + "。"
    weather = data.get("weather_zones", {})
    zones = []
    for field, title, unit in [
        ("wind_ms", "风速", "m/s"),
        ("ice_mm", "覆冰厚度", "mm"),
    ]:
        values = sorted(
            {r[field] for r in weather.get("records", []) if r.get(field) is not None}
        )
        if values:
            zones.append(title + "为" + "、".join(f"{v:g}{unit}" for v in values))
    if zones:
        scope = (
            "沿线"
            if weather.get("status") == "measured"
            and all(
                r.get(k) is not None
                for r in weather["records"]
                for k in ("wind_ms", "ice_mm")
            )
            else "有风冰资料的区段"
        )
        title = confirmed("weather_reference")
        if title:
            text += "根据《" + title.strip("《》") + "》，"
        elif weather.get("layers") == ["五十年一遇风区与五十年一遇冰区"]:
            text += "按五十年一遇风区、冰区分布，"
        local = weather.get("by_county", [])
        if scope == "沿线" and 1 < len(local) <= 6:
            parts = []
            for key, title, unit in [
                ("wind_ms", "风速", "m/s"),
                ("ice_mm", "覆冰厚度", "mm"),
            ]:
                groups = defaultdict(list)
                for row in local:
                    groups[row[key]].append(row["county"])
                if len(groups) == 1:
                    parts.append("全线" + title + f"为{next(iter(groups)):g}{unit}")
                else:
                    parts.extend(
                        _join_names(names) + "境内" + title + f"为{value:g}{unit}"
                        for value, names in groups.items()
                    )
            text += "，".join(parts) + "。"
        else:
            text += scope + "，".join(zones) + "。"
    terrain = data.get("terrain", {})
    if terrain.get("complete") and terrain.get("totals"):
        ordered = sorted(terrain["totals"], key=lambda r: -r["length_m"])
        text += "沿线地形以" + ordered[0]["class"] + "为主"
        if len(ordered) > 1:
            text += "，部分区段为" + _join_names([row["class"] for row in ordered[1:]])
        text += "。"
    if confirmed("vegetation"):
        text += confirmed("vegetation") + "。"
    level = (f.get("administrative_profile") or {}).get("county", {})
    cities = defaultdict(list)
    for run in level.get("runs", []):
        if len(run["labels"]) != 1:
            continue
        area = level["areas"][run["labels"][0]]
        cities[(area.get("parents") or [""])[-1]].append(area["name"])
    if cities:
        text += "线路途经" + "和".join(
            city + "、".join(dict.fromkeys(names)) for city, names in cities.items()
        )
        if level.get("complete") and all(cities):
            text += f"，共{len(cities)}个地级市、{sum(len(set(names)) for names in cities.values())}个县级行政区"
        text += "。"
        counties = f.get("counties", [])
        if (
            level.get("complete")
            and f.get("admin_complete")
            and 1 < len(counties) <= 5
            and all(c.get("length_m", 0) >= 10 for c in counties)
            and abs(sum(c["length_m"] for c in counties) - m["length_m"]) < 1
            and len(set(c["name"] for c in counties)) == len(counties)
        ):
            text += (
                "其中，"
                + "，".join(
                    c["name"] + f"境内{c['length_m']/1000:.2f}km" for c in counties
                )
                + "。"
            )
    key = f["id"] + "_M"
    return dict(id=key, text=text, group="summary", fact_ids=[key])
