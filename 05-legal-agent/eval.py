#!/usr/bin/env python
"""Agent 评测：任务成功率、步数、追问效率、结论一致性。

为什么 Agent 也要评：
    「它跑起来了」不是结论。要回答的是：
        它能不能办完（成功率）
        办得费不费劲（步数）
        该问的时候问没问、问得准不准（追问数）
        它算出来的数，和直接分析算出来的数是否一致（一致性）

一致性这一项最关键：Agent 多了很多步，如果结果和「不用 Agent」不一样，
那这些步就是白走的，甚至是引入错误的。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "04-labor-calc"))
from lc.engine import analyze          # noqa: E402
from lc.extract import get_extractor   # noqa: E402

from agent.loop import AgentRunner, SimulatedUser   # noqa: E402
from agent.planner import get_planner               # noqa: E402

ROOT = Path(__file__).resolve().parent
CASES = ROOT.parent / "04-labor-calc" / "data" / "cases" / "nl_cases.json"


def _w(s: str) -> int:
    return sum(2 if "\u4e00" <= ch <= "\u9fff" else 1 for ch in s)


def _pad(s: str, n: int) -> str:
    return s + " " * max(0, n - _w(s))


def baseline(query: str) -> float:
    """基线：不用 Agent，直接抽取 + 分析，一次算完。"""
    facts = get_extractor("rule").extract(query).facts
    facts.setdefault("社平工资", 11761)
    return round(analyze(facts).total, 2)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Agent 评测")
    ap.add_argument("--planner", default="scripted", choices=["scripted", "llm", "auto"])
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args(argv)

    cases = json.loads(CASES.read_text(encoding="utf-8"))
    planner = get_planner(args.planner)
    runner = AgentRunner(planner, max_steps=14)

    ok = 0
    total_steps = 0
    total_ask = 0
    mismatch = 0
    rows = []

    for c in cases:
        user = SimulatedUser(c["expect"])
        r = runner.run(c["text"], user)
        base = baseline(c["text"])
        agent_amt = round(r.memory.total_amount(), 2)
        same = abs(agent_amt - base) < 0.01
        success = r.status == "ok"
        ok += success
        total_steps += r.steps
        total_ask += len(user.log)
        mismatch += 0 if same else 1
        rows.append((c["id"], r.status, r.steps, len(user.log), agent_amt, base, same))

    print("═" * 88)
    print(f" Agent 评测　planner: {planner.name}　样例: {len(cases)} 条")
    print("═" * 88)
    print(f" {_pad('案情', 8)}{_pad('状态', 14)}{_pad('步数', 6)}{_pad('追问', 6)}"
          f"{_pad('Agent 合计', 14)}{_pad('基线', 14)}一致")
    print(" " + "─" * 86)
    for cid, st, steps, ask, amt, base, same in rows:
        print(f" {_pad(cid, 8)}{_pad(st, 14)}{_pad(str(steps), 6)}{_pad(str(ask), 6)}"
              f"{_pad(f'{amt:,.2f}', 14)}{_pad(f'{base:,.2f}', 14)}"
              f"{'✓' if same else '✗'}")
    print(" " + "─" * 86)

    n = len(cases)
    print(f"\n 任务成功率　{ok}/{n} = {ok / n * 100:.1f}%")
    print(f" 平均步数　　{total_steps / n:.1f}")
    print(f" 平均追问　　{total_ask / n:.1f} 次")
    print(f" 结论一致性　{n - mismatch}/{n} = {(n - mismatch) / n * 100:.1f}%"
          f"　（Agent 结果与「直接分析」是否一致）")

    if args.verbose:
        print("\n 说明：一致性为 100% 说明 Agent 的多步推理没有引入偏差；"
              "不一致说明某一步的追问或分析改变了结论，需要逐案排查。")

    return 0 if ok == n and mismatch == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
