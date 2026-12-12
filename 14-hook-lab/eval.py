# -*- coding: utf-8 -*-
"""HookLab 实跑评测：60 条主集 + 12 条 Holdout 泛化。

    python eval.py                # 四个平台全跑，控制台出全表
    python eval.py --platform douyin

产物：
    web/eval_report.json  机器可读报告（前端只读这一份）
    web/eval_report.js    window.__HL_REPORT__ = {...}（file:// 直开时不能 fetch，
                          所以把同一份 JSON 包成 <script> 能加载的形式，内容逐字节一致）

指标口径
--------
* **分类准确率**：引擎判 high/low 与人工标注是否一致。
* **Spearman ρ**：引擎的 3s 留存预测 vs 人工预估 `target_3s` 的排序相关性
  （含并列名次，用平均秩后算 Pearson，不用 6Σd² 那个只适用于无并列的近似式）。
* **断崖归因召回**：人工标注的流失信号（低留存稿固定标注 D01/D02/D03/D04/D06）
  有多少被引擎真的定位到。只对标注了 `expected_drops` 的样本计算。
* **Holdout 只报告、不设阈值**：12 条独立手写样本，写完之后没有回头改规则。
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

from hooklab import analyzer as A          # noqa: E402
from hooklab import remixer as RX          # noqa: E402
from hooklab import rules as R             # noqa: E402
from hooklab import storyboard as SB       # noqa: E402

DATA = os.path.join(ROOT, "data")
WEB = os.path.join(ROOT, "web")

ACC_MIN = 0.90
SPEARMAN_MIN = 0.75


def load(name: str) -> dict:
    with open(os.path.join(DATA, name), "r", encoding="utf-8") as fh:
        return json.load(fh)


# ---------------------------------------------------------------------------
# 统计工具（纯 stdlib，无 numpy/scipy）
# ---------------------------------------------------------------------------
def average_ranks(values: list[float]) -> list[float]:
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        avg = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            ranks[order[k]] = avg
        i = j + 1
    return ranks


def spearman(xs: list[float], ys: list[float]) -> float:
    if len(xs) < 3 or len(xs) != len(ys):
        return 0.0
    rx = average_ranks(xs)
    ry = average_ranks(ys)
    n = len(rx)
    mx = sum(rx) / n
    my = sum(ry) / n
    num = sum((rx[i] - mx) * (ry[i] - my) for i in range(n))
    dx = sum((v - mx) ** 2 for v in rx)
    dy = sum((v - my) ** 2 for v in ry)
    if dx <= 0 or dy <= 0:
        return 0.0
    return num / ((dx ** 0.5) * (dy ** 0.5))


def evaluate(rows: list[dict], platform: str) -> dict:
    tp = fp = fn = tn = 0
    hits = 0
    total_expected = 0
    preds: list[float] = []
    targets: list[float] = []
    errors: list[dict] = []
    by_vertical: dict[str, dict[str, int]] = {}
    per_row: list[dict] = []

    for row in rows:
        res = A.analyze(row["text"], platform)
        pred = res["scores"]["label"]
        truth = row["label"]
        hit = pred == truth
        if truth == "high" and pred == "high":
            tp += 1
        elif truth == "low" and pred == "high":
            fp += 1
        elif truth == "high" and pred == "low":
            fn += 1
        else:
            tn += 1

        got = [h["code"] for h in res["negatives"]]
        expect = row.get("expected_drops") or []
        if expect:
            for code in expect:
                total_expected += 1
                if code in got:
                    hits += 1
        missed = [c for c in expect if c not in got]

        preds.append(res["metrics"]["retention_3s"] * 100.0)
        targets.append(row["target_3s"])

        v = row["vertical_key"]
        by_vertical.setdefault(v, {"n": 0, "ok": 0})
        by_vertical[v]["n"] += 1
        if hit:
            by_vertical[v]["ok"] += 1

        entry = {
            "id": row["id"], "vertical": row["vertical"], "vertical_key": v,
            "label": truth, "pred": pred, "ok": hit,
            "quality": res["scores"]["quality"], "hook": res["scores"]["hook"],
            "retention_3s": round(res["metrics"]["retention_3s"] * 100.0, 1),
            "retention_15s": round(res["metrics"]["retention_15s"] * 100.0, 1),
            "completion_30s": round(res["metrics"]["completion_30s"] * 100.0, 1),
            "target_3s": row["target_3s"],
            "cliffs": [{"t": c["t"], "code": c["code"], "pp": round(c["drop_pp"], 1)}
                       for c in res["cliffs"]],
            "missed": missed,
            "text": row["text"],
            "title": row["title"],
        }
        per_row.append(entry)
        if not hit:
            errors.append({
                "id": row["id"], "title": row["title"], "vertical": row["vertical"],
                "label": truth, "pred": pred, "quality": res["scores"]["quality"],
                "hook": res["scores"]["hook"],
                "retention_3s": round(res["metrics"]["retention_3s"] * 100.0, 1),
                "target_3s": row["target_3s"],
                "negatives": got,
                "boosts": [h["code"] for h in res["positives"]],
                "missed_drops": missed,
                "why": _explain(truth, pred, res, row),
                "text": row["text"],
            })

    n = len(rows)
    return {
        "n": n,
        "platform": platform,
        "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "accuracy": round((tp + tn) / n, 4) if n else 0.0,
        "high_recall": round(tp / (tp + fn), 4) if (tp + fn) else 0.0,
        "low_recall": round(tn / (tn + fp), 4) if (tn + fp) else 0.0,
        "precision_high": round(tp / (tp + fp), 4) if (tp + fp) else 0.0,
        "spearman": round(spearman(preds, targets), 4),
        "mae_3s": round(sum(abs(preds[i] - targets[i]) for i in range(n)) / n, 2) if n else 0.0,
        "cliff_recall": round(hits / total_expected, 4) if total_expected else None,
        "cliff_hits": hits, "cliff_total": total_expected,
        "by_vertical": {k: {"n": v["n"], "ok": v["ok"], "acc": round(v["ok"] / v["n"], 4)}
                        for k, v in by_vertical.items()},
        "errors": errors,
        "rows": per_row,
    }


def _explain(truth: str, pred: str, res: dict, row: dict) -> str:
    got = [h["code"] for h in res["negatives"]]
    boosts = []
    for h in res["positives"]:
        if h["code"] not in boosts:
            boosts.append(h["code"])
    evidences = {}
    for h in res["negatives"]:
        if h["code"] not in evidences:
            evidences[h["code"]] = (h.get("evidence") or "").strip()[:14]

    if truth == "low" and pred == "high":
        if not got:
            return ("引擎在这条上没找到任何负向信号：文本里的水话没有命中词表，"
                    "于是按「中性偏上」判成了高留存。这是词表覆盖不足的典型漏判。")
        return ("命中了 %s，但正向钩子（%s）在每个窗口都在加分，总分被拉回高留存区——"
                "说明「数字密、身份词多」在缺少冲突时仍能骗过加权模型，"
                "这也是真实平台数据里最容易看走眼的一类稿子。"
                % ("/".join(got), "/".join(boosts) or "无"))
    if truth == "high" and pred == "low":
        opener = [c for c in got if c in ("D01", "D02")]
        if opener:
            ev = evidences.get(opener[0], "")
            return ("开场是「%s」这类寒暄 / 抽象铺垫（%s），第 1 窗的权重把倍率顶到上限，"
                    "引擎按前 3 秒判死，没怎么给第 2 句之后的密度加权。"
                    "这是「窗口 0 单点否决」造成的误杀，也是当前模型最该修的一处。"
                    % (ev or "开场", "/".join(opener)))
        if "D06" in got:
            return ("结尾没有明确动作（D06 命中，结尾是「%s」），扣分把整体压到线下；"
                    "人工标注认为内容本身的留存力足够，属于「好内容 + 弱收尾」的分歧。"
                    % (evidences.get("D06") or "谢谢观看"))
        return "命中了 %s，钩子权重不足以抵消负向，人工标注与模型在这条上分歧。" % (
            "/".join(got) or "无")
    return ""


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------
def main() -> int:
    platform = "kuaishou"
    argv = sys.argv[1:]
    if "--platform" in argv:
        platform = argv[argv.index("--platform") + 1]

    os.makedirs(WEB, exist_ok=True)
    main_rows = load("scripts_60.json")
    hold_rows = load("holdout_12.json")

    main_res = evaluate(main_rows["samples"], platform)
    hold_res = evaluate(hold_rows["samples"], platform)
    per_platform = []
    for p in R.PLATFORMS:
        r = evaluate(main_rows["samples"], p["key"])
        h = evaluate(hold_rows["samples"], p["key"])
        per_platform.append({
            "key": p["key"], "label": p["label"],
            "accuracy": r["accuracy"], "spearman": r["spearman"],
            "cliff_recall": r["cliff_recall"],
            "holdout_accuracy": h["accuracy"], "holdout_spearman": h["spearman"],
        })

    # A/B 改装与分镜的确定性抽样（用于面板展示，不参与阈值）
    demo = R.PRESETS[4]
    demo_remix = RX.remix_all(demo["text"], demo["platform"])
    demo_board = SB.compile_storyboard(demo["text"], demo["platform"])

    assertions = [
        {"key": "main_acc", "label": "60 条主集分类准确率", "value": main_res["accuracy"],
         "target": "≥ %.0f%%" % (ACC_MIN * 100), "pass": main_res["accuracy"] >= ACC_MIN},
        {"key": "main_sp", "label": "3s 留存排序 Spearman ρ", "value": main_res["spearman"],
         "target": "≥ %.2f" % SPEARMAN_MIN, "pass": main_res["spearman"] >= SPEARMAN_MIN},
        {"key": "hold_acc", "label": "12 条 Holdout 泛化准确率", "value": hold_res["accuracy"],
         "target": "如实报告", "pass": True},
        {"key": "main_n", "label": "主集样本量", "value": main_res["n"], "target": "= 60",
         "pass": main_res["n"] == 60},
        {"key": "hold_n", "label": "Holdout 样本量", "value": hold_res["n"], "target": "= 12",
         "pass": hold_res["n"] == 12},
        {"key": "cliff", "label": "断崖归因召回率", "value": main_res["cliff_recall"],
         "target": "报告项", "pass": True},
    ]

    limits = [
        "主集是构造式标注（标签来自写作意图，不是引擎回填），但只有 5 个垂类、6 句结构，"
        "真实创作的长尾写法一定更难。准确率反映的是「能不能按人写稿时的意图判断」，不是线上表现。",
        "Spearman 只在 %d 条主集上算，且 target_3s 本身是人工预估（±3pp 抖动），"
        "ρ 高不代表预测的绝对留存准（见 MAE %.1fpp）。" % (main_res["n"], main_res["mae_3s"]),
        "Holdout 12 条为一次性手写，未参与调参：准确率 %.1f%%，Spearman %.2f，"
        "其中漏判 %d 条已逐条列出原因。样本量太小，不能当成置信区间。" % (
            hold_res["accuracy"] * 100, hold_res["spearman"], len(hold_res["errors"])),
        "4 平台基准曲线是公开量级区间的示意（短剧单列 / 信息流 / 中长视频 / 种草），"
        "不是任何平台的后台真值；换平台只改基准形状，不改特征权重。",
        "分账收益用「千次有效播放单价 × 有效 VV」估算，单价为公开口径的假设值，"
        "真实结算涉及分成比例、拉新系数、补贴，量级可参考、金额不可直接对账。",
    ]

    report = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "project": {"name": "HookLab", "sub": "黄金 3 秒实验室：逐秒留存诊断与 A/B 开篇改装",
                    "version": "1.0.0", "author": "李成业"},
        "platform": platform,
        "dataset": {
            "main": {"n": main_res["n"], "high": main_rows["meta"]["high"],
                     "low": main_rows["meta"]["low"],
                     "verticals": main_rows["meta"]["verticals"],
                     "label_source": main_rows["meta"]["label_source"]},
            "holdout": {"n": hold_res["n"], "high": 6, "low": 6,
                        "note": hold_rows["meta"]["note"]},
            "rules": {"negatives": len(R.NEGATIVES), "positives": len(R.POSITIVES),
                      "platforms": len(R.PLATFORMS), "windows": len(R.WINDOWS),
                      "remix": len(R.REMIX)},
        },
        "engine": {
            "sim": dict(R.SIM), "score": dict(R.SCORE),
            "formula": "r[t] = r[t-1] - r[t-1]×平台相对衰减(t)×窗口倍率 - 断崖额外流失；"
                       "窗口倍率 = 1100 + 18×负向权重 - 12×正向权重（560~1900‰）",
            "quality_formula": "hook = 50 + Σ(正向-负向)×9//40；"
                               "quality = hook + (留存指数-90)×2//5；≥62 判高留存",
        },
        "main": main_res,
        "holdout": hold_res,
        "per_platform": per_platform,
        "demo": {
            "preset": demo["id"], "title": demo["title"],
            "remix": {
                "best": demo_remix["best"],
                "variants": [{
                    "code": v["code"], "label": v["label"],
                    "hook": v["hook"], "d3": v["gains"]["d3_pp"],
                    "d15": v["gains"]["d15_pp"], "d30": v["gains"]["d30_pp"],
                    "d_rev": v["gains"]["d_rev"],
                } for v in demo_remix["variants"]],
            },
            "storyboard_shots": demo_board["n"],
        },
        "catalog": A.rule_catalog(),
        "assertions": assertions,
        "limits": limits,
    }

    with open(os.path.join(WEB, "eval_report.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=1)
        fh.write("\n")

    body = json.dumps(report, ensure_ascii=False, indent=1)
    with open(os.path.join(WEB, "eval_report.js"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("/* 由 eval.py 生成，与 eval_report.json 逐字节一致，请勿手改 */\n")
        fh.write("(function (root, factory) {\n")
        fh.write("  if (typeof module === 'object' && module.exports) { module.exports = factory(); }\n")
        fh.write("  else { root.__HL_REPORT__ = factory(); }\n")
        fh.write("}(typeof self !== 'undefined' ? self : this, function () {\n  return ")
        fh.write(body)
        fh.write(";\n}));\n")

    # -- 控制台 -------------------------------------------------------------
    print("=" * 72)
    print("HookLab 评测报告  %s   平台口径：%s" % (report["generated_at"], platform))
    print("=" * 72)
    for tag, res, title in (("主集", main_res, "60 条（高 30 / 低 30）"),
                            ("Holdout", hold_res, "12 条（高 6 / 低 6）")):
        print("[%s] %s" % (tag, title))
        print("  分类准确率 %.1f%%  (TP %d / FP %d / FN %d / TN %d)"
              % (res["accuracy"] * 100, res["tp"], res["fp"], res["fn"], res["tn"]))
        print("  高留存召回 %.1f%%   低留存召回 %.1f%%   Spearman ρ %.3f   MAE %.1fpp"
              % (res["high_recall"] * 100, res["low_recall"] * 100,
                 res["spearman"], res["mae_3s"]))
        if res["cliff_recall"] is not None:
            print("  断崖归因召回 %.1f%%  (%d/%d)"
                  % (res["cliff_recall"] * 100, res["cliff_hits"], res["cliff_total"]))
        for k, v in res["by_vertical"].items():
            print("    %-10s %2d 条  准确 %.1f%%" % (k, v["n"], v["acc"] * 100))
        if res["errors"]:
            print("  漏判/误判 %d 条：" % len(res["errors"]))
            for e in res["errors"]:
                print("    ✗ %s 真值 %s → 预测 %s（quality %d，3s %.1f%% vs 预估 %.1f%%）"
                      % (e["id"], e["label"], e["pred"], e["quality"],
                         e["retention_3s"], e["target_3s"]))
                print("      %s" % e["why"])
    print("[4 平台稳定性]（主集准确率 / Spearman / Holdout 准确率）")
    for p in per_platform:
        print("  %-14s %.1f%%  ρ %.3f   Holdout %.1f%%"
              % (p["label"], p["accuracy"] * 100, p["spearman"], p["holdout_accuracy"] * 100))
    print("-" * 72)
    ok = all(a["pass"] for a in assertions)
    for a in assertions:
        val = a["value"]
        if isinstance(val, float):
            val = "%.4f" % val
        print("  %s %-28s %s   (目标 %s)" % ("PASS" if a["pass"] else "FAIL",
                                             a["label"], val, a["target"]))
    print("-" * 72)
    print("产物：web/eval_report.json  web/eval_report.js")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
