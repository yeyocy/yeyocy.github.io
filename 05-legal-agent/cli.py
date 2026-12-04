#!/usr/bin/env python
"""命令行入口：跑一个法律案件办理 Agent，看它的完整推理轨迹。

用法：
    python cli.py --text "我2023年3月1日入职，月薪12000，公司没签合同。2026年5月15日说我严重违纪把我辞退了。"
    python cli.py --case nl01                # 用内置案情
    python cli.py --case nl01 --simulate     # 用标注事实模拟用户回答追问
    python cli.py --case nl01 --quiet        # 不打印轨迹，只出报告
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from agent.loop import AgentRunner, InteractiveUser, SimulatedUser, RunResult
from agent.planner import get_planner

ROOT = Path(__file__).resolve().parent
NL_CASES = ROOT.parent / "04-labor-calc" / "data" / "cases" / "nl_cases.json"

W = 78
THICK = "═" * W
LINE = "─" * W


def _fmt_obs(tool: str, data: dict, err: str) -> str:
    if err:
        return f"✗ {err}"
    if tool == "extract_facts":
        return (f"抽出 {len(data.get('extracted', {}))} 项事实"
                + (f"，缺 {len(data.get('missing', []))} 项" if data.get("missing") else ""))
    if tool == "ask_user":
        a = data.get("answer")
        return f"用户回答：{a}" if a else "用户未提供（继续基于现有信息分析）"
    if tool == "analyze_claims":
        cs = data.get("claims", {})
        est = sum(1 for v in cs.values() if v["status"] == "成立")
        pend = sum(1 for v in cs.values() if v["status"] == "待补证")
        return f"分析 {len(cs)} 类请求权：成立 {est}、待补证 {pend}、合计 {data.get('total', 0):,.2f} 元"
    if tool == "calc_claim":
        return f"{data.get('claim')}：{data.get('amount', 0):,.2f} 元　{data.get('formula', '')}"
    if tool == "search_statute":
        hits = data.get("hits", [])
        return f"命中 {len(hits)} 条：" + "；".join(f"《{h['law']}》{h['label']}" for h in hits[:2])
    if tool == "get_statute":
        return f"《{data.get('law')}》{data.get('label')}（{len(data.get('text', ''))} 字）"
    if tool == "check_citations":
        return f"校验 {data.get('citations', 0)} 处引用，高危 {data.get('high', 0)} 处"
    if tool == "write_report":
        return f"报告已生成（{data.get('chars', 0)} 字）"
    return json.dumps(data, ensure_ascii=False)[:60]


def print_trace(r: RunResult, planner_name: str) -> None:
    print(THICK)
    print(f" 法律案件办理 Agent　（planner: {planner_name}）")
    print(THICK)
    print(f" 目标　{r.memory.query[:60]}{'…' if len(r.memory.query) > 60 else ''}")
    print()
    print(" ── 推理轨迹 " + "─" * (W - 12))

    for t in r.memory.turns:
        print()
        print(f" [{t.n}] 💭 {t.thought}")
        if t.action == "done":
            print("      ✅ 任务结束")
            continue
        args = " ".join(f"{k}={v}" for k, v in t.args.items() if k != "question")
        print(f"      ⚙  {t.action}({args[:50]})")
        print(f"      👁 {_fmt_obs(t.observation.tool, t.observation.data, t.observation.error)}")
        if t.state:
            print(f"      📊 {t.state}")

    print()
    print(LINE)
    s = r.memory.summary()
    print(f" 状态 {r.status}　步数 {r.steps}　耗时 {r.ms:.0f} ms")
    print(f" 事实 {s['facts']} 项　成立请求权 {s['established']} 项　"
          f"可主张 {s['total']:,.2f} 元")
    print(LINE)


def _run_team(args) -> int:
    """专员团队模式。"""
    from agent.team import LAWYER_CHAIN, TeamSession

    chain = LAWYER_CHAIN if args.chain == "lawyer" else None
    if args.chain == "lawyer":
        query = args.text or "整理 data/case_demo 的材料"
    else:
        query = args.text or (
            "我在公司干了 3 年 2 个月，月薪 12000，公司一直没签书面合同，"
            "上周说我严重违纪把我辞退了，没给任何补偿。"
        )
    answerer = SimulatedUser({}) if args.simulate else InteractiveUser(silent=args.quiet)

    s = TeamSession(query, chain=chain, answerer=answerer, max_steps_per=args.max_steps)
    status = s.advance()
    r = s.result()

    if not args.quiet:
        W = 74
        print("═" * W)
        print(f" 专员团队　{len(r.handoffs)} 个专员　{len(r.memory.turns)} 步　{r.ms:.0f} ms")
        print("═" * W)
        for h in r.handoffs:
            mark = "✓" if h.ok else "–"
            print(f" {mark} {h.name:<8} {h.steps:>2} 步  {h.ms:>6.0f}ms  {h.deliverable}")
        print()
        print(" ── 轨迹 " + "─" * (W - 8))
        for t in r.memory.turns:
            ok = "✓" if t.observation.ok else "✗"
            print(f" [{t.n:>2}] {t.by:<8} {t.action:<18} {ok} "
                  f"{_fmt_obs(t.observation.tool, t.observation.data, t.observation.error)}")
        print()

    if r.memory.report:
        print(r.memory.report)
    print(f"\n状态 {status}　可主张 {r.memory.total_amount():,.2f} 元")
    return 0 if status == "ok" else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="agent", description="法律案件办理 Agent")
    ap.add_argument("--text", help="自然语言案情")
    ap.add_argument("--case", help="内置案情 id（来自 04 的 nl_cases）")
    ap.add_argument("--planner", default="auto", choices=["auto", "scripted", "llm"])
    ap.add_argument("--simulate", action="store_true", help="用标注事实模拟用户回答")
    ap.add_argument("--quiet", action="store_true", help="不打印轨迹")
    ap.add_argument("--max-steps", type=int, default=12)
    ap.add_argument("--team", action="store_true", help="专员团队模式（多 Agent 协同）")
    ap.add_argument("--chain", default="person", choices=["person", "lawyer"],
                    help="团队流水线：person=当事人 / lawyer=律师（材料起手）")
    args = ap.parse_args(argv)

    if args.team:
        return _run_team(args)

    if args.case:
        cases = json.loads(NL_CASES.read_text(encoding="utf-8"))
        c = next((x for x in cases if x["id"] == args.case), None)
        if not c:
            print(f"[错误] 未找到案情 {args.case}", file=sys.stderr)
            return 2
        query = c["text"]
        answers = c["expect"]
    elif args.text:
        query, answers = args.text, {}
    else:
        ap.print_help()
        return 1

    if args.simulate:
        answerer = SimulatedUser(answers)
    else:
        answerer = InteractiveUser(silent=args.quiet)

    planner = get_planner(args.planner)
    runner = AgentRunner(planner, max_steps=args.max_steps)
    result = runner.run(query, answerer)

    if not args.quiet:
        print_trace(result, planner.name)

    if result.memory.report:
        print()
        print(THICK)
        print(" 交付物：案件研判报告")
        print(THICK)
        print(result.memory.report)

    return 0 if result.status == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
