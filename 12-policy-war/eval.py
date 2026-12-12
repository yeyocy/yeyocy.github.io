# -*- coding: utf-8 -*-
"""实跑三组策略对照 + 帕累托寻优，导出 web/eval_report.{json,js}。

三组对照（这才是这个项目的论点所在）：

  A. baseline_regex   传统正则词库：命中即拦，不分语境、不做归一化、不设人审
  B. variant_aware    L0+L1+L2 全开，用默认策略（均衡 / 0.62 / 0.12 / 无白名单）
  C. pareto_best      在 900 组参数上网格搜索，取「误杀 ≤8% 且召回 ≥85%」下净损益最大

为什么要跑满网格而不是手调一个好看的参数：手调出来的那个点只能说明「你运气好」。
跑满网格才能回答面试官真正会问的问题 —— **「你这个策略离最优还有多远，
最优能多赚多少，代价是什么」**。
"""

from __future__ import annotations

import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

from policy import detector, economics as EC, lexicon as LX, redteam  # noqa: E402

DATA = os.path.join(ROOT, "data", "benchmark_120.json")
WEB = os.path.join(ROOT, "web")
REPORT_JSON = os.path.join(WEB, "eval_report.json")
REPORT_JS = os.path.join(WEB, "eval_report.js")


def load_benchmark() -> dict:
    with open(DATA, "r", encoding="utf-8") as fh:
        return json.load(fh)


def build_records(bench: dict) -> tuple[list[dict], dict]:
    """给每条样本预计算三种模式的风险分 + 基线判定，后续所有策略都复用这份分数。"""
    records = []
    scores_by_mode = {}
    baseline_hits = 0
    t0 = time.perf_counter()
    for s in bench["samples"]:
        sc = {}
        for mode in LX.MODE_ORDER:
            res = detector.inspect(s["text"], mode)
            sc[mode] = res["score"]
        naive = detector.naive_inspect(s["text"])
        sc["baseline"] = 1.0 if naive["blocked"] else 0.0
        if naive["blocked"]:
            baseline_hits += 1
        rec = {
            "id": s["id"], "label": s["label"], "family": s["family"],
            "attack_type": s["attack_type"], "category": s["category"],
            "tier": s["tier"], "gmv": s["gmv"], "penalty": s["penalty"],
            "appeal": s["appeal"], "text": s["text"], "note": s.get("note", ""),
            "severity": s.get("severity", 0),
            "scores": sc,
        }
        records.append(rec)
        for k, v in sc.items():
            scores_by_mode.setdefault(k, []).append(v)
    elapsed = time.perf_counter() - t0
    return records, {
        "n": len(records),
        "elapsed": elapsed,
        "per_sample_ms": elapsed / max(1, len(records)) * 1000.0,
        "baseline_hits": baseline_hits,
    }


def family_stats(records: list[dict], policy: dict) -> list[dict]:
    """按风险家族统计召回，前端「六大对抗手段」一栏直接渲染。"""
    out = []
    for fam in LX.FAMILY_ORDER:
        rows = [r for r in records if r["label"] == 1 and r["family"] == fam]
        if not rows:
            continue
        caught = 0
        for r in rows:
            act, _ = EC.decide(r["scores"][policy["mode"]], r["tier"], policy)
            if act in ("block", "review"):
                caught += 1
        base_caught = sum(1 for r in rows if r["scores"]["baseline"] >= 0.5)
        out.append({
            "family": fam, "name": LX.FAMILIES[fam]["name"], "n": len(rows),
            "caught": caught, "recall": round(caught / len(rows), 4),
            "baseline_caught": base_caught,
            "baseline_recall": round(base_caught / len(rows), 4),
        })
    return out


def engine_stats(records: list[dict], policy: dict) -> list[dict]:
    out = []
    for eng in redteam.ENGINES:
        rows = [r for r in records if r["label"] == 1 and r["attack_type"] == eng["id"]]
        if not rows:
            continue
        caught = 0
        for r in rows:
            act, _ = EC.decide(r["scores"][policy["mode"]], r["tier"], policy)
            if act in ("block", "review"):
                caught += 1
        base_caught = sum(1 for r in rows if r["scores"]["baseline"] >= 0.5)
        out.append({
            "engine": eng["id"], "label": eng["label"], "tier": eng["tier"], "n": len(rows),
            "caught": caught, "recall": round(caught / len(rows), 4),
            "baseline_caught": base_caught,
            "baseline_recall": round(base_caught / len(rows), 4),
        })
    return out


