"""Recheck archived turn evidence against the GIS sources and draw diagnostic maps."""

import argparse
import math
from pathlib import Path
import sys
import textwrap

import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.font_manager import fontManager
from shapely.geometry import Point, LineString, box
from shapely.ops import substring

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from report_agents.common.context import load_context
from road_description.avoidance import (
    selected_object,
    published_relation,
    MIN_INTERIOR_M,
)
from road_description.route_story import place
from road_description.io import read_json


def check_geometry(turn, route, geom, obj):
    """Measure again from the archived vertices, independent of candidate ranking."""
    local = substring(route, turn["window_start_m"], turn["window_end_m"])
    if not route.disjoint(geom) or abs(local.distance(geom) - obj["distance_m"]) > 0.01:
        raise ValueError(f"{turn['fact_id']} 线路与地物实际关系不符")
    for coords, measure in [
        ("chord_xy", "chord_inside_m"),
        ("short_chord_xy", "short_chord_inside_m"),
    ]:
        line = LineString(turn[coords])
        if any(local.distance(Point(p)) > 0.01 for p in line.coords):
            raise ValueError(f"{turn['fact_id']} 对照线端点不在线路上")
        length = line.intersection(geom).difference(geom.boundary).length
        if abs(length - obj[measure]) > 0.01 or (
            obj["basis"] == "shortcut" and length <= MIN_INTERIOR_M
        ):
            raise ValueError(f"{turn['fact_id']} 对照线与地物的关系不符")
    return local


