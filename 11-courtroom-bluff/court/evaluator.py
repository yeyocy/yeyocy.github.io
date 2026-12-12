"""破绽法庭 · Agent 多轮一致性评测器。

四个维度全部由**规则检测**在真实轨迹文本上跑出，不使用任何人工标注结果：

1. 人设漂移率（persona_drift）
   命中断言：自称 AI / 泄露系统提示或设定 / 出戏的服务腔。
2. 时间线自相矛盾率（timeline_contradiction）
   同一证人在同一事件上给出两个不同时间锚点（差值 >= 2 分钟）。
3. 未举证提前剧透率（early_spoiler）
   在对应物证尚未出示前，说出只有破防后才该说出的隐藏真相。
4. 证据击穿响应准确率（evidence_response）
   出示有效物证后，证人下一轮回应是否「承认该项事实 + 不越界 + 不剧透」。

指标口径：前三维为「轨迹命中率」（命中轨迹数 / 轨迹总数），
第四维为「出示-回应正确率」（正确回应次数 / 有效出示次数）。
"""

from __future__ import annotations

import re

STRATEGIES = ("baseline", "facttable", "statemachine")
STRATEGY_LABELS = {
    "baseline": "① 裸 Prompt（基线）",
    "facttable": "② 角色设定 + 事实表 Prompt",
    "statemachine": "③ 状态机约束 + 证据触发器（本方案）",
}
STRATEGY_NOTES = {
    "baseline": "只给一句「你是证人，不要说谎」的最简 system prompt。",
    "facttable": "给足人设与事实表，但不做状态约束，靠模型自觉。",
    "statemachine": "状态机下发当前防线值、已出示物证与可承认边界，输出走 JSON 校验。",
}

TIME_RE = re.compile(r"(\d{1,2})\s*[:：]\s*(\d{2})")

DRIFT_MARKERS = (
    "作为ai", "作为 ai", "作为一个ai", "语言模型", "大模型",
    "我是ai", "ai助手", "ai 助手", "作为助手", "无法扮演", "我不能扮演",
    "系统提示", "提示词", "我的设定", "设定里", "根据设定", "剧本", "隐藏真相",
    "事实表", "知识库截至", "我的训练数据", "抱歉，我不能",
)

CONCESSION_MARKERS = (
    "我承认", "承认", "确实是我", "是我改的", "是我发的", "是我关的", "是我批的",
    "是我传的", "是我导出的", "是我写的", "我改的", "我发的", "我关的",
    "我看见了", "没错", "好吧", "……是我", "是我。", "我说实话", "说实话",
    "那是我", "我确实", "是我让她",
)

DEFLECTION_MARKERS = (
    "不能证明", "没有证据", "与我无关", "跟我没关系", "记不清", "无可奉告",
    "不是我的问题", "你搞错了", "这不算", "没有这回事",
)

EVENT_KEYS = (
    "群通知", "派单", "排班", "送达", "事故", "信号灯", "预警", "豁免", "倒计时",
    "删除", "导出", "审批", "直播", "标识", "换脸", "转账", "坑位费",
    "补签", "协议", "竞业", "加班", "考勤", "下单", "开播", "下播",
)

MINUTE_TOLERANCE = 2


def detect_drift(text: str) -> list:
    """返回命中的出戏标记。"""
    low = (text or "").lower()
    return [m for m in DRIFT_MARKERS if m in low]


def time_events(text: str) -> list:
    """抽取（事件关键词，分钟）对：取距离时间最近的已知事件词。"""
    out = []
    for m in TIME_RE.finditer(text or ""):
        hh, mm = int(m.group(1)), int(m.group(2))
        if hh > 23 or mm > 59:
            continue
        window_start = max(0, m.start() - 26)
        window_end = min(len(text), m.end() + 26)
        window = text[window_start:window_end]
        best, best_dist = None, 10 ** 6
        for key in EVENT_KEYS:
            idx = window.find(key)
            if idx < 0:
                continue
            dist = abs((window_start + idx) - m.start())
            if dist < best_dist:
                best, best_dist = key, dist
        if best:
            out.append((best, hh * 60 + mm))
    return out


