#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""导出「浏览器引擎 ↔ Python 引擎」黄金轨迹，供 index.html#selftest 逐项比对。

    python tools/export_parity.py

产物 web/engine_parity.js：
    window.__ENGINE_PARITY__ = {generated_at, cases:[{case_id, steps:[{kind,arg,witness,expect}]}]}

expect 记录每一步之后的 conviction / 每位证人防线 / 破防状态 / 矛盾数 / 剩余回合。
前端把同一串动作在 JS 引擎里重放，任何一项不等即判 FAIL —— 这样「零后端」版本
和 Python 参考实现在数值上是同一台机器。
"""

from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from court.engine import TrialEngine, load_cases  # noqa: E402

OUT = os.path.join(ROOT, "web", "engine_parity.js")
HEADER = "/* 由 tools/export_parity.py 从 Python 状态机导出，请勿手改 */\n"


def expectation(eng: TrialEngine) -> dict:
    snap = eng.snapshot()
    return {
        "conviction": round(eng.conviction),
        "defense": {wid: st["defense"] for wid, st in snap["witnesses"].items()},
        "broken": {wid: st["broken"] for wid, st in snap["witnesses"].items()},
        "conflicts": len(snap["conflicts"]),
        "turns_left": snap["turns_left"],
        "turns": snap["turn"],
    }


def first_impact(case: dict, wid: str):
    for ev in case["evidence"]:
        if ev.get("decoy"):
            continue
        if any(i["witness"] == wid for i in ev.get("impacts", [])):
            return ev["id"]
    return None


def unrelated(case: dict, wid: str):
    for ev in case["evidence"]:
        if ev.get("decoy"):
            continue
        if not any(i["witness"] == wid for i in ev.get("impacts", [])):
            return ev["id"]
    return None


def top_rule(case: dict, wid: str, skip_slots: bool = False):
    rules = [r for r in case["rules"] if r["witness"] == wid and not r.get("if_presented")]
    if skip_slots:
        rules = [r for r in rules if not r.get("slots")]
    rules.sort(key=lambda r: abs(r.get("delta", 0)), reverse=True)
    return rules[0]["q"] if rules else None


def contradiction_triple(case: dict):
    """找一组必然触发矛盾的（证人, 质询规则, 物证）。"""
    for rule in case["rules"]:
        if not rule.get("slots"):
            continue
        for ev in case["evidence"]:
            if ev.get("decoy") or not any(i["witness"] == rule["witness"] for i in ev.get("impacts", [])):
                continue
            for sa in rule["slots"]:
                for fact in ev.get("facts", []):
                    if sa.get("topic") == fact.get("topic") and sa.get("value") != fact.get("value"):
                        return rule["witness"], rule["q"], ev["id"]
    return None


def build_case(case: dict, meta: dict) -> dict:
    eng = TrialEngine(case, meta)
    steps = []

    def run(kind: str, arg: str, witness=None):
        if kind == "ask":
            eng.ask(arg)
        elif kind == "present":
            eng.present(arg, witness)
        elif kind == "challenge":
            eng.challenge(arg)
        else:
            eng.focus(arg)
        step = {"kind": kind, "arg": arg, "expect": expectation(eng)}
        if witness:
            step["witness"] = witness
        steps.append(step)

    ids = [w["id"] for w in case["witnesses"]]
    triple = contradiction_triple(case)
    w_main = triple[0] if triple else ids[1]
    used = {w_main}

    # 1) 制造并击穿一条矛盾：先问出带槽位的证言，再出示与之互斥的物证
    run("focus", w_main)
    if triple:
        run("ask", triple[1])
        run("present", triple[2])
    else:
        ev = first_impact(case, w_main)
        if ev:
            run("present", ev)

    # 2) 干扰物证惩罚
    decoys = [e["id"] for e in case["evidence"] if e.get("decoy")]
    if decoys:
        run("present", decoys[0])

    # 3) 与当前证人无关的物证
    ev_other = unrelated(case, w_main)
    if ev_other and (not triple or ev_other != triple[2]):
        run("present", ev_other)

    # 4) 就矛盾点当庭追问
    if eng.conflicts:
        run("challenge", eng.conflicts[0]["id"])

    # 5) 依次传唤其余证人并各出示一张物证
    for wid in ids:
        if wid in used:
            continue
        used.add(wid)
        run("focus", wid)
        ev = first_impact(case, wid)
        if ev:
            run("present", ev)
        q = top_rule(case, wid)
        if q and eng.turns_used < eng.turn_limit - 1:
            run("ask", q)

    return {"case_id": case["id"], "steps": steps}


def main() -> int:
    data = load_cases()
    payload = {
        "generated_at": __import__("datetime").datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "cases": [build_case(c, data["meta"]) for c in data["cases"]],
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(HEADER)
        fh.write("window.__ENGINE_PARITY__ = ")
        fh.write(json.dumps(payload, ensure_ascii=False, indent=2))
        fh.write(";\n")
    total = sum(len(c["steps"]) for c in payload["cases"])
    print("已导出 web/engine_parity.js：%d 个案件 / %d 步黄金轨迹" % (len(payload["cases"]), total))
    for c in payload["cases"]:
        print("  %s  %d 步  终局心证 %s  矛盾 %s" % (
            c["case_id"], len(c["steps"]), c["steps"][-1]["expect"]["conviction"], c["steps"][-1]["expect"]["conflicts"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
