# -*- coding: utf-8 -*-
"""OfferRadar 实跑评测：JD 排雷召回 / 误报、AI 味区分度、漏斗 A/B、校招池分布。

    python eval.py

产物：
    web/eval_report.json   机器可读报告（前端只读这一份数据）
    web/eval_report.js     window.__OR_REPORT__ = {...}（file:// 直开时 fetch 会被 CORS 拦，
                           所以把同一份 JSON 包成 <script> 能加载的形式，内容逐字节一致）

通过标准（蓝图里的验收红线）：
    JD 高危坑位召回率 ≥ 90%
    优质岗误报率   ≤ 8%
其余指标只报告、不设阈值——设了阈值的指标才有资格叫验收项。
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

from radar import ai_smell, funnel as FN, jd_xray  # noqa: E402

DATA = os.path.join(ROOT, "data")
WEB = os.path.join(ROOT, "web")

RECALL_MIN = 0.90
FP_MAX = 0.08


def load(name: str) -> dict:
    with open(os.path.join(DATA, name), "r", encoding="utf-8") as fh:
        return json.load(fh)


def campus_digest(pool: dict) -> dict:
    """把 120 条校招样本过一遍透视镜，看看真实校招池的红黄绿分布。"""
    verdicts = {"red": 0, "amber": 0, "green": 0}
    track = {}
    edu_counter: dict[str, int] = {}
    gate_counter: dict[str, int] = {}
    red_examples = []
    for s in pool["samples"]:
        res = jd_xray.inspect(s["jd_text"], with_opening=False)
        verdicts[res["verdict"]] += 1
        edu_counter[s["edu_label"]] = edu_counter.get(s["edu_label"], 0) + 1
        t = s["track"]
        track.setdefault(t, {"n": 0, "red": 0, "amber": 0, "green": 0})
        track[t]["n"] += 1
        track[t][res["verdict"]] += 1
        for g in res["gates"]:
            gate_counter[g["code"]] = gate_counter.get(g["code"], 0) + 1
        if res["verdict"] == "red" and len(red_examples) < 6:
            red_examples.append({"id": s["id"], "company": s["company"],
                                 "roles": s["roles_short"], "score": res["score"],
                                 "hits": [h["code"] for h in res["hits"]]})
    return {
        "n": len(pool["samples"]),
        "verdicts": verdicts,
        "by_track": track,
        "edu_breakdown": dict(sorted(edu_counter.items(), key=lambda kv: -kv[1])),
        "gate_freq": dict(sorted(gate_counter.items(), key=lambda kv: -kv[1])),
        "red_examples": red_examples,
    }


def main() -> int:
    os.makedirs(WEB, exist_ok=True)

    # ---- 1. JD 透视镜 -----------------------------------------------------
    bench = load("jd_eval_40.json")
    main_set = jd_xray.evaluate(bench["samples"])
    hold1 = jd_xray.evaluate(bench["holdout"])
    hold2 = jd_xray.evaluate(bench["holdout2"])

    # ---- 2. AI 味检测 -----------------------------------------------------
    smell = ai_smell.evaluate()
    smell_holdout = ai_smell.evaluate(ai_smell.HOLDOUT_CORPUS)

    # ---- 3. 投递漏斗 ------------------------------------------------------
    rows = load("funnel_90.json")["samples"]
    fun = FN.summarize(rows)

    # ---- 4. 校招池 --------------------------------------------------------
    pool = load("campus_top120.json")
    campus = campus_digest(pool)

    assertions = [
        {"key": "jd_recall", "label": "JD 高危坑位召回率", "value": main_set["recall"],
         "target": "≥ %.0f%%" % (RECALL_MIN * 100), "pass": main_set["recall"] >= RECALL_MIN},
        {"key": "jd_fp", "label": "优质岗误报率", "value": main_set["fp_rate"],
         "target": "≤ %.0f%%" % (FP_MAX * 100), "pass": main_set["fp_rate"] <= FP_MAX},
        {"key": "smell_acc", "label": "AI 味区分准确率", "value": smell["accuracy"],
         "target": "报告项", "pass": True},
        {"key": "smell_sep", "label": "AI 组最低分 > 自然组最高分",
         "value": 1 if smell["separable"] else 0, "target": "可分", "pass": smell["separable"]},
        {"key": "funnel_n", "label": "漏斗样本量", "value": fun["n"], "target": "= 90",
         "pass": fun["n"] == 90},
        {"key": "campus_n", "label": "校招池样本量", "value": campus["n"], "target": "= 120",
         "pass": campus["n"] == 120},
    ]

    limits = [
        "规则与 40 条评测集出自同一作者、同一批写法：100%% 是自评上界，不是线上泛化能力。"
        "真正能看的数是 holdout2（%d 条，写完之后没再动过规则）：红灯召回 %.0f%%，误报 %.0f%%。"
        % (hold2["n"], hold2["recall"] * 100, hold2["fp_rate"] * 100),
        "18 类规则是「已知坑位清单」，不是万能分类器。holdout2 里漏掉的那条（销售岗不提供客户线索、"
        "收入全靠业绩）说明：没有写明的无底薪，规则就抓不到。",
        "90 条投递样本是脱敏重建，聚合口径可信、单条不可回溯；每组 45 条，能稳定支撑的 A/B 结论只有效应量最大的那一组。",
        "AI 味语料 %d 条自建、词库在其上调过，属于自评；看 min_ai 与 max_human 的分离度比看准确率更有意义。"
        % smell["n"],
    ]

    report = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "project": {
            "name": "OfferRadar",
            "sub": "27 届反画饼 JD 透视镜 & 投递转化实验室",
            "version": "1.0.0",
            "author": "李成业",
        },
        "dataset": {
            "jd_main": {"n": main_set["n"], "n_risk": main_set["n_risk"], "n_good": main_set["n_good"]},
            "jd_holdout": {"n": hold1["n"], "n_risk": hold1["n_risk"], "n_good": hold1["n_good"],
                           "note": bench["holdout_meta"]["note"]},
            "jd_holdout2": {"n": hold2["n"], "n_risk": hold2["n_risk"], "n_good": hold2["n_good"],
                            "note": bench["holdout2_meta"]["note"]},
            "funnel": {"n": fun["n"], "seed": load("funnel_90.json")["meta"]["seed"]},
            "campus": {"n": campus["n"], "raw": pool["meta"]["raw_count"]},
            "smell": {"n": smell["n"]},
            "rules": len(jd_xray.RULES),
            "gates": len(jd_xray.HARD_GATES),
        },
        "jd": {
            "main": main_set,
            "holdout": hold1,
            "holdout2": hold2,
            "verdict_dist": {
                "main": _dist(bench["samples"]),
                "campus": campus["verdicts"],
            },
            "rule_catalog": jd_xray.rule_catalog(),
            "gate_catalog": [{"code": g["code"], "label": g["label"], "level": g["level"],
                              "weight": g["weight"], "note": g["note"]} for g in jd_xray.HARD_GATES],
            "positive_signals": [{"code": p["code"], "label": p["label"]} for p in jd_xray.POSITIVE_SIGNALS],
            "dims": [{"key": d, "label": jd_xray.DIM_LABEL[d], "short": jd_xray.DIM_SHORT[d]}
                     for d in jd_xray.DIM_ORDER],
        },
        "smell": {
            "main": smell,
            "holdout": smell_holdout,
            "levels": [{"lo": lo, "hi": hi, "name": nm, "advice": ad, "color": col}
                       for lo, hi, nm, ad, col in ai_smell.LEVELS],
            "buzzword_count": len(ai_smell.BUZZWORDS) + len(ai_smell.TEMPLATE_PHRASES),
        },
        "funnel": fun,
        "campus": campus,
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
        fh.write("  else { root.__OR_REPORT__ = factory(); }\n")
        fh.write("}(typeof self !== 'undefined' ? self : this, function () {\n  return ")
        fh.write(body)
        fh.write(";\n}));\n")

    # -- 控制台输出 ---------------------------------------------------------
    print("=" * 68)
    print("OfferRadar 评测报告  %s" % report["generated_at"])
    print("=" * 68)
    print("[JD 透视镜] 主线 %d 条（坑 %d / 优 %d）"
          % (main_set["n"], main_set["n_risk"], main_set["n_good"]))
    print("  红灯召回   %.1f%%  (%d/%d)   目标 ≥ %.0f%%   %s"
          % (main_set["recall"] * 100, main_set["tp"], main_set["n_risk"], RECALL_MIN * 100,
             "PASS" if main_set["recall"] >= RECALL_MIN else "FAIL"))
    print("  优质岗误报 %.1f%%  (%d/%d)   目标 ≤ %.0f%%   %s"
          % (main_set["fp_rate"] * 100, main_set["fp"], main_set["n_good"], FP_MAX * 100,
             "PASS" if main_set["fp_rate"] <= FP_MAX else "FAIL"))
    print("  规则级召回 %.1f%%  (%d/%d)  警示口径召回 %.1f%% / 误报 %.1f%%"
          % (main_set["rule_recall"] * 100, main_set["rule_hits"], main_set["rule_total"],
             main_set["recall_warn"] * 100, main_set["fp_warn"] * 100))
    for tag, res in (("holdout ", hold1), ("holdout2", hold2)):
        print("  %s %d 条：召回 %.1f%%  误报 %.1f%%  漏：%s"
              % (tag, res["n"], res["recall"] * 100, res["fp_rate"] * 100,
                 ", ".join(m["id"] for m in res["missed"]) or "无"))
    print("[AI 味检测] %d 条语料  准确率 %.1f%%  精确 %.1f%%  召回 %.1f%%"
          % (smell["n"], smell["accuracy"] * 100, smell["precision"] * 100, smell["recall"] * 100))
    print("  AI 组最低 %d 分 / 自然组最高 %d 分  可分：%s"
          % (smell["min_ai"], smell["max_human"], "是" if smell["separable"] else "否"))
    print("[投递漏斗] %d 条  已读 %d / 要简历 %d / 约面 %d"
          % (fun["n"], fun["overall"]["counts"]["read"],
             fun["overall"]["counts"]["resume_req"], fun["overall"]["counts"]["interview"]))
    for c in fun["comparisons"]:
        print("  %-6s %s %.1f%% vs %s %.1f%%  差 %+.1fpp  p=%.3f  %s"
              % (c["title"], c["a"]["label"], c["a"]["rate"] * 100,
                 c["b"]["label"], c["b"]["rate"] * 100, c["diff"] * 100, c["p"],
                 "显著" if c["significant"] else "未达显著"))
    print("[校招池] %d 条  红 %d / 黄 %d / 绿 %d"
          % (campus["n"], campus["verdicts"]["red"], campus["verdicts"]["amber"],
             campus["verdicts"]["green"]))
    print("-" * 68)
    ok = all(a["pass"] for a in assertions)
    for a in assertions:
        print("  %s %-24s %s" % ("PASS" if a["pass"] else "FAIL", a["label"], a["value"]))
    print("-" * 68)
    print("产物：web/eval_report.json  web/eval_report.js")
    return 0 if ok else 1


def _dist(rows: list[dict]) -> dict:
    out = {"red": 0, "amber": 0, "green": 0}
    for r in rows:
        out[jd_xray.inspect(r["text"], with_opening=False)["verdict"]] += 1
    return out


if __name__ == "__main__":
    raise SystemExit(main())
