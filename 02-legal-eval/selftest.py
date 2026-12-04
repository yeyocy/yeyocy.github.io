#!/usr/bin/env python
"""自测：跑全部样例，核对分数区间与必须命中的问题码。

这是评测器自己的回归测试。没有它，你改了权重或规则之后，
根本不知道评分是否还合理 —— 而"改了不知道有没有变坏"正是评测工具最不该犯的错。

用法：
    python selftest.py
    python selftest.py --verbose
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from lev.score import DEFAULT_DATA, evaluate

SEV = {"high": "高危", "medium": "中危", "low": "提示", "info": "信息"}


def _w(s: str) -> int:
    return sum(2 if "\u4e00" <= ch <= "\u9fff" else 1 for ch in s)


def _pad(s: str, n: int) -> str:
    return s + " " * max(0, n - _w(s))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="法律 AI 评测器 · 自测")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args(argv)

    samples = json.loads(
        (DEFAULT_DATA / "samples" / "samples.json").read_text(encoding="utf-8")
    )

    failures = 0
    print("═" * 78)
    print(" 评测器自测 · 样例回归")
    print("═" * 78)
    print(f" {_pad('样例', 20)}{_pad('预期区间', 14)}{_pad('实际', 8)}"
          f"{_pad('等级', 6)}必须命中　结果")
    print(" " + "─" * 76)

    for s in samples:
        ev = evaluate(s["question"], s["answer"], s.get("persona", "当事人"))
        exp = s["expect"]
        codes = {i.code for i in ev.issues}

        band_ok = exp["min"] <= ev.total <= exp["max"]
        miss = [c for c in exp["must_flag"] if c not in codes]
        ok = band_ok and not miss
        if not ok:
            failures += 1

        band = f"{exp['min']}–{exp['max']}"
        print(
            f" {_pad(s['title'][:18], 20)}{_pad(band, 14)}{_pad(str(ev.total), 8)}"
            f"{_pad(ev.grade, 6)}{_pad(','.join(exp['must_flag']) or '—', 22)}"
            f"{'通过' if ok else '失败'}"
        )

        if args.verbose or not ok:
            for c in ev.issues:
                print(f"     [{SEV[c.severity]}] {c.code}  {c.title}")
            if not band_ok:
                print(f"     ✗ 分数 {ev.total} 不在预期区间 {band}")
            if miss:
                print(f"     ✗ 未命中必需的问题码：{', '.join(miss)}")

    print(" " + "─" * 76)
    total = len(samples)
    print(f" {total - failures}/{total} 通过" + ("" if not failures else f"，{failures} 项失败"))
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
