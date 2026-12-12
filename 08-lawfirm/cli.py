#!/usr/bin/env python
"""律所办案工作台 CLI。

用法：
    python cli.py --list                    案件台账
    python cli.py --alerts                  全部临期告警
    python cli.py --deadlines C2026-001     单个案件期限表
    python cli.py --doc 仲裁申请书 --case C2026-001
    python cli.py --stats                   案源与收入统计
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from datetime import date
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

sys.path.insert(0, str(Path(__file__).resolve().parent))

from firm import documents, store
from firm.deadlines import LEVEL_CN, alerts, checklist, compute
from firm.models import Case

W = 78


def _w(s: str) -> int:
    return sum(2 if "\u4e00" <= ch <= "\u9fff" else 1 for ch in s)


def _pad(s: str, n: int) -> str:
    return str(s) + " " * max(0, n - _w(str(s)))


def cmd_list(cases: list[Case], today: date) -> None:
    print("═" * W)
    print(f" 案件台账　共 {len(cases)} 件（在办 {sum(1 for c in cases if not c.archived)}）")
    print("═" * W)
    print(f" {_pad('编号', 12)}{_pad('案由', 26)}{_pad('程序', 9)}"
          f"{_pad('阶段', 7)}{_pad('标的额', 13)}最近期限")
    print(" " + "─" * (W - 2))

    for c in cases:
        live = [d for d in compute(c) if d.active(c.stage) and d.ours(c)]
        dls = [d for d in live if d.level(today) in ("overdue", "urgent", "warn")]
        near = ""
        if dls:
            d0 = dls[0]
            n = d0.days_left(today)
            near = f"{d0.name[:10]} {('剩'+str(n)+'天') if n >= 0 else ('逾期'+str(-n)+'天')}"
        elif live:
            near = f"{live[0].name[:10]} {live[0].date.isoformat()}"
        flag = "（已归档）" if c.archived else ""
        print(f" {_pad(c.id, 12)}{_pad(c.title[:22] + flag, 26)}{_pad(c.procedure, 9)}"
              f"{_pad(c.stage, 7)}{_pad(f'{c.amount:,.0f}', 13)}{near}")


def cmd_alerts(cases: list[Case], today: date) -> None:
    rows = alerts(cases, today)
    print("═" * W)
    print(f" 期限告警　{len(rows)} 项（基准日 {today}）")
    print("═" * W)
    if not rows:
        print(" 没有临期或逾期事项。")
        return
    for c, d in rows:
        lv = d.level(today)
        n = d.days_left(today)
        mark = {"overdue": "✗", "urgent": "!", "warn": "·"}[lv]
        tail = f"剩 {n} 天" if n >= 0 else f"已逾期 {-n} 天"
        crit = "【关键·错过不可补救】" if d.critical else ""
        print(f" {mark} [{LEVEL_CN[lv]}] {c.id} {c.title[:18]}")
        print(f"    {d.name}　{d.date.isoformat()}　{tail}{crit}")
        print(f"    {d.basis}")
        print()


def cmd_deadlines(cases: list[Case], key: str, today: date) -> int:
    c = store.find(cases, key)
    if not c:
        print(f"[错误] 未找到案件 {key}", file=sys.stderr)
        return 2
    print(checklist(c, today))
    return 0


def cmd_doc(cases: list[Case], kind: str, key: str) -> int:
    c = store.find(cases, key)
    if not c:
        print(f"[错误] 未找到案件 {key}", file=sys.stderr)
        return 2
    try:
        print(documents.generate(kind, c))
    except ValueError as e:
        print(f"[错误] {e}", file=sys.stderr)
        return 2
    return 0


def cmd_stats(cases: list[Case]) -> None:
    live = [c for c in cases if not c.archived]
    print("═" * W)
    print(f" 统计　在办 {len(live)} 件 / 归档 {len(cases) - len(live)} 件")
    print("═" * W)

    total_amt = sum(c.amount for c in live)
    total_fee = sum(c.fee for c in live)
    print(f" 在办标的额　{total_amt:,.2f} 元")
    print(f" 在办收费　　{total_fee:,.2f} 元")
    print()

    print(" 按案源")
    for k, n in Counter(c.source for c in live).most_common():
        fee = sum(c.fee for c in live if c.source == k)
        print(f"   {_pad(k, 12)}{n:>3} 件　{fee:>12,.2f} 元")
    print()
    print(" 按阶段")
    for k, n in Counter(c.stage for c in live).most_common():
        print(f"   {_pad(k, 12)}{n:>3} 件")
    print()
    print(" 按程序")
    for k, n in Counter(c.procedure for c in live).most_common():
        print(f"   {_pad(k, 12)}{n:>3} 件")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="firm", description="律所办案工作台")
    ap.add_argument("--list", action="store_true", help="案件台账")
    ap.add_argument("--alerts", action="store_true", help="期限告警")
    ap.add_argument("--deadlines", help="某案件的期限表")
    ap.add_argument("--doc", help=f"生成文书：{list(documents.DOC_TYPES)}")
    ap.add_argument("--case", help="案件编号")
    ap.add_argument("--stats", action="store_true", help="统计")
    ap.add_argument("--today", help="基准日期 YYYY-MM-DD（默认今天）")
    args = ap.parse_args(argv)

    cases = store.load()
    if not cases:
        print("[提示] 没有案件数据，先运行 python build/seed.py", file=sys.stderr)
        return 1

    today = date.today()
    if args.today:
        y, m, d = (int(x) for x in args.today.split("-"))
        today = date(y, m, d)

    if args.list:
        cmd_list(cases, today); return 0
    if args.alerts:
        cmd_alerts(cases, today); return 0
    if args.deadlines:
        return cmd_deadlines(cases, args.deadlines, today)
    if args.doc:
        if not args.case:
            print("[错误] --doc 需要配 --case", file=sys.stderr); return 2
        return cmd_doc(cases, args.doc, args.case)
    if args.stats:
        cmd_stats(cases); return 0

    ap.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
