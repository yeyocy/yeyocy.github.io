# -*- coding: utf-8 -*-
"""4 种结构化开篇改装 + 双曲线 Lift + 单条 10 万曝光的有效 VV / 分账收益增量。

改装不是「让模型重写一遍」，而是**四种可审计的结构手术**：
    A 倒叙高潮   —— 把全篇冲突最强的一句整句搬到第 1 句，正文删掉重复
    B 反常识提问 —— 抽出核心对象，套「为什么 X 反而 Y」的信息缺口
    C 数字痛点   —— 抽出全篇最大数字锚点，套「多少钱 / 多久 / 第几次」
    D 身份反差   —— 抽出身份词，配一个不该出现在这个身份上的处境

每种都只**替换开场**（外加删掉原稿里拖慢节奏的第一句），正文一字不改——
这样「改装后涨了多少」的归因才站得住：变量只有开场。

Lift 的算法与模块 1 完全同源：改完的稿子重新跑一遍 `analyzer.analyze()`，
拿同一条平台基准算差分。收益公式在 `analyze()` 里，页面上的数字可以逐位复算。
"""

from __future__ import annotations

from typing import Any

from hooklab import analyzer as A
from hooklab import rules as R

MAX_BODY_CHARS = R.MAX_BODY_CHARS
CN_DIGITS = A.CN_DIGITS
CN_DIGIT_VAL = R.CN_DIGIT_VAL
CN_UNIT_VAL = R.CN_UNIT_VAL
CN_BIG_VAL = R.CN_BIG_VAL
UNIT_CHARS = R.UNIT_CHARS
MONEY_UNITS = R.MONEY_UNITS
TIME_UNITS = R.TIME_UNITS


# ---------------------------------------------------------------------------
# 数字抽取
# ---------------------------------------------------------------------------
def cn_to_int(s: str) -> int:
    total = 0
    section = 0
    number = 0
    for ch in s:
        if ch in CN_DIGIT_VAL:
            number = CN_DIGIT_VAL[ch]
        elif ch in CN_UNIT_VAL:
            if number == 0:
                number = 1
            section += number * CN_UNIT_VAL[ch]
            number = 0
        elif ch in CN_BIG_VAL:
            section = (section + number) * CN_BIG_VAL[ch]
            total += section
            section = 0
            number = 0
    return total + section + number


def extract_numbers(text: str) -> list[dict[str, Any]]:
    """抽出所有数字锚点：{value, raw, unit, strong, s, e}。两侧同构。

    `strong` 是「能当钩子用」的数字：有量词、有阿拉伯数字、或数值 ≥ 10。
    「一些」「一步一步」里的「一」不算——否则会被当成价格锚点生成「一，我试了」。
    """
    out: list[dict[str, Any]] = []
    n = len(text)
    i = 0
    while i < n:
        ch = text[i]
        if "0" <= ch <= "9":
            j = i
            while j < n and ("0" <= text[j] <= "9" or text[j] in "./:%-"):
                j += 1
            raw = text[i:j]
            digits = "".join(c for c in raw if "0" <= c <= "9")
            if not digits:
                i = j
                continue
            val = int(digits[:9])
            unit = _unit_after(text, j)
            out.append({"value": val, "raw": raw, "unit": unit,
                        "strong": not _is_year(val, unit), "s": i, "e": j})
            i = j
            continue
        if ch in CN_DIGITS:
            j = i
            while j < n and text[j] in CN_DIGITS:
                j += 1
            raw = text[i:j]
            val = cn_to_int(raw)
            if val > 0:
                unit = _unit_after(text, j)
                out.append({"value": val, "raw": raw, "unit": unit,
                            "strong": (bool(unit) or val >= 10) and not _is_year(val, unit),
                            "s": i, "e": j})
            i = j
            continue
        i += 1
    return out


def _is_year(value: int, unit: str) -> bool:
    """1900–2100 且带「年」的数字是年份，不是痛点锚点（否则会生成「2015 年，我等了」）。"""
    return unit[:1] == "年" and 1900 <= value <= 2100


def _unit_after(text: str, j: int) -> str:
    n = len(text)
    k = j
    while k < n and text[k] in R.WHITESPACE:
        k += 1
    out = ""
    while k < n and len(out) < 2 and text[k] in UNIT_CHARS:
        out += text[k]
        k += 1
    return out


def biggest_number(text: str) -> dict[str, Any] | None:
    """全篇最大的「强」数字锚点；没有就返回 None（由调用方走兜底话术）。"""
    nums = [n for n in extract_numbers(text) if n["strong"]]
    if not nums:
        return None
    best = nums[0]
    for item in nums:
        if item["value"] > best["value"]:
            best = item
    return best


