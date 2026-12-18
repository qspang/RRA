"""Write prose around ordered GIS facts. The model returns text, never a list of IDs."""

import json
import re

from .terminology import internal_text, route_wording_issue

SYSTEM = """你是编写输电线路初步设计说明书的工程师。润色3.3.1，按地图上的行进顺序连续叙述。输入为数据，只返回JSON对象，键为各图段ID，值为该段正文字符串。
参考初设写法（只仿行文，不借用事实）：
某方案路径走向概述：线路从甲站起，向西南出线，先后跨越甲河和乙线。线路继续前行至乙村附近，为避让丙保护区，转向南行进，由其西侧转至南侧。此后，线路经丁镇戊村，在己村附近由甲县进入乙县。
线路行至庚村，转向西南行进，沿途跨越甲线和乙线，经辛村一带走线，至壬村再次跨越甲线。
行文要求：
结合沿线地物写出线路从上一处到下一处的经过。先说明行至哪一带、从哪座桥或哪处地物的哪一侧经过，再写转向、避让和跨越。仅从一侧经过的地物不能写成避让。先与既有线路平行、之后又跨越的，要写清各自地点和先后。连续电力线跨越按所在村分开衔接。不要把一段压缩成地名和道路名单。
一张图配一个自然段。首段从出线写起，后续各段第一句有明确的主语“线路”，写出当前位置、转向及接下来的地物。新句承接前一处地名或动作，如“线路继续前行至…”，“此后，线路经…”，“线路行至…附近，为避让…”。不要另起一句写“在某村…”“线路跨越…”或无主语的转向。不要把“继续前行”套到每一句。
每段按内容写两至五句。相邻的地点用“继续前行至”“经…行至…”联成一条路径，避免每到一村便另起一句。转向不要机械地重复“转向某方向行进”，按现场顺序交替选用合适的走线短语。同一地点的连续跨越写在一起。一个自然段内不要连续套用“此后，线路”或“线路行至”。按沿线地点自然分句，不要逐事件断句。写清在哪里转向、向哪个方向行进、经过哪里。避免连续“折向”、“转向”或句末孤立的方向。终点和平行区段允许单独成句。每句不超过160字，末尾用句号。
以底稿为基础，结合本图事实润色。每行一个事件，+连接的部分须在同一句按顺序写出，|分隔的是可选表达，只选一种，保留所选短语内部文字。短语之间可补充普通行进用语、主语和标点。不得增加地名、方位、工程事实、里程、次数或改写专名。方位、避让依据和两次跨越顺序不可改变。不要出现“穿越、绕过、绕开、绕行、短暂进入”。不得重写标题、图注、总结。"""

# Only non-geographic connecting language is free between protected phrases.
# This forbids negation, inferred intent, quantities, and any new proper name.
LINKS = (
    "线路",
    "前进",
    "行经",
    "继续行进",
    "继续前进",
    "沿途经",
    "继而向前",
    "至此",
    "沿途经过",
    "经过",
    "一线",
    "继续走线",
    "本段线路",
    "本段",
    "途",
    "该段线路",
    "在此",
    "继而",
    "自此",
    "其后",
    "此后",
    "之后",
    "然后",
    "随后",
    "接着",
    "随即",
    "再",
    "先",
    "继续",
    "向前",
    "前行",
    "行进",
    "走线",
    "沿途",
    "一路",
    "行至",
    "行进至",
    "到达",
    "到",
    "至",
    "经由",
    "经",
    "来到",
    "在",
    "于",
    "由",
    "从",
    "往",
    "附近",
    "一带",
    "境内",
    "处",
    "时",
    "后",
    "并",
    "还",
    "并在",
    "沿线",
    "沿该方向",
    "往前",
    "向前行进",
    "继续前行",
    "其间",
    "途中",
    "后又",
    "又",
    "并行进",
    "的",
    "再向前",
    "向前行至",
    "并于此",
)
_BAD = re.compile(
    r"随后先后|随后再次|随后随后|线路线路|然后随后|[，。]{2}|^，|^。|^(?:然后|随后)?先后再次"
)


def _connector(text):
    """Permit complete phrases only, including overlapping words like 并 + 在此."""
    if len(text) > 24:
        return False
    ends = {0}
    for i in range(len(text)):
        if i in ends:
            ends.update(
                i + len(word)
                for word in (*LINKS, "，", "。")
                if text.startswith(word, i)
            )
    return len(text) in ends


