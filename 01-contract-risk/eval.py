#!/usr/bin/env python
"""评测 CLI：对照人工标注集，打印召回率 / 准确率 / 漏检 / 误报。

用法：
    python eval.py
    python eval.py --verbose
"""

from __future__ import annotations

import argparse
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from crr.metrics import compute_metrics
from crr.review import DEFAULT_DATA_DIR


def _width(s: str) -> int:
    return sum(2 if "\u4e00" <= ch <= "\u9fff" else 1 for ch in s)


def _pad(s: str, n: int) -> str:
    return s + " " * max(0, n - _width(s))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="合同风险审查工具 · 评测")
    ap.add_argument("--data-dir", default=str(DEFAULT_DATA_DIR))
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args(argv)

    m = compute_metrics(args.data_dir)

    print("═" * 78)
    print(" 合同风险审查工具 · 评测报告")
    print("═" * 78)
    print(
        f" {_pad('文件', 24)}{_pad('标注', 6)}{_pad('输出', 6)}"
        f"{_pad('命中', 6)}{_pad('漏检', 6)}{_pad('误报', 6)}召回"
    )
    print(" " + "─" * 76)
    for r in m["rows"]:
        rec = "  —  " if r["recall"] is None else f"{r['recall']:5.1f}%"
        print(
            f" {_pad(r['file'], 24)}{_pad(str(r['labeled']), 6)}"
            f"{_pad(str(r['detected']), 6)}{_pad(str(r['hit']), 6)}"
            f"{_pad(str(r['missed']), 6)}{_pad(str(r['false_pos']), 6)}{rec}"
        )
    print(" " + "─" * 76)
    print(
        f" {_pad('合计', 24)}{_pad(str(m['total_labeled']), 6)}"
        f"{_pad(str(m['total_detected']), 6)}{_pad(str(m['total_hit']), 6)}"
        f"{_pad(str(len(m['missed'])), 6)}{_pad(str(len(m['false_pos'])), 6)}"
        f"{m['recall']:5.1f}%"
    )
    print()
    print(f" 召回率  {m['recall']:.1f}%   （命中 / 全部标注风险点）")
    print(f" 准确率  {m['precision']:.1f}%   （命中 / 全部输出风险点）")

    if m["missed"]:
        print()
        print(" ── 漏检清单（应报未报）" + "─" * 54)
        for x in m["missed"]:
            tag = "规则缺口" if x["is_gap"] else x["rule"]
            print(f"  {x['file']}  第{x['clause']}条  [{tag}]")
            print(f"    {x['note']}")

    if m["false_pos"]:
        print()
        print(" ── 误报清单（报了但标注里没有）" + "─" * 44)
        for x in m["false_pos"]:
            print(f"  {x['file']}  第{x['clause']}条  {x['rule']}")

    if args.verbose:
        print()
        print(" ── 说明 " + "─" * 68)
        print("  标注集由本项目作者人工构造，样本规模小，准确率不代表真实合同表现。")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