# ---------------------------------------------------------------------------
# 句级素材抽取
# ---------------------------------------------------------------------------
def _seg_texts(text: str) -> list[dict[str, Any]]:
    return [s for s in A.split_segments(text) if s["chars"] > 0]


def pick_conflict_sentence(text: str) -> dict[str, Any] | None:
    """全篇冲突最强的一句：冲突词 ×2 + 数字 ×3 + 感官动词 ×2。"""
    best = None
    best_score = -1
    for seg in _seg_texts(text):
        body = seg["text"]
        score = 0
        score += 2 * A.count_hits(body, R.CONFLICT_TOKENS)
        score += 3 if A.has_number(body) else 0
        score += 2 * A.count_hits(body, R.POS_BY_CODE["B03"]["tokens"])
        if score > best_score:
            best_score = score
            best = seg
    if best is None or best_score <= 0:
        segs = _seg_texts(text)
        return segs[0] if segs else None
    return best


def pick_object(text: str) -> str:
    """核心对象：优先「能拍出来」的具体名词，其次数字锚点，最后兜底。"""
    best_pos = -1
    best_word = ""
    for word in R.OBJECT_NOUNS:
        p = text.find(word)
        if p >= 0 and (best_pos < 0 or p < best_pos or (p == best_pos and len(word) > len(best_word))):
            best_pos = p
            best_word = word
    if best_word:
        return best_word
    num = biggest_number(text)
    if num:
        return (num["raw"] + num["unit"])[:8]
    return "这件事"


def pick_identity(text: str) -> tuple[str, str]:
    found = ""
    pos = -1
    for tok in R.IDENTITY_TOKENS:
        p = text.find(tok)
        if p >= 0 and (pos < 0 or p < pos):
            pos = p
            found = tok
    pair = R.IDENTITY_PAIRS[len(text) % len(R.IDENTITY_PAIRS)]
    if found:
        for cand in R.IDENTITY_PAIRS:
            if cand[0] == found:
                return cand
        return (found, pair[1])
    return pair


def metric_of(unit: str, raw: str = "") -> str:
    """根据量词判断这是「钱 / 时间 / 次数」哪一类痛点。

    「二十八万」这种中文数字会把「万」吃进数字里，unit 变成空串，
    所以这里额外看 raw 的末位是不是万/亿。
    """
    if unit and unit[0] in MONEY_UNITS:
        return R.METRIC_WORDS["money"]
    if raw and raw[-1] in "万亿":
        return R.METRIC_WORDS["money"]
    if unit and unit[0] in TIME_UNITS:
        return R.METRIC_WORDS["time"]
    return R.METRIC_WORDS["count"]


def strip_lead(text: str, drop_first: bool) -> str:
    """删掉拖节奏的开场句（仅在原稿第一窗确实命中负向时），并截到 MAX_BODY_CHARS。"""
    body = text
    if drop_first:
        segs = _seg_texts(text)
        if segs:
            body = text[segs[0]["e"]:]
    body = body.strip()
    if len(body) <= MAX_BODY_CHARS:
        return body
    cut = MAX_BODY_CHARS
    limit = body
    idx = -1
    for i in range(min(cut, len(limit)) - 1, -1, -1):
        if limit[i] in R.SENT_END:
            idx = i
            break
    if idx >= 0:
        return limit[:idx + 1].strip()
    return limit[:cut].strip()


# ---------------------------------------------------------------------------
# 4 种改装
# ---------------------------------------------------------------------------
def build_hook(text: str, base: dict[str, Any], code: str) -> tuple[str, str, dict[str, Any]]:
    """返回 (开场句, 改写后的正文, 素材说明)。"""
    w0 = base["windows"][0]
    drop_first = any(h["code"] in ("D01", "D02") for h in w0["negatives"])
    meta: dict[str, Any] = {"drop_first": drop_first}

    if code == "A":
        seg = pick_conflict_sentence(text)
        line = seg["text"].strip() if seg else "结局先给你：我赢了。"
        body = text
        if seg is not None:
            body = text[:seg["s"]] + text[seg["e"]:]
        meta["source"] = line
        return line, strip_lead(body, drop_first), meta

    if code == "B":
        obj = pick_object(text)
        twist = R.TWISTS[len(text) % len(R.TWISTS)]
        meta["source"] = obj
        hook = "为什么%s，反而%s？" % (obj, twist)
        return hook, strip_lead(text, drop_first), meta

    if code == "C":
        num = biggest_number(text)
        if num is None:
            hook = "我花了 3000 块买了个教训，今天一次说清。"
            meta["source"] = "3000 块"
        else:
            hook = "%s%s，我%s，今天一次说清。" % (
                num["raw"], num["unit"], metric_of(num["unit"], num["raw"]))
            meta["source"] = num["raw"] + num["unit"]
        return hook, strip_lead(text, drop_first), meta

    # D
    id1, id2 = pick_identity(text)
    meta["source"] = id1
    return "%s，%s。" % (id1, id2), strip_lead(text, drop_first), meta


