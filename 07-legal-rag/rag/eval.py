"""检索评测：Hit@k、Recall@k、MRR。

指标口径：
    Hit@k     top-k 里有没有至少一条应适用条文（"能不能用"）
    Recall@k  top-k 覆盖了多少比例的应适用条文（"全不全"）
    MRR       第一条命中的排名倒数（"排得准不准"）

为什么三个都要看：
    只报 Hit@3 会掩盖「排第一的经常是错的」；
    只报 MRR 会掩盖「根本找不到」。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GOLD = ROOT / "data" / "gold.json"


def load_gold() -> list[dict]:
    return json.loads(GOLD.read_text(encoding="utf-8"))


def evaluate(retriever, gold: list[dict], field: str, ks=(1, 3, 5)) -> dict:
    """field = 'formal' 或 'colloquial'"""
    hits = {k: 0 for k in ks}
    recalls = {k: 0.0 for k in ks}
    rr = 0.0
    misses: list[dict] = []

    for g in gold:
        q = g[field]
        relevant = set(g["relevant"])
        results = retriever.search(q, top_k=max(ks))
        keys = [a.key for a, _ in results]

        first = None
        for i, k in enumerate(keys, 1):
            if k in relevant:
                first = i
                break
        if first:
            rr += 1.0 / first
        else:
            misses.append({"id": g["id"], "query": q, "expect": sorted(relevant),
                           "got": keys[:3]})

        for k in ks:
            top = set(keys[:k])
            inter = top & relevant
            if inter:
                hits[k] += 1
            recalls[k] += len(inter) / len(relevant)

    n = len(gold)
    return {
        "n": n,
        "hit": {k: hits[k] / n for k in ks},
        "recall": {k: recalls[k] / n for k in ks},
        "mrr": rr / n,
        "misses": misses,
    }


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(description="法条检索评测")
    ap.add_argument("--show-misses", action="store_true")
    args = ap.parse_args(argv)

    sys.path.insert(0, str(ROOT))
    from rag.index import (
        BM25, BM25Retriever, HybridRetriever, NoRetrieval, load_articles,
    )

    arts = load_articles()
    idx = BM25(arts)
    gold = load_gold()

    retrievers = [
        NoRetrieval(arts),
        BM25Retriever(idx),
        HybridRetriever(idx),
    ]

    W = 78
    print("═" * W)
    print(f" 法条检索评测　语料 {len(arts)} 条　查询 {len(gold)} 条")
    print("═" * W)
    print(f" {'检索方式':<22}{'表述':<8}{'Hit@1':>7}{'Hit@3':>7}{'Hit@5':>7}"
          f"{'R@3':>7}{'MRR':>7}")
    print(" " + "─" * (W - 2))

    all_res = {}
    for r in retrievers:
        for field, label in (("formal", "法律术语"), ("colloquial", "大白话")):
            res = evaluate(r, gold, field)
            all_res[(r.name, field)] = res
            print(f" {r.name:<22}{label:<8}"
                  f"{res['hit'][1]*100:>6.1f}%{res['hit'][3]*100:>6.1f}%"
                  f"{res['hit'][5]*100:>6.1f}%{res['recall'][3]*100:>6.1f}%"
                  f"{res['mrr']:>7.3f}")
        print(" " + "─" * (W - 2))

    # 语义鸿沟
    b_f = all_res[("BM25", "formal")]
    b_c = all_res[("BM25", "colloquial")]
    h_c = all_res[("BM25 + 同义词扩展", "colloquial")]
    gap = (b_f["hit"][3] - b_c["hit"][3]) * 100
    fix = (h_c["hit"][3] - b_c["hit"][3]) * 100

    print()
    print(" 关键结论")
    print(" " + "─" * (W - 2))
    print(f" ① 同一批问题，用法律术语问 vs 用大白话问：")
    print(f"    BM25 的 Hit@3 从 {b_f['hit'][3]*100:.1f}% 掉到 {b_c['hit'][3]*100:.1f}%"
          f"，**语义鸿沟 {gap:.1f} 个百分点**")
    print(f" ② 同义词扩展能救回 {fix:+.1f} 个百分点（{b_c['hit'][3]*100:.1f}% → {h_c['hit'][3]*100:.1f}%）")
    print(f"    但这是靠手工词表，覆盖不了长尾 —— 这就是为什么生产环境要用向量检索")

    if args.show_misses:
        print()
        print(" ── 大白话检索失败案例 " + "─" * 54)
        for m in b_c["misses"][:8]:
            print(f"  {m['id']}  {m['query']}")
            print(f"      应命中：{', '.join(m['expect'])}")
            print(f"      实际：  {', '.join(m['got']) or '（无结果）'}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
