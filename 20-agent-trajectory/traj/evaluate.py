"""评测：检测器准不准。

核心指标不是「准确率」，而是三个审核岗真正关心的：
    召回  —— 真实失败有没有被抓到（漏了就是放过 bug）
    精确 —— 报出来的失败是不是真的（报了假的会让工程师白干）
    定位 —— 报的轮次对不对（说错了轮次工程师查半天）
"""
from __future__ import annotations

import json
import pathlib
from collections import Counter, defaultdict

from .dataset import build
from .detect import FAILURE_TYPES, analyze


def evaluate() -> dict:
    trajs = build()
    rows = []
    for t in trajs:
        r = analyze(t)
        expected = set(t.expected_types)
        actual = set(r["failure_types"])
        rows.append({
            "id": t.id,
            "note": t.note,
            "expected": sorted(expected),
            "actual": sorted(actual),
            "tp": sorted(expected & actual),
            "fp": sorted(actual - expected),
            "fn": sorted(expected - actual),
            "first_fail_turn": r["first_fail_turn"],
            "failures": r["failures"],
        })
    return {"rows": rows}


def summarize(rows: list[dict]) -> dict:
    tp = sum(len(r["tp"]) for r in rows)
    fp = sum(len(r["fp"]) for r in rows)
    fn = sum(len(r["fn"]) for r in rows)
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0

    # 按失败类型拆
    per_type = defaultdict(lambda: {"tp": 0, "fp": 0, "fn": 0})
    for r in rows:
        for t in r["tp"]:
            per_type[t]["tp"] += 1
        for t in r["fp"]:
            per_type[t]["fp"] += 1
        for t in r["fn"]:
            per_type[t]["fn"] += 1

    type_stats = []
    for code, s in per_type.items():
        p = s["tp"] / (s["tp"] + s["fp"]) if s["tp"] + s["fp"] else 0.0
        rc = s["tp"] / (s["tp"] + s["fn"]) if s["tp"] + s["fn"] else 0.0
        type_stats.append({
            "code": code, "name": FAILURE_TYPES[code]["name"],
            **s, "precision": round(p, 3), "recall": round(rc, 3),
        })
    type_stats.sort(key=lambda x: -x["tp"])

    # 干净样本有没有被误报
    clean_rows = [r for r in rows if not r["expected"]]
    clean_fp = sum(1 for r in clean_rows if r["actual"])

    return {
        "trajectories": len(rows),
        "tp": tp, "fp": fp, "fn": fn,
        "precision": round(prec, 3), "recall": round(rec, 3), "f1": round(f1, 3),
        "clean_trajectories": len(clean_rows),
        "clean_false_alarm": clean_fp,
        "per_type": type_stats,
    }


def main():
    root = pathlib.Path(__file__).parent.parent   # 项目根，不是 traj/
    build(root / "data" / "trajectories.json")
    res = evaluate()
    s = summarize(res["rows"])

    print(f"轨迹 {s['trajectories']} 条｜失败类型 7 类")
    print(f"\n整体：精确率 {s['precision']:.1%}｜召回 {s['recall']:.1%}｜F1 {s['f1']:.3f}")
    print(f"干净样本 {s['clean_trajectories']} 条｜误报 {s['clean_false_alarm']} 条")

    print(f"\n{'失败类型':24s} {'TP':>3} {'FP':>3} {'FN':>3} {'精确':>6} {'召回':>6}")
    print("-" * 54)
    for t in s["per_type"]:
        print(f"{t['code']+' '+t['name']:24s} {t['tp']:3d} {t['fp']:3d} {t['fn']:3d} "
              f"{t['precision']:6.1%} {t['recall']:6.1%}")

    print("\n逐条结果：")
    for r in res["rows"]:
        status = "OK  " if not r["fp"] and not r["fn"] else "DIFF"
        exp = ",".join(x.split("_")[1][:6] for x in r["expected"]) or "-"
        act = ",".join(x.split("_")[1][:6] for x in r["actual"]) or "-"
        print(f"  {status} {r['id']}  期望[{exp}]  实际[{act}]  {r['note'][:22]}")

    out = root / "out"
    out.mkdir(exist_ok=True)
    (out / "report.json").write_text(json.dumps(
        {"summary": s, "rows": res["rows"]}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nwrote {out / 'report.json'}")


if __name__ == "__main__":
    main()