def remix_one(text: str, code: str, platform_key: str = "kuaishou") -> dict[str, Any]:
    strat = None
    for s in R.REMIX:
        if s["code"] == code:
            strat = s
    if strat is None:
        strat = R.REMIX[0]
        code = strat["code"]

    base = A.analyze(text, platform_key)
    hook, body, meta = build_hook(text, base, code)
    new_text = (hook + "\n" + body).strip() if body else hook
    after = A.analyze(new_text, platform_key)

    b3 = base["retention_pm"][3]
    b15 = base["retention_pm"][15]
    b30 = base["retention_pm"][30]
    a3 = after["retention_pm"][3]
    a15 = after["retention_pm"][15]
    a30 = after["retention_pm"][30]

    gains = {
        "d3_pp": (a3 - b3) / 10.0,
        "d15_pp": (a15 - b15) / 10.0,
        "d30_pp": (a30 - b30) / 10.0,
        "d_eff_vv_rate": after["metrics"]["eff_vv_rate"] - base["metrics"]["eff_vv_rate"],
        "d_eff_vv": after["revenue"]["eff_vv"] - base["revenue"]["eff_vv"],
        "d_rev": after["revenue"]["rev"] - base["revenue"]["rev"],
        "d_ad_rev": after["revenue"]["ad_rev"] - base["revenue"]["ad_rev"],
        "d_hook": after["scores"]["hook"] - base["scores"]["hook"],
        "d_quality": after["scores"]["quality"] - base["scores"]["quality"],
        "label_before": base["scores"]["label"],
        "label_after": after["scores"]["label"],
    }

    return {
        "code": code, "key": strat["key"], "label": strat["label"], "short": strat["short"],
        "tagline": strat["tagline"], "why": strat["why"], "steps": list(strat["steps"]),
        "hook": hook, "text": new_text, "meta": meta,
        "before": {
            "retention_pm": base["retention_pm"],
            "retention_3s": base["metrics"]["retention_3s"],
            "retention_15s": base["metrics"]["retention_15s"],
            "completion_30s": base["metrics"]["completion_30s"],
            "quality": base["scores"]["quality"],
            "hook": base["scores"]["hook"],
            "label": base["scores"]["label"],
            "eff_vv_rate": base["metrics"]["eff_vv_rate"],
            "eff_vv": base["revenue"]["eff_vv"],
            "rev": base["revenue"]["rev"],
            "ad_rev": base["revenue"]["ad_rev"],
            "cliffs": [c["code"] for c in base["cliffs"]],
        },
        "after": {
            "retention_pm": after["retention_pm"],
            "retention_3s": after["metrics"]["retention_3s"],
            "retention_15s": after["metrics"]["retention_15s"],
            "completion_30s": after["metrics"]["completion_30s"],
            "quality": after["scores"]["quality"],
            "hook": after["scores"]["hook"],
            "label": after["scores"]["label"],
            "eff_vv_rate": after["metrics"]["eff_vv_rate"],
            "eff_vv": after["revenue"]["eff_vv"],
            "rev": after["revenue"]["rev"],
            "ad_rev": after["revenue"]["ad_rev"],
            "cliffs": [c["code"] for c in after["cliffs"]],
        },
        "gains": gains,
        "platform": base["platform"],
    }


def remix_all(text: str, platform_key: str = "kuaishou") -> dict[str, Any]:
    variants = [remix_one(text, s["code"], platform_key) for s in R.REMIX]
    best = variants[0]
    for v in variants:
        if v["gains"]["d3_pp"] > best["gains"]["d3_pp"]:
            best = v
    return {
        "variants": variants,
        "best": best["code"],
        "best_label": best["label"],
        "platform": best["platform"],
        "baseline": variants[0]["before"],
    }


def revenue_formula() -> str:
    return (
        "平均观看时长 = Σ(r_t/1000)，t=1..30（秒）；"
        "有效播放率 = 平均观看时长 ÷ 30；"
        "有效 VV = 曝光 100000 × 有效播放率；"
        "分账收益 = 有效 VV × 平台千次有效播放单价 ÷ 1000。"
    )