def draw(pdf, f, t, obj, local, geom, n):
    bypass = obj["basis"] == "shortcut"
    fig = plt.figure(figsize=(11.7, 7.5), facecolor="white")
    ink = "#153153"
    color = "#006c5b" if bypass else "#6556a0"

    def txt(x, y, s, size=11, c=ink, **kw):
        fig.text(x, y, s, fontsize=size, color=c, va="top", **kw)

    txt(0.055, 0.95, "输电线路  /  转角判读", 12, color)
    txt(0.95, 0.95, f"{f['name']}    ·    {n:02d}", 12, ha="right")
    name = place(f, t["start_m"]) or "线路转角"
    txt(0.055, 0.894, f"{name}附近   |   {obj['label'][:30]}", 19)
    ax = fig.add_axes([0.05, 0.17, 0.555, 0.635])
    ax.set_aspect("equal")
    ax.set_facecolor("#f2f6f9")
    x0, y0, x1, y1 = local.bounds
    px, py = obj["boundary_xy"]
    x0, y0, x1, y1 = min(x0, px), min(y0, py), max(x1, px), max(y1, py)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    w = max(x1 - x0, (y1 - y0) * 1.36, 1) * 1.35
    h = w / 1.36
    bounds = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
    cut = geom.intersection(box(*bounds))
    gpd.GeoSeries([cut]).plot(
        ax=ax, facecolor="#b3e1c8", edgecolor="#218467", linewidth=1.3
    )
    for k, ls, c in [("chord_xy", "--", "#c26117"), ("short_chord_xy", ":", "#7359a6")]:
        ax.plot(*LineString(t[k]).xy, ls, color=c, linewidth=2.2)
    ax.plot(*local.xy, color="white", linewidth=5)
    ax.plot(*local.xy, color=ink, linewidth=2.8)
    for fraction in [0.18, 0.78]:
        a, b = [
            local.interpolate(fr, normalized=True).coords[0]
            for fr in (fraction - 0.025, fraction + 0.025)
        ]
        ax.annotate(
            "",
            b,
            a,
            arrowprops=dict(arrowstyle="-|>", color=ink, mutation_scale=19, lw=2),
        )
    ax.scatter(*t["xy"], s=72, color="#ce472e", edgecolor="white", zorder=8)
    ax.annotate(
        "转角",
        t["xy"],
        xytext=(9, 8),
        textcoords="offset points",
        color=ink,
        fontsize=10,
        bbox=dict(fc="white", ec="none", alpha=0.92),
    )
    ax.set(
        xlim=bounds[::2], ylim=bounds[1::2], xticks=[], yticks=[], xlabel="", ylabel=""
    )
    for spine in ax.spines.values():
        spine.set_color("#c8d4df")
    step = 10 ** math.floor(math.log10(w * 0.2))
    if step * 2 <= w * 0.2:
        step *= 2
    ax.plot(
        [0.05, 0.05 + step / w], [0.054, 0.054], color=ink, lw=2, transform=ax.transAxes
    )
    ax.text(0.05, 0.08, f"{step:g} m", transform=ax.transAxes, color=ink, fontsize=9)
    txt(0.635, 0.793, "绕行" if bypass else "侧向经过", 16, color)
    txt(0.635, 0.737, textwrap.fill(t["published_phrase"], 20), 12)
    rows = [
        ("转角里程", f"K{t['start_m'] / 1000:.3f}"),
        ("转角及方向", f"{t['angle_deg']:.1f}°   向{t['direction']}"),
        ("单侧取样长度", f"{t['window_m']:.1f} m"),
        ("本段至该地块最近距离", f"{obj['distance_m']:.2f} m"),
        ("直连线在该地物内的长度", f"{obj['chord_inside_m']:.2f} m"),
        ("取样缩短 10% 后的长度", f"{obj['short_chord_inside_m']:.2f} m"),
    ]
    for i, (label, value) in enumerate(rows):
        y = 0.62 - i * 0.055
        txt(0.635, y, label, 10, "#506783")
        txt(0.95, y, value, 11, ha="right")
    txt(0.635, 0.265, "全线未进入或触及图中地块。", 11, color)
    txt(
        0.635,
        0.22,
        (
            "两次直连均穿入该地物，支持描述绕行。"
            if bypass
            else "直连证据不足，仅说明经过方位。"
        ),
        10,
    )
    txt(0.635, 0.18, "图中距离仅指该地块，合规表取沿线同名地物最小值。", 9, "#506783")
    for x, label, c in [
        (0.055, "━  实际线路及走向", ink),
        (0.25, "┄  假设直连", "#c26117"),
        (0.393, "···  缩短取样", "#7359a6"),
        (0.538, "■  目标地物", "#218467"),
    ]:
        txt(x, 0.13, label, 10, c)
    txt(
        0.055,
        0.07,
        f"{t['fact_id']}   /   {obj['source_uid']}     ·     图上方为坐标北。虚线仅用于空间对照，不能证明设计动机。",
        9,
        "#506783",
    )
    pdf.savefig(fig)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args()
    ctx = load_context(args.config)
    facts = read_json(ctx.source / "route_facts.json")
    narratives = read_json(ctx.source / "narrative.json")
    replay = {s["id"]: s for s in ctx.facts["schemes"]}
    features = {o["uid"]: o for o in ctx.catalog.features}
    cases = []
    total = 0
    for f in sorted(
        facts["schemes"],
        key=lambda s: s["id"] != facts["recommendation"]["recommended_scheme_id"],
    ):
        route = LineString(f["path"])
        turns = replay[f["id"]]["turns"]
        if [t["fact_id"] for t in turns] != [t["fact_id"] for t in f["turns"]]:
            raise ValueError("转角清单与当前路线不符")
        for t, expected in zip(f["turns"], turns):
            total += 1
            obj = selected_object(t)
            if (
                obj != selected_object(expected)
                or t["selected_uid"] != expected["selected_uid"]
            ):
                raise ValueError(f"{t['fact_id']} 地物判读与当前数据不符")
            if not obj:
                continue
            t["published_phrase"] = published_relation(
                t, narratives[f["id"]]["paragraphs"]
            )
            geom = features[obj["source_uid"]]["geometry"]
            local = check_geometry(t, route, geom, obj)
            cases.append((f, t, obj, local, geom))
    print(f"重算 {total} 个转角，核对 {len(cases)} 条地物描述。")
    if not cases:
        return
    font = Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc")
    if font.is_file():
        fontManager.addfont(font)
    plt.rcParams["font.family"] = (
        ["Noto Sans CJK JP", "DejaVu Sans"]
        if font.is_file()
        else ["SimSun", "SimHei", "DejaVu Sans"]
    )
    path = ctx.source / "转角判读图.pdf"
    with PdfPages(path) as pdf:
        for n, case in enumerate(cases, 1):
            draw(pdf, *case, n)
    print(path)


if __name__ == "__main__":
    main()
