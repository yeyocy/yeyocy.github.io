"""评测：用人工标注集检验诊断器的召回与准确率。

标注口径：
- 只标注「明确应该报」的问题，不标「报了也不算错」的边缘项
- 所以：召回率低 = 漏报（严重），准确率低 = 误报（也影响可用性，但轻一些）
- 实际使用中，漏报的代价 > 误报的代价：漏了极限词会被平台下架，误报只是让人多看一眼
"""

import json
import re
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from edd.diagnose import diagnose

HERE = pathlib.Path(__file__).parent
CASES = HERE / "data" / "eval" / "cases.json"

RE_QUOTE = re.compile(r"「(.+?)」")


def issue_key(issue: dict) -> tuple[str, str] | None:
    """把一条 issue 归一成 (kind, key)，用于和标注比对。"""
    kind = issue["kind"]
    title = issue["title"]
    if kind == "compliance":
        m = RE_QUOTE.search(title)
        if m:
            return ("compliance", m.group(1))
        return None
    if kind == "conversion":
        # 「缺少信任要素」→ 缺少信任要素
        if title.startswith("缺少"):
            return ("conversion", title)
        return ("conversion", title)
    return ("seo", title)


def run() -> dict:
    data = json.loads(CASES.read_text(encoding="utf-8"))
    cases = data["cases"]
    tp = fp = fn = 0
    details = []
    for c in cases:
        res = diagnose(c["title"], c["selling_points"], c["detail"], c["category"])
        actual = set()
        for it in res["issues"]:
            k = issue_key(it)
            if k:
                actual.add(k)
        expected = {(e["kind"], e["key"]) for e in c["expected"]}
        hit = expected & actual
        miss = expected - actual
        extra = actual - expected
        tp += len(hit)
        fn += len(miss)
        fp += len(extra)
        details.append({
            "id": c["id"],
            "score": res["score"],
            "hit": sorted([f"{k}:{v}" for k, v in hit]),
            "miss": sorted([f"{k}:{v}" for k, v in miss]),
            "extra": sorted([f"{k}:{v}" for k, v in extra]),
        })

    recall = tp / (tp + fn) if (tp + fn) else 0
    precision = tp / (tp + fp) if (tp + fp) else 0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0
    return {
        "cases": len(cases),
        "tp": tp, "fp": fp, "fn": fn,
        "recall": round(recall, 3),
        "precision": round(precision, 3),
        "f1": round(f1, 3),
        "details": details,
    }


if __name__ == "__main__":
    r = run()
    print(f"样本 {r['cases']} 个 | TP={r['tp']} FP={r['fp']} FN={r['fn']}")
    print(f"召回 {r['recall']:.1%} | 准确 {r['precision']:.1%} | F1 {r['f1']:.1%}\n")
    for d in r["details"]:
        print(f"[{d['id']}] 总分 {d['score']['total']} "
              f"(搜 {d['score']['seo']} / 转 {d['score']['conversion']} / 合 {d['score']['compliance']})")
        if d["miss"]:
            print("   漏报:", "、".join(d["miss"]))
        if d["extra"]:
            print("   误报:", "、".join(d["extra"]))
    print()