def kpi(m: dict) -> dict:
    """只保留上报表要的字段（detail 不写进报告，避免 JSON 变成几 MB）。"""
    return {
        "recall": m["recall"], "fp_rate": m["fp_rate"], "precision": m["precision"],
        "tp": m["tp"], "fp": m["fp"], "fn": m["fn"], "tn": m["tn"],
        "review_load": m["review_load"], "review_gray": m["review_gray"],
        "review_legal": m["review_legal"], "review_cost": m["review_cost"],
        "net": m["net"], "net_wan": m["net_wan"], "breakdown": m["breakdown"],
    }


def main() -> int:
    bench = load_benchmark()
    records, perf = build_records(bench)
    os.makedirs(WEB, exist_ok=True)

    # ---------- A. 传统正则基线 ----------
    base_policy = {"mode": "baseline", "threshold": 0.5, "band": 0.0, "whitelist": False}
    m_base = EC.evaluate(records, base_policy)

    # ---------- B. 抗变体 + 豁免（默认策略） ----------
    vari_policy = dict(LX.DEFAULT_POLICY)
    m_vari = EC.evaluate(records, vari_policy)

    # ---------- C. 网格搜索 + 帕累托最优 ----------
    t0 = time.perf_counter()
    search = EC.grid_search(records)
    search_ms = (time.perf_counter() - t0) * 1000.0
    best = search["best"]
    best_policy = {"mode": best["mode"], "threshold": best["threshold"],
                   "band": best["band"], "whitelist": best["whitelist"]}
    m_best = EC.evaluate(records, best_policy)

    strategies = [
        {
            "id": "baseline_regex",
            "name": "传统正则词库",
            "desc": "命中即拦：不做归一化、不看上下文、不设人审分流",
            "policy": base_policy,
            "kpi": kpi(m_base),
            "tone": "bad",
        },
        {
            "id": "variant_aware",
            "name": "抗变体 + 上下文豁免",
            "desc": "L0 归一化 + L1 规则豁免 + L2 语义打分，默认参数（均衡 / 0.62 / 0.12）",
            "policy": vari_policy,
            "kpi": kpi(m_vari),
            "tone": "brand",
        },
        {
            "id": "pareto_best",
            "name": "帕累托最优人机协同",
            "desc": "900 组参数网格搜索，在「误杀 ≤8% 且召回 ≥85%」约束下取净损益最大",
            "policy": best_policy,
            "kpi": kpi(m_best),
            "tone": "ok",
        },
    ]

    deltas = {
        "recall_pp": round((m_vari["recall"] - m_base["recall"]) * 100, 2),
        "recall_pp_best": round((m_best["recall"] - m_base["recall"]) * 100, 2),
        "fp_pp": round((m_vari["fp_rate"] - m_base["fp_rate"]) * 100, 2),
        "fp_pp_best": round((m_best["fp_rate"] - m_base["fp_rate"]) * 100, 2),
        "net_wan": round(m_vari["net_wan"] - m_base["net_wan"], 3),
        "net_wan_best": round(m_best["net_wan"] - m_base["net_wan"], 3),
        "review_cost_wan": round(m_vari["review_cost"] / 10000.0, 4),
    }

    # 散点图只需要「形状」，不需要 3864 个精确点：按步长抽稀，
    # 但把前沿点、三组对照点和推荐点全部保留，保证图上标出来的东西一个不少。
    stride = max(1, len(search["points"]) // 700)
    keep = {json.dumps(p, sort_keys=True) for p in search["front"]}
    keep.add(json.dumps(best, sort_keys=True))
    cloud = []
    for i, p in enumerate(search["points"]):
        if i % stride and json.dumps(p, sort_keys=True) not in keep:
            continue
        cloud.append([p["mode"], p["threshold"], p["band"], 1 if p["whitelist"] else 0,
                      p["recall"], p["fp_rate"], round(p["net"] / 10000.0, 3), p["review_load"]])

    report = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "project": {
            "name": "PolicyWar · 灰产攻防实验室",
            "sub": "电商与内容风控红蓝对抗策略沙盒",
            "version": "1.0.0",
        },
        "dataset": {
            "n": bench["meta"]["n"], "n_gray": bench["meta"]["n_gray"],
            "n_legal": bench["meta"]["n_legal"], "n_rules": bench["meta"]["n_rules"],
            "n_l0": bench["meta"]["n_l0_variants"],
            "distribution": bench["meta"]["distribution"],
            "generated_at": bench["meta"]["generated_at"],
        },
        "engine": {
            "per_sample_ms": round(perf["per_sample_ms"], 3),
            "elapsed_ms": round(perf["elapsed"] * 1000, 1),
            "grid_ms": round(search_ms, 1),
            "n_points": search["n_points"],
            "n_front": len(search["front"]),
            "formula": EC.formula_text(),
            "econ": dict(LX.ECON),
            "l2": dict(LX.L2),
            "modes": {k: {kk: vv for kk, vv in v.items()} for k, v in LX.MODES.items()},
        },
        "strategies": strategies,
        "deltas": deltas,
        "families": family_stats(records, vari_policy),
        "engines": engine_stats(records, vari_policy),
        "pareto": {
            "points": [],  # 占位：全量点太大，改由 cloud 以紧凑数组给出
            "cloud": cloud,
            "cloud_stride": stride,
            "front": search["front"],
            "best": best,
            "constraint": search["constraint"],
            "note": ("cloud 是 %d 组参数里每隔 %d 组取一个（外加全部前沿点与推荐点）的紧凑样本；"
                     "元素顺序 [mode, threshold, band, whitelist, recall, fp_rate, net, review_load]。"
                     "全量点由 eval.py 现场重算，不落盘。" % (search["n_points"], stride)),
        },
        "acceptance": {
            "recall_gain_pp": deltas["recall_pp"],
            "recall_gain_target": 25.0,
            "recall_pass": deltas["recall_pp"] >= 25.0,
            "fp_rate": m_best["fp_rate"],
            "fp_target": 0.08,
            "fp_pass": m_best["fp_rate"] <= 0.08,
            "net_base": m_base["net_wan"],
            "net_best": m_best["net_wan"],
            "net_pass": m_best["net_wan"] > m_base["net_wan"],
        },
    }

    payload = json.dumps(report, ensure_ascii=False, indent=1)
    with open(REPORT_JSON, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(payload + "\n")
    # UMD 外壳：浏览器挂 window.__PW_REPORT__，Node 里 require() 拿到同一个对象。
    # 这样「报告与 JSON 逐字节一致」这件事可以被 tests.py 直接断言。
    with open(REPORT_JS, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("/* 由 eval.py 生成，与 eval_report.json 内容逐字节一致，请勿手改 */\n")
        fh.write("(function (root, factory) {\n")
        fh.write("  if (typeof module === 'object' && module.exports) { module.exports = factory(); }\n")
        fh.write("  else { root.__PW_REPORT__ = factory(); }\n")
        fh.write("}(typeof self !== 'undefined' ? self : this, function () {\n")
        fh.write("  return ")
        fh.write(payload)
        fh.write(";\n}));\n")

    # ---------- 终端报表 ----------
    def row(s):
        k = s["kpi"]
        return "%-22s %7.1f%% %7.1f%% %6d %10.3f %9.2f %6.1f" % (
            s["name"], k["recall"] * 100, k["fp_rate"] * 100, k["review_load"],
            k["net_wan"], k["review_cost"], k["precision"] * 100)

    print("=" * 96)
    print("PolicyWar · 三组策略实跑对照（%d 条样本：灰产 %d / 合法 %d）"
          % (report["dataset"]["n"], report["dataset"]["n_gray"], report["dataset"]["n_legal"]))
    print("=" * 96)
    print("%-22s %8s %8s %6s %10s %9s %6s" % ("策略", "召回", "误杀", "人审", "净损益(万/天)", "人审成本", "准确"))
    print("-" * 96)
    for s in strategies:
        print(row(s))
    print("-" * 96)
    print("召回提升 %+.1fpp（目标 ≥ +25pp，%s）"
          % (deltas["recall_pp"], "PASS" if report["acceptance"]["recall_pass"] else "FAIL"))
    print("误杀率 %.1f%%（目标 ≤ 8%%，%s）"
          % (m_best["fp_rate"] * 100, "PASS" if report["acceptance"]["fp_pass"] else "FAIL"))
    print("净损益 %.3f → %.3f 万元/天（%+.3f，%s）"
          % (m_base["net_wan"], m_best["net_wan"], deltas["net_wan_best"],
             "PASS" if report["acceptance"]["net_pass"] else "FAIL"))
    print("-" * 96)
    print("帕累托前沿 %d 点 / 共搜索 %d 组参数（%.0f ms）；推荐点：%s · 阈值 %.2f · 带宽 %.2f · 白名单 %s"
          % (len(search["front"]), search["n_points"], search_ms, best["mode"],
             best["threshold"], best["band"], "开" if best["whitelist"] else "关"))
    print("单条检测耗时 %.3f ms（120 条合计 %.1f ms）"
          % (perf["per_sample_ms"], perf["elapsed"] * 1000))
    print("-" * 96)
    print("%-14s %5s %7s %7s | %-14s %5s %7s %7s"
          % ("风险家族", "样本", "本系统", "基线", "对抗手法", "样本", "本系统", "基线"))
    for f, e in zip(report["families"], report["engines"]):
        print("%-14s %5d %6.1f%% %6.1f%% | %-14s %5d %6.1f%% %6.1f%%"
              % (f["name"][:12], f["n"], f["recall"] * 100, f["baseline_recall"] * 100,
                 e["label"][:12], e["n"], e["recall"] * 100, e["baseline_recall"] * 100))
    print("=" * 96)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
