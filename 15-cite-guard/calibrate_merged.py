"""在「gold + holdout」合并集上做阈值校准，避免只在同构集上调参导致过拟合。

核心观察：gold 的问题文本是按法条 key_terms 措辞写的，分数被抬高；
holdout 是真实口语问法，分数偏低。只用 gold 校准会误伤真实提问。
所以校准集必须包含真实问法。
"""
from __future__ import annotations

import json
import pathlib

from citeguard.corpus import get_corpus
from citeguard.extract import extract
from citeguard.relevance import relevance

DATA = pathlib.Path(__file__).parent / "data"


def collect() -> list[dict]:
    c = get_corpus()
    rows = []
    for fn in ("gold.json", "holdout.json"):
        p = DATA / fn
        if not p.exists():
            continue
        for s in json.loads(p.read_text(encoding="utf-8"))["samples"]:
            if s["label"] not in ("OK", "MISQUOTED"):
                continue
            ex = extract(s["answer"])
            if not ex.citations:
                continue
            ct = ex.citations[0]
            law, st = c.law_status(ct.law_text)
            if st != "indexed":
                continue
            art = c.article(law, ct.article_no)
            if not art:
                continue
            rows.append({
                "set": fn.replace(".json", ""),
                "label": s["label"],
                "score": relevance(s["question"], art["text"], art.get("key_terms") or []),
            })
    return rows


def sweep(rows, lo=0.15, hi=0.85, step=0.025):
    out = []
    t = lo
    while t <= hi + 1e-9:
        tp = fp = tn = fn = 0
        for r in rows:
            bad = r["score"] < t
            if r["label"] == "MISQUOTED":
                tp += bad
                fn += not bad
            else:
                fp += bad
                tn += not bad
        prec = tp / (tp + fp) if tp + fp else 1.0
        rec = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
        out.append({"t": round(t, 3), "prec": round(prec, 4), "rec": round(rec, 4),
                    "f1": round(f1, 4), "tp": tp, "fp": fp, "fn": fn})
        t += step
    return out


def main():
    rows = collect()
    for name in ("gold", "holdout", "ALL"):
        sub = rows if name == "ALL" else [r for r in rows if r["set"] == name]
        ok = sorted(r["score"] for r in sub if r["label"] == "OK")
        bad = sorted((r["score"] for r in sub if r["label"] == "MISQUOTED"), reverse=True)
        print(f"\n=== {name}｜OK {len(ok)}｜MIS {len(bad)}")
        if ok:
            print(f"  OK  min={ok[0]:.3f} p25={ok[len(ok)//4]:.3f} median={ok[len(ok)//2]:.3f}")
        if bad:
            print(f"  MIS max={bad[0]:.3f} p75={bad[len(bad)//4]:.3f} median={bad[len(bad)//2]:.3f}")
        if ok and bad:
            print(f"  重叠区：MIS max {bad[0]:.3f} vs OK min {ok[0]:.3f} → 间隔 {ok[0]-bad[0]:.3f}")

    table = sweep(rows)
    print("\n threshold   P      R      F1   tp  fp  fn")
    for r in table:
        if r["t"] % 0.05 < 0.026:
            print(f"   {r['t']:.2f}   {r['prec']:.3f}  {r['rec']:.3f}  {r['f1']:.3f}"
                  f"  {r['tp']:3d} {r['fp']:3d} {r['fn']:3d}")

    # 在 F1 不低于最优值 0.02 的阈值里，选误报最少的
    best_f1 = max(r["f1"] for r in table)
    cands = [r for r in table if r["f1"] >= best_f1 - 0.02]
    pick = min(cands, key=lambda r: (r["fp"], -r["f1"]))
    print(f"\n推荐阈值 {pick['t']:.3f}｜P={pick['prec']:.3f} R={pick['rec']:.3f} "
          f"F1={pick['f1']:.3f}｜FP={pick['fp']} FN={pick['fn']}")
    print(f"(F1 最优 {best_f1:.3f}，在误差 0.02 内优先压误报)")

    (DATA / "calibration_merged.json").write_text(json.dumps(
        {"rows": len(rows), "recommended": pick, "sweep": table},
        ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
