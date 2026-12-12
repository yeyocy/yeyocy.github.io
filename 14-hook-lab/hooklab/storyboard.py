# -*- coding: utf-8 -*-
"""AIGC 分镜表编译：把胜出的脚本编译成 4–6 镜结构化分镜，并导出中英双语视频 Prompt。

为什么不做「按句切镜」而是按**时间窗 + 句边界**切
------------------------------------------------
按句切，一句 12 字会切出 6 个 2 秒的碎镜，可灵/即梦生成的画面会互相打架；
按固定 4 段切，又会出现「8–15 秒只有一句话」的空镜。这里的规则是：
先按 4 个时间窗分组，再对最长的组二分（切口贴近句中点、优先落在句末），
直到 4–6 镜为止——既保证每镜有独立叙事功能，又保证每镜时长不为 0。

Prompt 只描述**画面能拍出来的东西**：景别、运镜、主体、情绪、光线、时长。
不写「高级感」「大片感」这类模型听不懂的词，也不写台词——台词交给配音轨，
否则模型会把字幕烧进画面。
"""

from __future__ import annotations

from typing import Any

from hooklab import analyzer as A
from hooklab import rules as R

PROMPT_KEYS = ["size", "camera", "size_en", "camera_en", "subject", "mood", "mood_en",
               "light", "light_en", "dur"]


def fill(tpl: str, values: dict[str, str]) -> str:
    out = tpl
    for key in PROMPT_KEYS:
        out = out.replace("{" + key + "}", values.get(key, ""))
    return out


def tenths(cs: int) -> int:
    return cs // 10


