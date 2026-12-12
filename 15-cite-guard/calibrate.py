"""阈值校准：扫描相关性阈值，输出精度/召回/误报曲线，选出最稳的断点。

为什么要跑这个：阈值不能凭感觉拍。要看到「OK 类最低分」和「MISQUOTED 类最高分」
之间到底有没有干净的间隔，间隔有多宽，断点偏移多少会开始互相污染。
"""
from __future__ import annotations

import json
import pathlib

from citeguard import checker
from citeguard.corpus import get_corpus
from citeguard.extract import extract
from citeguard.relevance import relevance

GOLD = pathlib.Path(__file__).parent / "data" / "gold.json"


def score_pairs() -> list[dict]:
    c = get_corpus()
    data = json.loads(GOLD.read_text(encoding="utf-8"))
    out = []
    for s in data["samples"]:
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
        sc = relevance(s["question"], art["text"], art.get("key_terms") or [])
        out.append({"label": s["label"], "score": sc})
    return out


def sweep(rows: list[dict], lo: float = 0.35, hi: float = 0.85, step: float = 0.05):
    """阈值 t：score < t 判 MISQUOTED。"""
    res = []
    t = lo
    while t <= hi + 1e-9:
        tp = fp = tn = fn = 0
        for r in rows:
            pred_bad = r["score"] < t
            if r["label"] == "MISQUOTED":
                tp += pred_bad
                fn += not pred_bad
            else:
                fp += pred_bad
                tn += not pred_bad
        prec = tp / (tp + fp) if tp + fp else 1.0
        rec = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
        res.append({"threshold": round(t, 2), "tp": tp, "fp": fp, "tn": tn, "fn": fn,
                    "precision": round(prec, 4), "recall": round(rec, 4), "f1": round(f1, 4)})
        t += step
    return res


def main():
    rows = score_pairs()
    ok = sorted(r["score"] for r in rows if r["label"] == "OK")
    bad = sorted((r["score"] for r in rows if r["label"] == "MISQUOTED"), reverse=True)
    print(f"配对样本 {len(rows)}｜OK {len(ok)}｜MISQUOTED {len(bad)}")
    if ok and bad:
        print(f"OK 类最低分 {ok[0]:.3f}｜MISQUOTED 类最高分 {bad[0]:.3f}"
              f"｜可分离间隔 {ok[0] - bad[0]:.3f}")
    table = sweep(rows)
    print("\n threshold   P      R      F1    tp  fp  fn")
    for r in table:
        mark = " ←当前" if abs(r["threshold"] - checker.RELEVANCE_THRESHOLD) < 1e-9 else ""
        print(f"   {r['threshold']:.2f}   {r['precision']:.3f}  {r['recall']:.3f}  "
              f"{r['f1']:.3f}  {r['tp']:3d} {r['fp']:3d} {r['fn']:3d}{mark}")

    best = max(table, key=lambda r: (r["f1"], -r["fp"]))
    plateau = [r["threshold"] for r in table if r["f1"] >= best["f1"] - 1e-9]
    print(f"\n最优 F1 {best['f1']:.3f} @ t={best['threshold']:.2f}｜"
          f"同等最优阈值区间 {min(plateau):.2f} ~ {max(plateau):.2f}（取中点更稳）")

    out = pathlib.Path(__file__).parent / "data" / "threshold_sweep.json"
    out.write_text(json.dumps({"rows": len(rows), "ok_min": ok[0] if ok else None,
                               "bad_max": bad[0] if bad else None,
                               "sweep": table}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("wrote", out)


if __name__ == "__main__":
    main()
