#!/usr/bin/env python
"""法条检索对比：同一句话，三种检索方式各召回什么。

用法：
    python cli.py --query "公司无缘无故把我开了，能赔多少"
    python cli.py --query "违法解除劳动合同的赔偿金标准"
    python cli.py --gold            # 跑 gold set 里的全部问题
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from rag.index import (                      # noqa: E402
    BM25, BM25Retriever, HybridRetriever, NoRetrieval, expand, load_articles,
)

W = 78


def show(label: str, hits, relevant: set[str] | None = None) -> None:
    print(f"\n {label}")
    if not hits:
        print("   （无结果）")
        return
    for i, (a, s) in enumerate(hits[:5], 1):
        mark = ""
        if relevant is not None:
            mark = " ✓" if a.key in relevant else ""
        print(f"   {i}. 《{a.short}》{a.label}{mark}　{a.text[:42]}…")
        if relevant is not None:
            print(f"      分数 {s:.2f}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="法条检索对比")
    ap.add_argument("--query", help="检索问题")
    ap.add_argument("--gold", action="store_true", help="跑全部 gold 问题")
    ap.add_argument("--limit", type=int, default=3, help="gold 模式显示前 N 条")
    args = ap.parse_args(argv)

    arts = load_articles()
    idx = BM25(arts)
    plain = BM25Retriever(idx)
    hybrid = HybridRetriever(idx)
    none = NoRetrieval(arts)

    if args.gold:
        gold = json.loads((ROOT / "data" / "gold.json").read_text(encoding="utf-8"))
        for g in gold[:args.limit]:
            print("═" * W)
            print(f" {g['id']}")
            print(f" 法律术语：{g['formal']}")
            print(f" 大白话：  {g['colloquial']}")
            print(f" 应命中：  {', '.join(g['relevant'])}")
            rel = set(g["relevant"])
            show("无检索（字面匹配）", none.search(g["colloquial"]), rel)
            show("BM25 · 用法律术语问", plain.search(g["formal"]), rel)
            show("BM25 · 用大白话问", plain.search(g["colloquial"]), rel)
            show("BM25+同义词 · 用大白话问", hybrid.search(g["colloquial"]), rel)
        return 0

    if not args.query:
        ap.print_help()
        return 1

    print("═" * W)
    print(f" 查询：{args.query}")
    print(f" 同义词扩展后：{expand(args.query)}")
    print("═" * W)
    show("无检索（字面匹配）", none.search(args.query))
    show("BM25", plain.search(args.query))
    show("BM25 + 同义词扩展", hybrid.search(args.query))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