def fmt_sec(cs: int) -> str:
    t = tenths(cs)
    return "%d.%d" % (t // 10, t % 10)


def fmt_dur(cs: int) -> str:
    t = tenths(cs)
    if t <= 0:
        return "1.0"
    return "%d.%d" % (t // 10, t % 10)


def _clean(text: str, limit: int) -> str:
    s = text.strip()
    while s and (s[0] in R.PUNCT or s[0] in R.WHITESPACE):
        s = s[1:]
    s = s.replace("\n", " ").strip()
    while s and s[-1] in R.PUNCT:
        s = s[:-1]
    if len(s) > limit:
        s = s[:limit]
    return s


def subject_of(text: str) -> str:
    """画面主体：取第一个小句，切到 SUBJECT_MAX 字——避免把整句台词塞进 Prompt。

    小句太短（< 5 字，例如「她说：」）时继续往后找下一个小句边界，
    否则 Prompt 里的主体会变成一个没有画面的词。
    """
    s = text.strip()
    while s and (s[0] in R.PUNCT or s[0] in R.WHITESPACE):
        s = s[1:]
    s = s.replace("\n", " ")
    cut = len(s)
    first = -1
    for i, ch in enumerate(s):
        if ch in R.CLAUSE_END:
            if first < 0:
                first = i
            if i >= 5:
                cut = i
                break
    if cut == len(s) and first >= 0:
        cut = first
    s = s[:cut].strip()
    while s and s[-1] in R.PUNCT:
        s = s[:-1]
    if len(s) > R.SUBJECT_MAX:
        s = s[:R.SUBJECT_MAX]
    return s


def char_time(segs: list[dict[str, Any]], off: int, is_end: bool) -> int:
    """字符偏移 → 时长厘秒（切口落在句末时精确等于该句边界）。"""
    if not segs:
        return 0
    for seg in segs:
        if seg["s"] <= off < seg["e"]:
            span = seg["e"] - seg["s"]
            if span <= 0:
                return seg["start_cs"]
            return seg["start_cs"] + (off - seg["s"]) * seg["dur_cs"] // span
        if is_end and seg["e"] == off:
            return seg["end_cs"]
    if off <= segs[0]["s"]:
        return 0
    return segs[-1]["end_cs"]


def group_ranges(text: str, segs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    buckets: list[list[dict[str, Any]]] = [[] for _ in R.WINDOWS]
    for seg in segs:
        buckets[seg["window"]].append(seg)
    ranges = []
    for items in buckets:
        if items:
            ranges.append({"s": items[0]["s"], "e": items[-1]["e"]})

    guard = 0
    while len(ranges) < R.SHOT_MAX and guard < 12:
        guard += 1
        best = -1
        best_len = 0
        for i, r in enumerate(ranges):
            ln = r["e"] - r["s"]
            if ln >= 24 and ln > best_len:
                best_len = ln
                best = i
        if best < 0:
            break
        r = ranges[best]
        mid = (r["s"] + r["e"]) // 2
        cut = -1
        for i in range(mid, min(r["e"], mid + 24)):
            if text[i] in R.SENT_END:
                cut = i + 1
                break
        if cut < 0:
            for i in range(mid, max(r["s"], mid - 24), -1):
                if text[i] in R.SENT_END:
                    cut = i + 1
                    break
        if cut < 0:
            cut = mid
        if cut <= r["s"] or cut >= r["e"]:
            break
        ranges[best:best + 1] = [{"s": r["s"], "e": cut}, {"s": cut, "e": r["e"]}]

    while len(ranges) > R.SHOT_MAX:
        ranges[-2:] = [{"s": ranges[-2]["s"], "e": ranges[-1]["e"]}]

    for r in ranges:
        r["t0_cs"] = char_time(segs, r["s"], False)
        r["t1_cs"] = char_time(segs, r["e"], True)
        if r["t1_cs"] <= r["t0_cs"]:
            r["t1_cs"] = r["t0_cs"] + 100
    return ranges


def pick_mood(body: str) -> dict[str, str]:
    if A.has_any(body, R.CONFLICT_TOKENS):
        for m in R.MOOD_RULES:
            if m["code"] == "B01":
                return m
    if A.has_number(body):
        for m in R.MOOD_RULES:
            if m["code"] == "B02":
                return m
    if A.has_any(body, R.POS_BY_CODE["B04"]["tokens"]):
        for m in R.MOOD_RULES:
            if m["code"] == "B04":
                return m
    if A.has_any(body, R.POS_BY_CODE["B05"]["tokens"]):
        for m in R.MOOD_RULES:
            if m["code"] == "B05":
                return m
    return R.MOOD_DEFAULT


def compile_storyboard(text: str, platform_key: str = "kuaishou") -> dict[str, Any]:
    src = text or ""
    res = A.analyze(src, platform_key)
    segs = A.annotate_segments(A.split_segments(src))
    ranges = group_ranges(src, segs)

    shots: list[dict[str, Any]] = []
    for i, r in enumerate(ranges):
        body_raw = src[r["s"]:r["e"]]
        body = _clean(body_raw, 60)
        tpl_idx = R.SHOT_SEQUENCE[i] if i < len(R.SHOT_SEQUENCE) else len(R.SHOT_TEMPLATES) - 1
        tpl = R.SHOT_TEMPLATES[tpl_idx]
        mood = pick_mood(body_raw)
        subject = subject_of(body_raw) or "空镜"
        dur = fmt_dur(r["t1_cs"] - r["t0_cs"])
        values = {
            "size": tpl["size"], "camera": tpl["camera"],
            "size_en": tpl["size_en"], "camera_en": tpl["camera_en"],
            "subject": subject, "mood": mood["zh"], "mood_en": mood["en"],
            "light": mood["light_zh"], "light_en": mood["light_en"], "dur": dur,
        }
        shots.append({
            "idx": i + 1,
            "t0": fmt_sec(r["t0_cs"]), "t1": fmt_sec(r["t1_cs"]),
            "time_label": "%s–%ss" % (fmt_sec(r["t0_cs"]), fmt_sec(r["t1_cs"])),
            "dur": dur,
            "size": tpl["size"], "camera": tpl["camera"],
            "subject": subject,
            "line": body,
            "sfx": tpl["sfx"],
            "mood": mood["zh"],
            "prompt_zh": fill(tpl["zh"], values),
            "prompt_en": fill(tpl["en"], values),
        })

    zh = "\n\n".join("镜 %d｜%s｜%s %s\n%s" % (s["idx"], s["time_label"], s["size"], s["camera"],
                                             s["prompt_zh"]) for s in shots)
    en = "\n\n".join("Shot %d | %s | %s\n%s" % (s["idx"], s["time_label"], s["size"], s["prompt_en"])
                     for s in shots)
    return {
        "shots": shots,
        "n": len(shots),
        "platform": res["platform"],
        "score": res["scores"],
        "total_sec": fmt_sec(ranges[-1]["t1_cs"]) if ranges else "0.0",
        "prompt_zh": zh, "prompt_en": en,
        "tool": {"name": "可灵 / 即梦 / Sora", "ratio": "9:16", "note":
                 "逐镜复制即可；同一条视频请固定同一 seed 与同一主体描述，否则镜头之间会换人。"},
    }
