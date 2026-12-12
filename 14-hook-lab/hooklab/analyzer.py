# -*- coding: utf-8 -*-
"""脚本拆镜 + 逐秒留存推演 + 流失断崖定位 + 综合评分。

流程（每一步都是可复现的整数运算，JS 侧 `web/hook_engine.js` 逐行同构）
--------------------------------------------------------------------
1. **拆句**：按句末符切分，句子覆盖原文每一字符（含空白），因此任何一句都能
   映射回全局字符区间 `[s, e)`，前端高亮不需要二次模糊匹配。
2. **折算时长**：中文口播 5.5 字/秒 → 时长厘秒 `chars*200//11`。
3. **分段入窗**：按句子起始时刻落进 4 个黄金时间窗（0–3 / 3–8 / 8–15 / 15–30s），
   每个窗口拿到的是原文里连续的一段切片，`abs_start/abs_end` 可直接用于染色。
4. **特征打分**：6 类负向 + 6 类正向，按窗口累计权重。
5. **逐秒推演**：`r[t] = r[t-1] - round(平台基准该秒衰减 × 窗口倍率) - 断崖额外流失`，
   倍率由该窗口的 (负向权重 − 正向权重) 决定；结果天然单调不增、不越界。
6. **定位断崖**：每个命中负向的窗口取最重的一条，落在该窗口的 `cliff_sec`，
   报告「第几秒、掉了多少 pp、因为什么」。
"""

from __future__ import annotations

from typing import Any

from hooklab import rules as R

# ---------------------------------------------------------------------------
# 基础工具
# ---------------------------------------------------------------------------
CN_DIGITS = R.CN_DIGITS
CN_UNITS = R.CN_UNITS


def spoken_chars(text: str) -> int:
    """有效口播字数：去掉标点与空白。"""
    c = 0
    for ch in text:
        if ch in R.PUNCT or ch in R.WHITESPACE:
            continue
        c += 1
    return c


def find_spans(text: str, tokens: list[str]) -> list[list[int]]:
    """子串匹配 → 非重叠区间（同起点取最长，左侧优先）。"""
    raw: list[list[int]] = []
    for tok in tokens:
        if not tok:
            continue
        start = 0
        while True:
            i = text.find(tok, start)
            if i < 0:
                break
            raw.append([i, i + len(tok)])
            start = i + len(tok)
    raw.sort(key=lambda p: (p[0], -p[1]))
    out: list[list[int]] = []
    for s, e in raw:
        if out and s < out[-1][1]:
            continue
        out.append([s, e])
    return out


def count_hits(text: str, tokens: list[str]) -> int:
    return len(find_spans(text, tokens))


def has_any(text: str, tokens: list[str]) -> bool:
    for tok in tokens:
        if tok and tok in text:
            return True
    return False


def has_number(text: str) -> bool:
    """数字锚点：阿拉伯数字，或 ≥2 个连续中文数字，或「中文数字 + 量词」。"""
    n = len(text)
    i = 0
    while i < n:
        ch = text[i]
        if "0" <= ch <= "9":
            return True
        if ch in CN_DIGITS:
            j = i
            while j < n and text[j] in CN_DIGITS:
                j += 1
            if j - i >= 2:
                return True
            if j < n and text[j] in CN_UNITS:
                return True
            i = j
            continue
        i += 1
    return False


# ---------------------------------------------------------------------------
# 拆句 / 拆窗
# ---------------------------------------------------------------------------
def split_segments(text: str) -> list[dict[str, Any]]:
    segs: list[dict[str, Any]] = []
    n = len(text)
    i = 0
    start = 0
    while i < n:
        ch = text[i]
        if ch in R.SENT_END:
            j = i + 1
            while j < n and text[j] in R.CLOSERS:
                j += 1
            segs.append(_seg(text, start, j))
            start = j
            i = j
        else:
            i += 1
    if start < n:
        segs.append(_seg(text, start, n))
    return segs


def _seg(text: str, s: int, e: int) -> dict[str, Any]:
    body = text[s:e]
    chars = spoken_chars(body)
    dur_cs = (chars * 200 + 10) // R.CPS2 if chars > 0 else 0
    return {"s": s, "e": e, "chars": chars, "dur_cs": dur_cs, "text": body}


