"""检索评测：Recall@1 / Recall@5 / MRR + 漏检分析。

口径说明（和「命中率」区分开）：
    Recall@k = top-k 覆盖了多少比例的应引条文（全不全）
    Hit@k    = top-k 里有没有至少一条（能不能用）
    MRR      = 第一条命中的排名倒数（排得准不准）

三个都报，是因为单看一个会骗人：
    只报 Hit@5 会掩盖「排第五才中，用户根本不会看」
    只报 MRR 会掩盖「根本没检索到」

用法：
    python -m rag.eval
    python -m rag.eval --misses
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .retriever import Retriever, load_articles

DATA = Path(__file__).resolve().parent.parent / "data"
GOLD = DATA / "rag_gold.json"

KIND_CN = {"formal": "法律术语", "colloquial": "口语化", "hard": "难例"}
ACCEPT = 0.70


def load_gold() -> list[dict]:
    return json.loads(GOLD.read_text(encoding="utf-8"))


def score(retriever: Retriever, gold: list[dict], ks=(1, 5)) -> dict:
    n = len(gold)
    recall = {k: 0.0 for k in ks}
    hit = {k: 0 for k in ks}
    rr = 0.0
    misses: list[dict] = []

    for g in gold:
        rel = set(g["relevant"])
        results = retriever.search(g["query"], top_k=max(ks))
        keys = [a.key for a, _ in results]

        first = next((i for i, k in enumerate(keys, 1) if k in rel), None)
        if first:
            rr += 1.0 / first
        else:
            misses.append({"id": g["id"], "kind": g["kind"], "query": g["query"],
                           "expect": sorted(rel), "got": keys[:3]})

        for k in ks:
            top = set(keys[:k])
            if top & rel:
                hit[k] += 1
            recall[k] += len(top & rel) / len(rel)

    return {
        "n": n,
        "recall": {k: recall[k] / n for k in ks},
        "hit": {k: hit[k] / n for k in ks},
        "mrr": rr / n,
        "misses": misses,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="04 法条检索评测")
    ap.add_argument("--misses", action="store_true", help="打印漏检明细")
    ap.add_argument("--top-k", type=int, default=5)
    args = ap.parse_args(argv)

    arts = load_articles()
    r = Retriever(arts)
    gold = load_gold()

    W = 74
    print("═" * W)
    print(f" 04 法条检索评测　语料 {len(r)} 条　标注 {len(gold)} 条")
    print("═" * W)
    print(f" {'子集':<12}{'条数':>5}{'Recall@1':>11}{'Recall@5':>11}{'MRR':>9}")
    print(" " + "─" * (W - 2))

    overall = score(r, gold)
    for kind in ("formal", "colloquial", "hard"):
        subset = [g for g in gold if g["kind"] == kind]
        if not subset:
            continue
        s = score(r, subset)
        print(f" {KIND_CN[kind]:<12}{len(subset):>5}"
              f"{s['recall'][1]*100:>10.1f}%{s['recall'][5]*100:>10.1f}%"
              f"{s['mrr']:>9.3f}")

    print(" " + "─" * (W - 2))
    print(f" {'合计':<12}{len(gold):>5}"
          f"{overall['recall'][1]*100:>10.1f}%{overall['recall'][5]*100:>10.1f}%"
          f"{overall['mrr']:>9.3f}")

    # 验收
    r1, r5 = overall["recall"][1], overall["recall"][5]
    print()
    print(f" 验收线 {ACCEPT*100:.0f}%（按 Recall@5）　实际 {r5*100:.1f}%　"
          f"{'✓ 通过' if r5 >= ACCEPT else '✗ 未达标'}")
    if r5 < ACCEPT:
        print(" 未达标不粉饰：下面的漏检明细说明它漏在哪、为什么漏。")

    if overall["misses"]:
        print()
        print(f" ── 完全没检索到的 {len(overall['misses'])} 条 " + "─" * 40)
        for m in overall["misses"]:
            print(f"  {m['id']} [{KIND_CN[m['kind']]}] {m['query']}")
            print(f"      应命中：{', '.join(m['expect'])}")
            print(f"      实际：  {', '.join(m['got']) or '（无结果）'}")

    if args.misses:
        print()
        print(" ── 逐条明细 " + "─" * 60)
        for g in gold:
            rel = set(g["relevant"])
            keys = [a.key for a, _ in r.search(g["query"], top_k=5)]
            inter = [k for k in keys if k in rel]
            mark = "✓" if inter else "✗"
            rank = next((i for i, k in enumerate(keys, 1) if k in rel), 0)
            print(f"  {mark} {g['id']} [{KIND_CN[g['kind']]}] 首位命中@{rank or '-'}　"
                  f"覆盖 {len(inter)}/{len(rel)}")
            print(f"      {g['query']}")
            print(f"      应 {sorted(rel)}")
            print(f"      得 {keys}")

    return 0 if r5 >= ACCEPT else 1


if __name__ == "__main__":
    raise SystemExit(main())
