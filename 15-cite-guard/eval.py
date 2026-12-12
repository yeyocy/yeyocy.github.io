"""评测：在受控注入集上算 per-class precision / recall / F1 + 混淆矩阵。

口径：
- 一条样本只注入 1 类问题；预测取「严重度最高的那个 issue」作为该样本的预测类别
- 无 issue → 预测 OK
- 「疑似不存在条号」如果落在语料未覆盖区间，会判成 UNVERIFIABLE（诚实标注，不硬判）
  这种情况在报表里单列，不并入 FABRICATED_ARTICLE，避免虚高
"""
from __future__ import annotations

import json
import pathlib
from collections import Counter, defaultdict

from citeguard.checker import SEVERITY, check

GOLD = pathlib.Path(__file__).parent / "data" / "gold.json"
LABELS = ["OK", "REPEALED_LAW", "FABRICATED_LAW", "FABRICATED_ARTICLE", "MISQUOTED", "UNVERIFIABLE"]


def predict(sample: dict) -> tuple[str, list[str]]:
    rep = check(sample["answer"], sample.get("question", ""))
    if not rep.issues:
        return "OK", []
    codes = [i.code for i in rep.issues]
    top = max(codes, key=lambda c: SEVERITY.get(c, 0))
    return top, codes


def prf(conf: dict[str, Counter], labels: list[str]) -> dict:
    out = {}
    for lab in labels:
        tp = conf[lab][lab]
        fp = sum(conf[p][lab] for p in labels if p != lab)
        fn = sum(conf[lab][q] for q in labels if q != lab)
        prec = tp / (tp + fp) if tp + fp else 0.0
        rec = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
        out[lab] = {"tp": tp, "fp": fp, "fn": fn,
                    "precision": round(prec, 4), "recall": round(rec, 4), "f1": round(f1, 4),
                    "support": tp + fn}
    return out


def main():
    data = json.loads(GOLD.read_text(encoding="utf-8"))
    samples = data["samples"]
    conf: dict[str, Counter] = defaultdict(Counter)
    errors = []
    flagged = 0

    for s in samples:
        gold = s["label"]
        pred, codes = predict(s)
        conf[gold][pred] += 1
        if pred != "OK":
            flagged += 1
        if pred != gold:
            errors.append({"scenario": s["scenario"], "gold": gold, "pred": pred,
                           "codes": codes, "answer": s["answer"]})
    labels = [l for l in LABELS if any(conf[g][l] for g in conf) or any(conf[l].values())]
    metrics = prf(conf, labels)
    total = len(samples)
    correct = sum(conf[l][l] for l in labels)

    # 核心业务指标：有问题的样本有没有被拦住
    bad_gold = [s for s in samples if s["label"] != "OK"]
    bad_caught = sum(1 for s in bad_gold if predict(s)[0] != "OK")
    # 误报：干净样本有没有被误伤
    clean = [s for s in samples if s["label"] == "OK"]
    clean_ok = sum(1 for s in clean if predict(s)[0] == "OK")

    report = {
        "meta": {"n": total, "labels": labels,
                 "note": "受控注入集；UNVERIFIABLE 为诚实拒判，不计入 FABRICATED_ARTICLE"},
        "overall": {
            "accuracy": round(correct / total, 4),
            "macro_f1": round(sum(m["f1"] for m in metrics.values()) / len(metrics), 4),
        },
        "business": {
            "bad_samples": len(bad_gold),
            "bad_caught": bad_caught,
            "bad_recall": round(bad_caught / len(bad_gold), 4) if bad_gold else 0.0,
            "clean_samples": len(clean),
            "clean_pass": clean_ok,
            "false_positive_rate": round(1 - clean_ok / len(clean), 4) if clean else 0.0,
        },
        "per_class": metrics,
        "confusion": {g: dict(conf[g]) for g in labels},
        "errors": errors[:12],
        "error_count": len(errors),
    }

    out = pathlib.Path(__file__).parent / "data" / "eval_report.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"样本 {total}｜准确率 {report['overall']['accuracy']:.1%}｜macro-F1 {report['overall']['macro_f1']:.3f}")
    print(f"问题样本拦截 {bad_caught}/{len(bad_gold)} = {report['business']['bad_recall']:.1%}"
          f"｜干净样本误伤率 {report['business']['false_positive_rate']:.1%}")
    print("\nper-class:")
    for lab, m in metrics.items():
        print(f"  {lab:20s} P={m['precision']:.2f} R={m['recall']:.2f} F1={m['f1']:.2f} n={m['support']}")
    if errors:
        print(f"\n错判 {len(errors)} 条，示例：")
        for e in errors[:5]:
            print(f"  [{e['gold']} → {e['pred']}] {e['scenario']}")
    print("\nwrote", out)


if __name__ == "__main__":
    main()