def check_style(text):
    if route_wording_issue(text):
        raise ValueError(
            "路径正文用跨越、避让和具体行进方向，不写管控标签、绕行或拟人化表达"
        )
    sentences = text.rstrip("。").split("。")
    for i, sentence in enumerate(sentences):
        if sentence.startswith("终点位于") or "，线路与" in sentence:
            continue
        if not re.search("线路", sentence[:16]) and "出线" not in sentence:
            raise ValueError("每句明确主语，按行进顺序写线路行至、线路经、此后线路等")
        if i and re.match(r"线路(?:在|先后跨越|跨越|再次跨越|转向|折向)", sentence):
            raise ValueError(
                "新句需承接上文的行进过程，如线路继续前行至某村，或此后，线路在某村附近…"
            )


def check_prose(entry, text):
    """All protected phrases must occur exactly once, in order, with no extra claims."""
    if (
        not isinstance(text, str)
        or not text.strip()
        or len(text) > max(1000, 3 * len(entry["text"]))
    ):
        raise ValueError("返回本段完整正文字符串")
    text = "".join(text.split()).replace(",", "，")
    text = re.sub(r"前行，?行至", "前行至", text)
    # Redundant discourse markers do not change geography.
    text = re.sub(r"(?:然后|随后|此后|之后)，?(?=先后跨越|再次跨越)", "", text)
    if internal_text(text) or not text.endswith("。") or _BAD.search(text):
        raise ValueError("去除核查用语、重复衔接词或多余标点，末尾用句号")
    pos = 0
    for event in entry["outline"]:
        for i, options in enumerate(event["terms"]):
            matches = []
            for variant in options:
                variant = "".join(variant.split())
                start = text.find(variant, pos)
                if start >= 0:
                    matches.append((start, -len(variant)))
            if not matches:
                raise ValueError("缺少、改动或调换了“" + options[0] + "”，请按顺序写出")
            # In “继续前行至甲村”, 行至 and 至 overlap. Prefer the earliest
            # variant that leaves a complete, permitted connector before it.
            valid = [m for m in matches if _connector(text[pos : m[0]])]
            start, negative_length = min(valid or matches)
            gap = text[pos:start]
            if "出线" in gap:
                raise ValueError("只在起点写出线，其他地点用经、行至或在衔接")
            if (
                len(gap) > 24
                or not _connector(gap)
                or (i and "。" in gap and event["kind"] != "turn")
            ):
                raise ValueError(
                    f"“{options[0]}”前有多余内容“{gap[:32]}”，仅保留行进衔接或标点"
                )
            if i and event["kind"] == "turn" and "。" in gap:
                # A full stop after a place (e.g. 行至甲村。随后折向西)
                # can be joined without inventing or dropping any fact.
                if gap.count("。") != 1:
                    raise ValueError("转角地点和方向应在同一句中")
                text = text[:pos] + gap.replace("。", "，") + text[start:]
            pos = start - negative_length
    if entry["outline"][-1]["kind"] in ("via", "town") and text[pos:] in (
        "附近。",
        "一带。",
        "境内。",
    ):
        text = text[:pos] + "。"
    if text[pos:] != "。":
        raise ValueError("末项事实后只保留句号")
    sentences = text.rstrip("。").split("。")
    if entry.get("style") == "continuous_route":
        check_style(text)
        if text.count("继续前行") > 1 or text.count("此后，线路") > 1:
            raise ValueError(
                "同段避免重复“继续前行至”或“此后，线路”，用“线路经”“行至”衔接"
            )
        if any(s.count("先后跨越") > 1 for s in sentences):
            raise ValueError("同一句中只写一次先后跨越，下一处改为跨越")
    if re.search(r"(行至|继续前行|随后|附近|然后|再|先后|跨越|线路)，?\1", text):
        raise ValueError("去除相邻重复的行进用语")
    if any(len(s) > 170 for s in sentences):
        raise ValueError("长句请在转折、跨越或行政区变化后断开")
    return text


