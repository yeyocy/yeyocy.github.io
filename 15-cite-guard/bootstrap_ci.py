"""Bootstrap 置信区间：小样本上的准确率不能只报点估计。

132 条 gold + 34 条 holdout 都是小样本，91.2% 的 95% 置信区间可能宽到 ±10pp。
不报区间等于误导读者以为精度比实际更高。
"""
from __future__ import annotations

import json
import pathlib
import random

from citeguard.checker import SEVERITY, check

DATA = pathlib.Path(__file__).parent / "data"
random.seed(20261211)


def predict(q: str, a: str) -> str:
    rep = check(a, q)
    if not rep.issues:
        return "OK"
    codes = [i.code for i in rep.issues]
    return max(codes, key=lambda c: SEVERITY.get(c, 0))


def boot(samples: list[dict], n_boot: int = 2000, alpha: float = 0.05) -> dict:
    hits = [1 if predict(s["question"], s["answer"]) == s["label"] else 0 for s in samples]
    n = len(hits)
    point = sum(hits) / n
    stats = []
    for _ in range(n_boot):
        pick = [hits[random.randrange(n)] for _ in range(n)]
        stats.append(sum(pick) / n)
    stats.sort()
    lo = stats[int(n_boot * alpha / 2)]
    hi = stats[int(n_boot * (1 - alpha / 2))]
    return {"n": n, "accuracy": round(point, 4),
            "ci95": [round(lo, 4), round(hi, 4)],
            "ci_width_pp": round((hi - lo) * 100, 1)}


def main():
    out = {}
    for name in ("gold", "holdout"):
        p = DATA / f"{name}.json"
        if not p.exists():
            continue
        samples = json.loads(p.read_text(encoding="utf-8"))["samples"]
        out[name] = boot(samples)

    for k, v in out.items():
        print(f"{k:8s} n={v['n']:3d}  accuracy={v['accuracy']:.1%}  "
              f"95%CI [{v['ci95'][0]:.1%}, {v['ci95'][1]:.1%}]  宽 {v['ci_width_pp']}pp")

    (DATA / "bootstrap.json").write_text(json.dumps(out, ensure_ascii=False, indent=1),
                                         encoding="utf-8")
    print("\n提示：holdout 只有 34 条，区间必然宽。要收窄需扩到 200+ 条手工标注。")


if __name__ == "__main__":
    main()
