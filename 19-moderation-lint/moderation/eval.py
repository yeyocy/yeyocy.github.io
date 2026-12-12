"""评测：在标注集上算精确率/召回率/误伤率，并做规则归因。

关键设计：**每条规则单独算贡献**。
真实审核岗最常被问的是「你这条规则值不值得开」——
所以要能回答「关掉它，召回掉多少、误伤降多少」。
"""
from __future__ import annotations

import json
import pathlib
from collections import defaultdict

from .rules import ALL_RULES, THRESHOLD, evaluate


def confusion(preds: list[str], golds: list[str]) -> dict:
    """action 是三分类（block/review/pass），但业务上只关心两件事：
       该拦的拦住了吗（拦截召回）、正常内容被误伤了吗（误伤率）
    """
    tp = fp = tn = fn = 0
    for p, g in zip(preds, golds):
        pred_violation = p in ("block", "review")
        gold_violation = g in ("block", "review")
        if gold_violation and pred_violation:
            tp += 1
        elif gold_violation and not pred_violation:
            fn += 1
        elif not gold_violation and pred_violation:
            fp += 1
        else:
            tn += 1
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    return {
        "tp": tp, "fp": fp, "tn": tn, "fn": fn,
        "precision": round(prec, 4), "recall": round(rec, 4), "f1": round(f1, 4),
        "false_positive_rate": round(fp / (fp + tn), 4) if (fp + tn) else 0.0,
    }


def run(dataset: list[dict], threshold: dict | None = None) -> dict:
    """dataset: [{"text":..., "label": "block"/"review"/"pass"}, ...]"""
    results = []
    preds, golds = [], []
    for item in dataset:
        r = evaluate(item["text"], threshold)
        r["gold"] = item["label"]
        r["correct"] = (r["action"] in ("block", "review")) == (item["label"] in ("block", "review"))
        results.append(r)
        preds.append(r["action"])
        golds.append(item["label"])

    overall = confusion(preds, golds)

    # 每条规则单独归因：多少个样本命中了它，其中多少是真违规、多少是误伤
    per_rule = defaultdict(lambda: {"hits": 0, "on_violation": 0, "on_normal": 0})
    for r in results:
        for h in r["hits"]:
            s = per_rule[h["code"]]
            s["hits"] += 1
            if r["gold"] in ("block", "review"):
                s["on_violation"] += 1
            else:
                s["on_normal"] += 1

    rule_stats = []
    for code, s in per_rule.items():
        rule = next((x for x in ALL_RULES if x.code == code), None)
        precision = s["on_violation"] / s["hits"] if s["hits"] else 0.0
        rule_stats.append({
            "code": code,
            "name": rule.name if rule else "",
            "level": rule.level if rule else "",
            "hits": s["hits"],
            "on_violation": s["on_violation"],
            "on_normal": s["on_normal"],
            "precision": round(precision, 3),
            "fn_risk": round(s["on_normal"] / s["hits"], 3) if s["hits"] else 0.0,
        })
    rule_stats.sort(key=lambda x: (-x["on_normal"], -x["hits"]))

    return {"overall": overall, "results": results, "per_rule": rule_stats}


def ablation(dataset: list[dict], rule_code: str) -> dict:
    """关掉某条规则，看指标怎么变。回答「这条规则值不值得开」。"""
    base = run(dataset)["overall"]

    for r in ALL_RULES:
        r.enabled = (r.code != rule_code)
    try:
        after = run(dataset)["overall"]
    finally:
        for r in ALL_RULES:
            r.enabled = True

    return {
        "rule": rule_code,
        "before": base,
        "after": after,
        "recall_delta": round(base["recall"] - after["recall"], 4),
        "fp_delta": round(base["false_positive_rate"] - after["false_positive_rate"], 4),
        "verdict": ("该开（召回贡献大于误伤代价）"
                    if base["recall"] - after["recall"] > base["false_positive_rate"] - after["false_positive_rate"]
                    else "需调（误伤代价更大，应加限定条件）"),
    }


def threshold_sweep(dataset: list[dict], lines=(40, 50, 60, 70, 80, 90)) -> list[dict]:
    """扫拦截线，给出「召回 vs 误伤」的取舍曲线。"""
    out = []
    for line in lines:
        th = {"block": line, "review": max(20, line // 2), "pass": 0}
        m = run(dataset, th)["overall"]
        out.append({"block_line": line, "review_line": th["review"], **m})
    return out