def annotate_segments(segs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """给每句标上起止厘秒与所属时间窗（analyzer 与 storyboard 共用）。"""
    acc = 0
    for seg in segs:
        w = 0
        while w < len(R.WINDOWS) - 1 and acc >= R.WINDOW_CS[w + 1]:
            w += 1
        seg["start_cs"] = acc
        seg["end_cs"] = acc + seg["dur_cs"]
        seg["window"] = w
        acc += seg["dur_cs"]
    return segs


def build_windows(text: str, segs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    annotate_segments(segs)
    buckets: list[list[dict[str, Any]]] = [[] for _ in R.WINDOWS]
    for seg in segs:
        buckets[seg["window"]].append(seg)

    windows: list[dict[str, Any]] = []
    cursor = 0
    for i, meta in enumerate(R.WINDOWS):
        items = buckets[i]
        if items:
            abs_start = items[0]["s"]
            abs_end = items[-1]["e"]
            body = text[abs_start:abs_end]
            cursor = abs_end
            dur_cs = items[-1]["end_cs"] - items[0]["start_cs"]
        else:
            abs_start = cursor
            abs_end = cursor
            body = ""
            dur_cs = 0
        windows.append({
            "key": meta["key"], "label": meta["label"], "short": meta["short"],
            "t0": meta["t0"], "t1": meta["t1"], "cliff_sec": meta["cliff_sec"],
            "goal": meta["goal"], "abs_start": abs_start, "abs_end": abs_end,
            "text": body, "segs": len(items), "dur_cs": dur_cs,
            "negatives": [], "positives": [], "pen": 0, "bo": 0,
            "mult": R.SIM["mult_base"], "cliff_extra": 0,
        })
    return windows


# ---------------------------------------------------------------------------
# 特征检测
# ---------------------------------------------------------------------------
def detect_negatives(text: str, windows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    hits: list[dict[str, Any]] = []
    for rule in R.NEGATIVES:
        code = rule["code"]
        scope = rule["scope"]
        if scope in ("window", "early"):
            allowed = None
            if code == "D05":
                allowed = (0, 1)   # 硬广只在「过早」时才算负向
            for wi, win in enumerate(windows):
                if allowed is not None and wi not in allowed:
                    continue
                if not win["text"]:
                    continue
                spans = find_spans(win["text"], rule["tokens"])
                if not spans:
                    continue
                if code == "D04":
                    chars = spoken_chars(win["text"])
                    if len(spans) < rule["min_hits"]:
                        continue
                    if chars <= 0 or len(spans) * 1000 < rule["density_per_mille"] * chars:
                        continue
                hits.append(_neg_hit(rule, wi, win, spans))
        elif scope == "script":
            if code == "D02":
                head = text[:rule["first_chars"]]
                if not head:
                    continue
                if has_number(head):
                    continue
                if has_any(head, R.CONCRETE_NOUNS) or has_any(head, R.ACTION_VERBS):
                    continue
                wi = rule["attr_window"]
                hits.append(_neg_hit(rule, wi, windows[wi], [[0, len(head)]], abs_base=0,
                                     evidence=head))
            elif code == "D03":
                if has_any(text, R.CONFLICT_TOKENS):
                    continue
                wi = rule["attr_window"]
                hits.append(_neg_hit(rule, wi, windows[wi], [], evidence="全篇无冲突/转折词"))
            elif code == "D06":
                n = len(text)
                tail_start = n - (n * rule["tail_ratio_per_mille"] // 1000)
                tail = text[tail_start:]
                if has_any(tail, R.CTA_TOKENS):
                    continue
                wi = rule["attr_window"]
                hits.append(_neg_hit(rule, wi, windows[wi], [[tail_start, n]],
                                     abs_base=0, evidence=tail.strip()[:40]))
    hits.sort(key=lambda h: (h["window"], h["code"]))
    for h in hits:
        windows[h["window"]]["negatives"].append(h)
    for win in windows:
        win["pen"] = sum(h["weight"] for h in win["negatives"])
    return hits


def _neg_hit(rule, wi, win, spans, abs_base=None, evidence="") -> dict[str, Any]:
    if abs_base is None:
        abs_base = win["abs_start"]
    gspans = [[abs_base + s, abs_base + e] for s, e in spans]
    ev = evidence
    if not ev and spans:
        s, e = spans[0]
        ev = win["text"][s:e]
    return {
        "code": rule["code"], "key": rule["key"], "label": rule["label"],
        "weight": rule["weight"], "scope": rule["scope"], "window": wi,
        "spans": gspans, "evidence": ev,
        "advice": rule["advice"], "fix": rule["fix"],
    }


def detect_positives(text: str, windows: list[dict[str, Any]],
                     segs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    hits: list[dict[str, Any]] = []
    for rule in R.POSITIVES:
        code = rule["code"]
        if rule["scope"] == "window":
            for wi, win in enumerate(windows):
                if wi not in rule["windows"] or not win["text"]:
                    continue
                if code == "B02":
                    if not has_number(win["text"]):
                        continue
                    spans = _number_spans(win["text"])
                else:
                    spans = find_spans(win["text"], rule["tokens"])
                    if not spans:
                        continue
                hits.append(_pos_hit(rule, wi, win, spans))
        else:  # script 级：B06 短句节奏
            real = [s for s in segs if s["chars"] > 0]
            if code == "B06":
                if not real:
                    continue
                total = sum(s["chars"] for s in real)
                if total > rule["max_avg_chars"] * len(real):
                    continue
                wi = rule["attr_window"]
                avg = (total * 10 // len(real)) / 10.0     # 先取整到 0.1，两侧格式化才一致
                hits.append(_pos_hit(rule, wi, windows[wi], [],
                                     evidence="平均句长 %.1f 字 / %d 句"
                                              % (avg, len(real))))
    hits.sort(key=lambda h: (h["window"], h["code"]))
    for h in hits:
        windows[h["window"]]["positives"].append(h)
    for win in windows:
        win["bo"] = sum(h["weight"] for h in win["positives"])
    return hits


def _pos_hit(rule, wi, win, spans, evidence="") -> dict[str, Any]:
    gspans = [[win["abs_start"] + s, win["abs_start"] + e] for s, e in spans]
    ev = evidence
    if not ev and spans:
        s, e = spans[0]
        ev = win["text"][s:e]
    return {
        "code": rule["code"], "key": rule["key"], "label": rule["label"],
        "weight": rule["weight"], "scope": rule["scope"], "window": wi,
        "spans": gspans, "evidence": ev, "advice": rule["advice"],
    }


def _number_spans(text: str) -> list[list[int]]:
    """把第一个数字锚点标出来（用于高亮），两侧同构。"""
    n = len(text)
    for i in range(n):
        ch = text[i]
        if "0" <= ch <= "9":
            j = i
            while j < n and ("0" <= text[j] <= "9" or text[j] in "./:%-"):
                j += 1
            return [[i, j]]
        if ch in CN_DIGITS:
            j = i
            while j < n and text[j] in CN_DIGITS:
                j += 1
            if j - i >= 2 or (j < n and text[j] in CN_UNITS):
                return [[i, j]]
    return []


# ---------------------------------------------------------------------------
# 逐秒留存仿真
# ---------------------------------------------------------------------------
def simulate(windows: list[dict[str, Any]], base: list[int]) -> dict[str, Any]:
    """逐秒推演。每秒流失 = 当前留存 × 平台该秒相对流失率 × 窗口倍率 + 断崖额外流失。

    用**相对**流失率而不是绝对 pp 差值，是为了避免「差稿越掉越快、15 秒就归零」
    这种明显不像真实数据的曲线：人越少，每秒能掉的人也越少。
    """
    for win in windows:
        mult = R.SIM["mult_base"] + R.SIM["mult_pen"] * win["pen"] - R.SIM["mult_boost"] * win["bo"]
        mult = max(R.SIM["mult_min"], min(R.SIM["mult_max"], mult))
        win["mult"] = mult
        extra = 0
        if win["negatives"]:
            extra = max(h["weight"] for h in win["negatives"]) * R.SIM["cliff_k"]
        win["cliff_extra"] = extra

    curve = [1000]
    drops = [0] * 31
    for t in range(1, 31):
        wi = R.window_of(t)
        win = windows[wi]
        prev_base = base[t - 1]
        d0 = prev_base - base[t]
        if d0 < 0:
            d0 = 0
        rel = (d0 * 1000) // prev_base if prev_base > 0 else 0
        drop = (curve[-1] * rel * win["mult"] + 500000) // 1000000
        if t == win["cliff_sec"] and win["cliff_extra"] > 0:
            drop += win["cliff_extra"]
        if drop < 0:
            drop = 0
        nxt = curve[-1] - drop
        if nxt < R.SIM["floor_pm"]:
            nxt = R.SIM["floor_pm"]
        curve.append(nxt)
        drops[t] = curve[-2] - curve[-1]
    return {"curve": curve, "drops": drops}


def locate_cliffs(windows: list[dict[str, Any]], drops: list[int]) -> list[dict[str, Any]]:
    cliffs: list[dict[str, Any]] = []
    for wi, win in enumerate(windows):
        if not win["negatives"]:
            continue
        worst = win["negatives"][0]
        for h in win["negatives"]:
            if h["weight"] > worst["weight"]:
                worst = h
        t = win["cliff_sec"]
        drop_pm = drops[t]
        cliffs.append({
            "t": t, "window": wi, "window_label": win["short"],
            "code": worst["code"], "label": worst["label"],
            "weight": worst["weight"],
            "drop_pm": drop_pm, "drop_pp": drop_pm / 10.0,
            "base_drop_pp": (drop_pm - win["cliff_extra"]) / 10.0,
            "extra_pp": win["cliff_extra"] / 10.0,
            "mult": win["mult"], "pen": win["pen"], "bo": win["bo"],
            "reason": worst["advice"], "fix": worst["fix"],
        })
    return cliffs


# ---------------------------------------------------------------------------
# 主入口
# ---------------------------------------------------------------------------
def analyze(text: str, platform_key: str = "kuaishou") -> dict[str, Any]:
    src = text or ""
    plat = R.platform_map().get(platform_key) or R.PLATFORMS[0]
    base = R.build_baseline(plat["anchors"])

    segs = split_segments(src)
    windows = build_windows(src, segs)
    negs = detect_negatives(src, windows)
    poss = detect_positives(src, windows, segs)
    sim = simulate(windows, base)
    curve = sim["curve"]
    cliffs = locate_cliffs(windows, sim["drops"])

    pen_total = sum(h["weight"] for h in negs)
    bo_total = sum(h["weight"] for h in poss)
    net = sum(w["bo"] - w["pen"] for w in windows)
    hook = _clamp(R.SCORE["base"] + (net * R.SCORE["k_num"]) // R.SCORE["k_den"], 0, 100)

    r3, r8, r15, r30 = curve[3], curve[8], curve[15], curve[30]
    b3 = base[3] if base[3] else 1
    idx = min(R.SCORE["idx_cap"], r3 * 100 // b3)
    adj = (idx - R.SCORE["idx_ref"]) * R.SCORE["adj_num"] // R.SCORE["adj_den"]
    quality = _clamp(hook + adj, 0, 100)
    label = "high" if quality >= R.SCORE["high_cut"] else "low"

    sum_pm = sum(curve[1:31])
    eff_rate = sum_pm / 30000.0
    imp = 100000
    eff_vv = (imp * sum_pm) / 30000.0
    rev = eff_vv * plat["rev_per_1k"] / 1000.0
    ad_rev = eff_vv * plat["cpm"] / 1000.0
    real_segs = [s for s in segs if s["chars"] > 0]
    total_cs = (real_segs[-1]["start_cs"] + real_segs[-1]["dur_cs"]) if real_segs else 0

    marks: list[dict[str, Any]] = []
    for h in negs:
        for s, e in h["spans"]:
            marks.append({"s": s, "e": e, "kind": "neg", "code": h["code"], "label": h["label"]})
    for h in poss:
        for s, e in h["spans"]:
            marks.append({"s": s, "e": e, "kind": "pos", "code": h["code"], "label": h["label"]})
    marks.sort(key=lambda m: (m["s"], -m["e"], m["kind"]))

    return {
        "text": src,
        "text_len": len(src),
        "platform": {"key": plat["key"], "label": plat["label"], "short": plat["short"],
                     "note": plat["note"], "rev_per_1k": plat["rev_per_1k"], "cpm": plat["cpm"]},
        "segments": [{"s": s["s"], "e": s["e"], "chars": s["chars"], "dur_cs": s["dur_cs"],
                      "start_cs": s["start_cs"], "window": s["window"]} for s in segs],
        "windows": [_win_public(w) for w in windows],
        "negatives": negs,
        "positives": poss,
        "marks": marks,
        "baseline_pm": base,
        "retention_pm": curve,
        "retention": [v / 1000.0 for v in curve],
        "cliffs": cliffs,
        "metrics": {
            "retention_3s": r3 / 1000.0, "retention_8s": r8 / 1000.0,
            "retention_15s": r15 / 1000.0, "completion_30s": r30 / 1000.0,
            "baseline_3s": base[3] / 1000.0, "baseline_15s": base[15] / 1000.0,
            "baseline_30s": base[30] / 1000.0,
            "avg_watch_sec": sum_pm / 1000.0, "eff_vv_rate": eff_rate,
            "sum_pm": sum_pm, "sentences": len(real_segs),
            "duration_sec": total_cs / 100.0,
        },
        "scores": {
            "hook": hook, "retention_index": idx, "quality": quality, "label": label,
            "pen_total": pen_total, "bo_total": bo_total, "net": net,
        },
        "revenue": {
            "impressions": imp, "eff_vv": eff_vv, "rev": rev, "ad_rev": ad_rev,
            "rev_per_1k": plat["rev_per_1k"], "cpm": plat["cpm"],
        },
        "summary": summary_text(label, quality, cliffs, plat["short"]),
    }


def _win_public(win: dict[str, Any]) -> dict[str, Any]:
    return {
        "key": win["key"], "label": win["label"], "short": win["short"],
        "t0": win["t0"], "t1": win["t1"], "cliff_sec": win["cliff_sec"],
        "goal": win["goal"], "text": win["text"],
        "abs_start": win["abs_start"], "abs_end": win["abs_end"],
        "segs": win["segs"], "dur_cs": win["dur_cs"],
        "negatives": win["negatives"], "positives": win["positives"],
        "pen": win["pen"], "bo": win["bo"], "mult": win["mult"],
        "cliff_extra": win["cliff_extra"],
    }


def _clamp(v: int, lo: int, hi: int) -> int:
    return lo if v < lo else (hi if v > hi else v)


def summary_text(label: str, quality: int, cliffs: list[dict[str, Any]], plat: str) -> str:
    if not cliffs:
        head = "未命中 6 类流失信号"
    else:
        worst = cliffs[0]
        for c in cliffs:
            if c["weight"] > worst["weight"]:
                worst = c
        head = "最重的一次断崖在 %.1fs（%s：%s），单秒掉 %.1fpp" % (
            worst["t"] * 1.0, worst["code"], worst["label"], worst["drop_pp"])
    verdict = "高留存" if label == "high" else "低留存"
    return "%s 综合 %d 分（%s口径）。%s。" % (verdict, quality, plat, head)


def rule_catalog() -> dict[str, Any]:
    """给前端「规则说明」抽屉：只给可读信息，不暴露仿真内部实现。"""
    return {
        "negatives": [{"code": r["code"], "label": r["label"], "weight": r["weight"],
                       "scope": r["scope"], "advice": r["advice"], "fix": r["fix"],
                       "token_count": len(r["tokens"])} for r in R.NEGATIVES],
        "positives": [{"code": r["code"], "label": r["label"], "weight": r["weight"],
                       "scope": r["scope"], "advice": r["advice"],
                       "token_count": len(r["tokens"])} for r in R.POSITIVES],
        "windows": [{"key": w["key"], "label": w["label"], "goal": w["goal"]}
                    for w in R.WINDOWS],
        "sim": dict(R.SIM),
        "score": dict(R.SCORE),
    }