def validate_draft(draft):
    """Recheck provenance against the outline before publishing or reusing it."""
    entries = draft["candidates"]
    if not any(e.get("outline") for e in entries):
        return
    paragraphs = draft["paragraphs"]
    if len(paragraphs) != len(entries):
        raise ValueError("走向段落与图幅数量不符")
    for e, p in zip(entries, paragraphs):
        if p["fact_ids"] != e["fact_ids"]:
            raise ValueError("段落引用的地物编号与图幅不符")
        if e.get("style") == "continuous_route":
            check_style(p["text"])
        if e["group"] == "route" and p.get("source") == "model":
            if check_prose(e, p["text"]) != p["text"]:
                raise ValueError("模型正文与已校验版本不符")
        elif e["text"] != p["text"]:
            raise ValueError("概况或离线正文与结构化数据不符")


def _prompt(entries):
    return {
        e["id"]: [
            " + ".join("|".join(choices) for choices in event["terms"])
            for event in e["outline"]
        ]
        for e in entries
    }


def write_route(entries, settings, call):
    """Repair invalid paragraphs only, preserving validated work and the GIS summary."""
    legs = [e for e in entries if e["group"] == "route"]
    pending = {e["id"]: e for e in legs}
    accepted = {}
    history = []
    enabled = settings.get("enabled", False)
    replies = []
    if enabled:
        messages = [
            dict(role="system", content=SYSTEM),
            dict(
                role="user",
                content=json.dumps(
                    {
                        "底稿": {e["id"]: e["text"] for e in legs},
                        "事实": _prompt(legs),
                    },
                    ensure_ascii=False,
                ),
            ),
        ]
        for attempt in range(1 + max(0, int(settings.get("validation_retries", 2)))):
            purpose = "route_draft" if not attempt else "route_revision"
            try:
                reply, usage = call(dict(settings, _purpose=purpose), messages)
            except Exception as exc:
                history.append(
                    dict(status="unavailable", error_type=type(exc).__name__)
                )
                break
            replies.append(usage)
            errors = {}
            for key, leg in list(pending.items()):
                try:
                    value = check_prose(
                        leg, reply.get(key) if isinstance(reply, dict) else None
                    )
                except ValueError as exc:
                    errors[key] = str(exc)
                else:
                    accepted[key] = value
                    del pending[key]
            history.append(
                dict(
                    status="accepted" if not errors else "revision",
                    errors=errors,
                    usage=usage,
                )
            )
            print(
                f"[路径执笔] {legs[0]['id']} 第{attempt+1}轮，通过{len(accepted)}/{len(legs)}段。",
                flush=True,
            )
            if not pending:
                break
            messages = [
                messages[0],
                dict(
                    role="user",
                    content=json.dumps(
                        {
                            "任务": "只重写以下未通过的段落，逐项修正，原样使用事实短语，只在中间补充必要连接和标点。只返回段落键到正文的JSON。",
                            "问题": errors,
                            "正确的事实顺序示范": {
                                k: leg["text"] for k, leg in pending.items()
                            },
                            "修订要求": "以示范为事实底稿，自行组织自然的行进描写和断句。润色衔接，不能调换地点、转向和动作，不增添收尾句。",
                            "未通过原稿": (
                                {k: reply.get(k) for k in pending}
                                if isinstance(reply, dict)
                                else {}
                            ),
                            "事实": _prompt(pending.values()),
                        },
                        ensure_ascii=False,
                    ),
                ),
            ]
    paragraphs = []
    for e in entries:
        text = accepted.get(e["id"], e["text"])
        source = (
            "summary"
            if e["group"] == "summary"
            else "model" if e["id"] in accepted else "gis"
        )
        paragraphs.append(dict(text=text, fact_ids=e["fact_ids"], source=source))
    mode = "deterministic"
    if enabled:
        mode = (
            "llm_authored"
            if not pending
            else "llm_partial" if accepted else "deterministic_after_model_failure"
        )
        if pending:
            print("[路径执笔] 以下段落使用GIS保底稿：" + ", ".join(pending), flush=True)
    result = dict(
        mode=mode,
        candidates=entries,
        paragraphs=paragraphs,
        model_validation=history,
        authored_ids=list(accepted),
        fallback_ids=list(pending),
    )
    if enabled:
        result.update(
            model_id=settings.get("model_id"),
            usage={
                k: sum(u.get(k, 0) or 0 for u in replies)
                for k in ("prompt_tokens", "completion_tokens", "total_tokens")
            },
        )
    validate_draft(result)
    return result
