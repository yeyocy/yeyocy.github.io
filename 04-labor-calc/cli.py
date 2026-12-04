#!/usr/bin/env python
"""命令行入口。

用法：
    python cli.py --list
    python cli.py --case dismissed_for_misconduct
    python cli.py --case no_contract_and_overtime --json
    python cli.py --facts facts.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from lc.engine import analyze
from lc.extract import get_extractor
from lc.report import render_text

ROOT = Path(__file__).resolve().parent
CASES = ROOT / "data" / "cases" / "cases.json"


def load_cases() -> list[dict]:
    return json.loads(CASES.read_text(encoding="utf-8"))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="lc", description="劳动争议请求权分析 v0.1")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--case", help="内置案例 id")
    ap.add_argument("--facts", help="事实 JSON 文件路径")
    ap.add_argument("--text", help="自然语言案情，自动抽取事实")
    ap.add_argument("--extractor", default="auto", choices=["auto", "rule", "llm"])
    ap.add_argument("--perspective", default="劳动者", choices=["劳动者", "用人单位"])
    ap.add_argument("--retrieve", action="store_true",
                    help="追加一节「检索到的依据」（BM25 兜底检索）")
    ap.add_argument("--top-k", type=int, default=5, help="检索返回条数")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    cases = load_cases()

    if args.list:
        print(f"共 {len(cases)} 个案例：\n")
        for c in cases:
            print(f"  {c['id']:32s} {c['title']}")
        return 0

    extraction = None
    if args.text:
        ex = get_extractor(args.extractor)
        extraction = ex.extract(args.text)
        facts = dict(extraction.facts)
        facts.setdefault("社平工资", 11761)
    elif args.facts:
        facts = json.loads(Path(args.facts).read_text(encoding="utf-8"))
    elif args.case:
        c = next((x for x in cases if x["id"] == args.case), None)
        if not c:
            print(f"[错误] 未找到案例 {args.case}，用 --list 查看", file=sys.stderr)
            return 2
        facts = c["facts"]
    else:
        ap.print_help()
        return 1

    if extraction and not args.json:
        print("═" * 76)
        print(f" 案情抽取（{extraction.extractor}）")
        print("═" * 76)
        for k, v in extraction.facts.items():
            src = extraction.sources.get(k, "")
            print(f" {k:<18} = {v}　← {src[:36]}")
        if extraction.missing:
            print(f"\n ⚠ 未抽到：{'、'.join(extraction.missing)}　（这些字段缺了会影响结论）")
        print()

    a = analyze(facts, args.perspective)

    if args.json:
        print(json.dumps({
            "total": a.total,
            "potential": a.potential,
            "claims": [
                {"id": c.id, "name": c.name, "status": c.status, "amount": c.amount,
                 "calc": c.calc,
                 "elements": [
                     {"id": e.id, "name": e.name, "status": e.status,
                      "burden": e.burden, "reason": e.reason}
                     for e in c.elements
                 ]}
                for c in a.claims
            ],
            "gaps": [
                {"claim": g.claim, "element": g.element, "burden": g.burden,
                 "evidence": g.evidence}
                for g in a.gaps
            ],
        }, ensure_ascii=False, indent=2))
        return 0

    print(render_text(a))

    if args.retrieve:
        from rag.section import retrieve_and_render

        section = retrieve_and_render(a.claims, facts, top_k=args.top_k)
        if section:
            print(section)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
