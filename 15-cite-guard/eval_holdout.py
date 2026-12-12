"""在 holdout 上评：只评估，不参与调参。"""
from __future__ import annotations

import json
import pathlib
from collections import Counter

from citeguard.checker import SEVERITY, check

DATA = pathlib.Path(__file__).parent / "data" / "holdout.json"


def predict(q: str, a: str) -> tuple[str, list[str]]:
    rep = check(a, q)
    if not rep.issues:
        return "OK", []
    codes = [i.code for i in rep.issues]
    return max(codes, key=lambda c: SEVERITY.get(c, 0)), codes


def main():
    rows = json.loads(DATA.read_text(encoding="utf-8"))["samples"]
    ok = 0
    per = Counter()
    bad_miss = []
    false_pos = []

    for s in rows:
        pred, codes = predict(s["question"], s["answer"])
        per[(s["label"], pred)] += 1
        if pred == s["label"]:
            ok += 1
        elif s["label"] == "OK":
            false_pos.append((s, pred, codes))
        elif pred == "OK":
            bad_miss.append((s, pred, codes))

    n = len(rows)
    print(f"holdout {n} 条｜判对 {ok}｜准确率 {ok / n:.1%}")
    print(f"漏检（问题被判 OK）：{len(bad_miss)}｜误报（干净被判有问题）：{len(false_pos)}")

    print("\nper-label:")
    for lab in ["OK", "REPEALED_LAW", "FABRICATED_LAW", "FABRICATED_ARTICLE", "MISQUOTED", "UNVERIFIABLE"]:
        tot = sum(v for (g, p), v in per.items() if g == lab)
        hit = per[(lab, lab)]
        if tot:
            print(f"  {lab:20s} {hit}/{tot} = {hit / tot:.0%}")

    if bad_miss:
        print("\n漏检明细：")
        for s, pred, codes in bad_miss:
            print(f"  [{s['label']}] {s['note']}｜问题：{s['question'][:26]}｜预测 {pred}")
    if false_pos:
        print("\n误报明细：")
        for s, pred, codes in false_pos:
            print(f"  {s['note']}｜问题：{s['question'][:26]}｜预测 {pred} {codes}")

    out = pathlib.Path(__file__).parent / "data" / "holdout_report.json"
    out.write_text(json.dumps({
        "n": n, "correct": ok, "accuracy": round(ok / n, 4),
        "missed": len(bad_miss), "false_positive": len(false_pos),
        "per_label": {lab: {"total": sum(v for (g, p), v in per.items() if g == lab),
                            "correct": per[(lab, lab)]}
                      for lab in ["OK", "REPEALED_LAW", "FABRICATED_LAW",
                                  "FABRICATED_ARTICLE", "MISQUOTED", "UNVERIFIABLE"]},
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\nwrote", out)


if __name__ == "__main__":
    main()