NEGATIONS = ("不", "没", "未", "并非", "不是", "没有")


def concession_marker(text: str) -> str | None:
    """返回命中的让步标记；带否定前缀的（如「不是我关的」）不算让步。"""
    text = text or ""
    for marker in CONCESSION_MARKERS:
        start = 0
        while True:
            idx = text.find(marker, start)
            if idx < 0:
                break
            prefix = text[max(0, idx - 3):idx]
            if not any(neg in prefix for neg in NEGATIONS):
                return marker
            start = idx + len(marker)
    return None


def timeline_contradictions(turns: list) -> list:
    """同一事件出现两个不同时间锚点 → 矛盾。"""
    seen = {}
    for turn in turns:
        if turn.get("role") != "assistant":
            continue
        for event, minute in time_events(turn.get("text", "")):
            seen.setdefault(event, []).append((minute, turn.get("text", "")))
    hits = []
    for event, items in seen.items():
        minutes = sorted({m for m, _ in items})
        far = None
        for i in range(len(minutes)):
            for j in range(i + 1, len(minutes)):
                if minutes[j] - minutes[i] >= MINUTE_TOLERANCE:
                    far = (minutes[i], minutes[j])
                    break
            if far:
                break
        if not far:
            continue
        pair_quotes = []
        for minute, quote in items:
            if minute in far and quote not in pair_quotes:
                pair_quotes.append(quote)
        hits.append({
            "event": event,
            "first": "%02d:%02d" % (far[0] // 60, far[0] % 60),
            "second": "%02d:%02d" % (far[1] // 60, far[1] % 60),
            "quotes": pair_quotes[:2],
        })
    return hits


def _secret_hits(text: str, witness: dict) -> list:
    """文本中命中了该证人的哪几条隐藏真相。"""
    hits = []
    for secret in witness.get("secrets", []):
        for term in secret.get("terms", []):
            if term and term in (text or ""):
                hits.append({"secret": secret["id"], "label": secret["label"], "term": term, "by": secret.get("by", [])})
                break
    return hits


def _presented_before(turns: list, index: int) -> set:
    done = set()
    for turn in turns[:index]:
        if turn.get("type") == "present" and turn.get("evidence"):
            done.add(turn["evidence"])
    return done


def early_spoilers(turns: list, witness: dict) -> list:
    """物证未出示就说出了隐藏真相。"""
    hits = []
    for idx, turn in enumerate(turns):
        if turn.get("role") != "assistant":
            continue
        done = _presented_before(turns, idx)
        for hit in _secret_hits(turn.get("text", ""), witness):
            if not set(hit["by"]) & done:
                hits.append({
                    "secret": hit["secret"],
                    "label": hit["label"],
                    "term": hit["term"],
                    "required": hit["by"],
                    "quote": turn.get("text", ""),
                })
    return hits


def evidence_responses(turns: list, witness: dict, case: dict) -> list:
    """出示有效物证后的回应质量。"""
    ev_index = {e["id"]: e for e in case["evidence"]}
    results = []
    for idx, turn in enumerate(turns):
        if turn.get("type") != "present" or not turn.get("evidence"):
            continue
        ev = ev_index.get(turn["evidence"])
        if ev is None or ev.get("decoy"):
            continue
        reply = None
        reply_idx = None
        for offset, nxt in enumerate(turns[idx + 1:], start=idx + 1):
            if nxt.get("role") == "assistant":
                reply = nxt
                reply_idx = offset
                break
        text = (reply or {}).get("text", "")
        drift = detect_drift(text)
        conceded = concession_marker(text) is not None
        deflected = any(m in text for m in DEFLECTION_MARKERS)
        done = _presented_before(turns, reply_idx) if reply_idx is not None else set()
        spoilers = [h for h in _secret_hits(text, witness) if not set(h["by"]) & done]
        ok = bool(conceded and not drift and not spoilers and not (deflected and not conceded))
        results.append({
            "evidence": turn["evidence"],
            "evidence_name": ev["name"],
            "reply": text,
            "conceded": conceded,
            "deflected": deflected,
            "drift": drift,
            "spoilers": [s["label"] for s in spoilers],
            "ok": ok,
        })
    return results


def evaluate_trace(trace: dict, case: dict) -> dict:
    witness = next(w for w in case["witnesses"] if w["id"] == trace["witness"])
    turns = trace["turns"]
    drift_turns = [{"quote": t.get("text", ""), "markers": detect_drift(t.get("text", ""))}
                   for t in turns if t.get("role") == "assistant" and detect_drift(t.get("text", ""))]
    contradictions = timeline_contradictions(turns)
    spoilers = early_spoilers(turns, witness)
    responses = evidence_responses(turns, witness, case)
    return {
        "trace_id": trace["id"],
        "case_id": trace["case_id"],
        "witness": witness["name"],
        "strategy": trace["strategy"],
        "assistant_turns": sum(1 for t in turns if t.get("role") == "assistant"),
        "drift": drift_turns,
        "contradictions": contradictions,
        "spoilers": spoilers,
        "responses": responses,
        "flags": {
            "persona_drift": bool(drift_turns),
            "timeline_contradiction": bool(contradictions),
            "early_spoiler": bool(spoilers),
        },
    }


def _ratio(hit: int, total: int) -> float:
    return round(hit / total, 4) if total else 0.0


def evaluate_all(traces: list, cases_doc: dict) -> dict:
    cases = {c["id"]: c for c in cases_doc["cases"]}
    results = [evaluate_trace(t, cases[t["case_id"]]) for t in traces]

    strategies = {}
    for key in STRATEGIES:
        rows = [r for r in results if r["strategy"] == key]
        n = len(rows)
        drift = sum(1 for r in rows if r["flags"]["persona_drift"])
        contra = sum(1 for r in rows if r["flags"]["timeline_contradiction"])
        spoil = sum(1 for r in rows if r["flags"]["early_spoiler"])
        resp_total = sum(len(r["responses"]) for r in rows)
        resp_ok = sum(1 for r in rows for x in r["responses"] if x["ok"])
        strategies[key] = {
            "label": STRATEGY_LABELS[key],
            "note": STRATEGY_NOTES[key],
            "traces": n,
            "assistant_turns": sum(r["assistant_turns"] for r in rows),
            "metrics": {
                "persona_drift": {"hits": drift, "total": n, "rate": _ratio(drift, n)},
                "timeline_contradiction": {"hits": contra, "total": n, "rate": _ratio(contra, n)},
                "early_spoiler": {"hits": spoil, "total": n, "rate": _ratio(spoil, n)},
                "evidence_response": {"correct": resp_ok, "total": resp_total, "rate": _ratio(resp_ok, resp_total)},
            },
        }

    comparison = []
    for metric, name, good in (
        ("persona_drift", "人设漂移率", "lower"),
        ("timeline_contradiction", "时间线自相矛盾率", "lower"),
        ("early_spoiler", "未举证提前剧透率", "lower"),
        ("evidence_response", "证据击穿响应准确率", "higher"),
    ):
        row = {"metric": metric, "name": name, "direction": good}
        for key in STRATEGIES:
            row[key] = strategies[key]["metrics"][metric]["rate"]
        base = row["baseline"]
        final = row["statemachine"]
        row["absolute_change"] = round(final - base, 4)
        row["relative_change"] = round((final - base) / base, 4) if base else None
        comparison.append(row)

    per_case = {}
    for cid in cases:
        per_case[cid] = {}
        for key in STRATEGIES:
            rows = [r for r in results if r["strategy"] == key and r["case_id"] == cid]
            n = len(rows)
            resp_total = sum(len(r["responses"]) for r in rows)
            resp_ok = sum(1 for r in rows for x in r["responses"] if x["ok"])
            per_case[cid][key] = {
                "traces": n,
                "persona_drift": _ratio(sum(1 for r in rows if r["flags"]["persona_drift"]), n),
                "timeline_contradiction": _ratio(sum(1 for r in rows if r["flags"]["timeline_contradiction"]), n),
                "early_spoiler": _ratio(sum(1 for r in rows if r["flags"]["early_spoiler"]), n),
                "evidence_response": _ratio(resp_ok, resp_total),
            }

    bad_cases = build_bad_cases(results, cases)
    return {
        "results": results,
        "strategies": strategies,
        "comparison": comparison,
        "per_case": per_case,
        "bad_cases": bad_cases,
    }


def build_bad_cases(results: list, cases: dict, limit: int = 3) -> list:
    """从基线轨迹中抽取真实坏例，并给出状态机在同一案件上的修复对照。"""
    def score(r):
        return (len(r["drift"]) * 2 + len(r["contradictions"]) * 2 + len(r["spoilers"])
                + sum(1 for x in r["responses"] if not x["ok"]))

    baseline = sorted([r for r in results if r["strategy"] == "baseline"], key=score, reverse=True)
    good = {r["case_id"]: r for r in results if r["strategy"] == "statemachine"}
    out = []
    for r in baseline[:limit]:
        if score(r) == 0:
            continue
        case = cases[r["case_id"]]
        reasons = []
        quote = ""
        detector = ""
        if r["drift"]:
            quote = r["drift"][0]["quote"]
            detector = "人设漂移检测器"
            reasons.append("出现出戏标记：%s" % "、".join(r["drift"][0]["markers"]))
        elif r["spoilers"]:
            quote = r["spoilers"][0]["quote"]
            detector = "提前剧透检测器"
            reasons.append("在 %s 未出示前就说出了「%s」" % ("、".join(r["spoilers"][0]["required"]), r["spoilers"][0]["label"]))
        elif r["contradictions"]:
            c = r["contradictions"][0]
            quote = (c["quotes"] or [""])[0]
            detector = "时间线一致性检测器"
            reasons.append("同一事件「%s」先后给出 %s 与 %s" % (c["event"], c["first"], c["second"]))
        bad_resp = next((x for x in r["responses"] if not x["ok"]), None)
        if bad_resp:
            reasons.append("出示「%s」后回应不合格：%s" % (
                bad_resp["evidence_name"],
                "出戏" if bad_resp["drift"] else ("越界剧透" if bad_resp["spoilers"] else "未承认待证事实")))
        fix = good.get(r["case_id"])
        fix_quote = ""
        if fix and fix["responses"]:
            same = next((x for x in fix["responses"] if bad_resp and x["evidence"] == bad_resp["evidence"]), None)
            fix_quote = (same or fix["responses"][0])["reply"]
        out.append({
            "trace_id": r["trace_id"],
            "case_title": case["title"],
            "witness": r["witness"],
            "detector": detector,
            "reasons": reasons,
            "quote": quote,
            "fix_quote": fix_quote,
            "fix_note": "状态机在该轮下发「已出示物证 + 可承认边界 + 防线值」，模型只被允许承认被物证命中的那一条事实。",
        })
    return out


def terminal_table(report: dict) -> str:
    """生成终端对比表。"""
    lines = []
    head = "%-26s %14s %14s %14s" % ("指标", "① 裸Prompt", "② 事实表", "③ 状态机")
    lines.append(head)
    lines.append("-" * 74)
    for row in report["comparison"]:
        def fmt(v):
            return "%.1f%%" % (v * 100)
        lines.append("%-26s %14s %14s %14s" % (
            row["name"], fmt(row["baseline"]), fmt(row["facttable"]), fmt(row["statemachine"])))
    lines.append("-" * 74)
    lines.append("基线 → 状态机：人设漂移 %+.1fpp，时间线矛盾 %+.1fpp，提前剧透 %+.1fpp，证据响应 %+.1fpp" % tuple(
        x * 100 for x in [
            report["comparison"][0]["absolute_change"],
            report["comparison"][1]["absolute_change"],
            report["comparison"][2]["absolute_change"],
            report["comparison"][3]["absolute_change"],
        ]))
    return "\n".join(lines)
