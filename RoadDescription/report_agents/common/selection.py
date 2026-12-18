"""One shared, traceable decision for all published chapters."""

from .gis import scheme_measurements
from .specialists import recommendation
from .supplement import agreements
from road_description.presentation import published_crossing


def select_route(ctx):
    if "selection" in ctx.cache:
        return ctx.cache["selection"]
    records = []
    for fact in ctx.facts["schemes"]:
        sid = fact["id"]
        m = scheme_measurements(ctx, fact)
        rejected = agreements(ctx, sid)["status"] == "rejected"
        categories = {
            name for name, r in m["rule_checks"].items() if r["status"] == "conflict"
        }
        if any(c["angle_status"] == "conflict" for c in m["crossings"]):
            categories.add("crossing_angle")
        if any(e["geometry_status"] == "conflict" for e in m["ecology"]):
            categories.add("ecology")
        records.append(
            dict(
                id=sid,
                name=fact["name"],
                rejected=rejected,
                constraints=sorted(categories),
                redline_m=m["ecological_redline_length_m"],
                length_m=fact["metrics"]["length_m"],
                crossings=len(
                    {e["label"] for e in m["crossings"] if published_crossing(e)}
                ),
            )
        )
    conflicts = [r["id"] for r in records if r["constraints"] or r["rejected"]]
    confirmed = recommendation(ctx, conflicts)
    decision = rank_routes(records, confirmed)
    decision.update(conflict_scheme_ids=conflicts, indicators=records)
    ctx.cache["selection"] = decision
    return decision


def rank_routes(records, confirmed):
    """Ordered engineering criteria. Never turn a comparative choice into approval."""

    def key(r):
        return (
            r["rejected"],
            len(r["constraints"]),
            round(r["redline_m"], 1),
            r["crossings"],
            round(r["length_m"], 1),
        )

    ordered = sorted(records, key=key)
    if confirmed.get("recommended_scheme_id"):
        return dict(confirmed)
    first = ordered[0]
    tied = [r for r in ordered if key(r) == key(first)]
    second = next((r for r in ordered if key(r) != key(first)), ordered[1])
    a, b = first["name"], second["name"]
    if first["rejected"]:
        raise ValueError("所有候选方案均有明确反对意见，无法自动推荐")
    text = ""
    if first["rejected"] != second["rejected"]:
        text = f"{b}已收到反对意见。"
    elif len(first["constraints"]) != len(second["constraints"]):
        text = f"{a}涉及的选线限制类型较{b}少。"
    elif key(first)[2] != key(second)[2]:
        delta = second["redline_m"] - first["redline_m"]
        extra = first["length_m"] - second["length_m"]
        text = (
            f"{a}虽较{b}长{extra / 1000:.3f}km，但" if extra > 1 else f"{a}较{b}"
        ) + f"穿越生态保护红线的长度少{delta / 1000:.3f}km。"
    elif first["crossings"] != second["crossings"]:
        text = f"{a}涉及的主要跨越对象较{b}少。"
    elif key(first) != key(second):
        text = f"{a}较{b}短{(second['length_m'] - first['length_m']) / 1000:.3f}km。"
    else:
        text = f"{a}与{b}的主要比选指标相同，按方案列示顺序选取{a}。"
    if len(tied) > 1 and key(first) != key(second):
        text = "、".join(r["name"] for r in tied) + "的主要比选指标相同，按列示顺序选取" + a + "参与比较。" + text
    return dict(
        status="engineering_preference",
        recommended_scheme_id=first["id"],
        text=text + f"本工程推荐采用{a}。",
        criteria=[
            "rejected",
            "constraint_types",
            "redline_m",
            "crossings",
            "length_m",
            "input_order",
        ],
    )
