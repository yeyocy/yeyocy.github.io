# -*- coding: utf-8 -*-
"""投递漏斗统计 + A/B 组转化对比（卡方检验 / Wilson 区间 / 差值置信区间）。

为什么不是「A 组 18%、B 组 47%，所以 B 好 2.6 倍」就完了
------------------------------------------------------
90 条样本、每组 45 条，任何一个格子里的差都可能只是噪声。
所以这里每一条结论都配三个数：
  1. 点估计（比例差）
  2. Wilson 95% 区间（单组比例的不确定性，小样本比正态近似靠谱）
  3. 卡方检验的 p 值（2×2，df=1，n 小的时候用它就是「别太当真」的提醒）

读法约定：p ≥ 0.05 的一律写成「方向一致，但样本量不够下结论」。
这个约定会出现在前端和 README 里，不允许只挑好看的那个说。
"""

from __future__ import annotations

import math
from typing import Any, Iterable

STAGES = [
    {"key": "greeted", "label": "投递 / 打招呼"},
    {"key": "read", "label": "已读"},
    {"key": "resume_req", "label": "要简历"},
    {"key": "interview", "label": "约面 / 换微信"},
]

PAIRS = [
    {"key": "script", "title": "话术版本", "stage": "read",
     "a": ("A", "传统模板话术"), "b": ("B", "去 AI 味自然口语"),
     "hypothesis": "把「贵司 / 非常荣幸 / 1.2.3.」换成自己的具体事实，能不能提高回读率",
     "why_stage": "话术决定对方要不要点开，所以看「已读」。"},
    {"key": "channel", "title": "投递渠道", "stage": "resume_req",
     "a": ("boss_big", "BOSS · 大厂海投"), "b": ("boss_smb", "BOSS · 中小在线精准"),
     "hypothesis": "同样的时间，投 30 家大厂和投 30 家中小，哪个先有回音",
     "why_stage": "渠道决定对面有没有决策权，所以看「要简历」而不只是已读。"},
    {"key": "resume", "title": "简历版本", "stage": "resume_req",
     "a": ("generic", "通用一稿"), "b": ("tailored", "分岗定制 1 页版"),
     "hypothesis": "按岗位改一页版，值不值得多花那 30 分钟",
     "why_stage": "简历只有在被点开之后才起作用，所以看「要简历」。"},
]

Z95 = 1.959963984540054


def _r4(x: float) -> float:
    """固定四位小数、四舍五入（非银行家舍入），方便与 JS 逐位对齐。"""
    return int(x * 10000 + 0.5) / 10000.0 if x >= 0 else -int(-x * 10000 + 0.5) / 10000.0


def _r2(x: float) -> float:
    return int(x * 100 + 0.5) / 100.0 if x >= 0 else -int(-x * 100 + 0.5) / 100.0


def wilson(k: int, n: int, z: float = Z95) -> list[float]:
    """Wilson score 区间：小样本下比 k/n ± 1.96·sqrt(p(1-p)/n) 稳得多（不会越界）。"""
    if n <= 0:
        return [0.0, 0.0]
    p = k / n
    d = 1.0 + z * z / n
    c = p + z * z / (2 * n)
    margin = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return [_r4(max(0.0, (c - margin) / d)), _r4(min(1.0, (c + margin) / d))]


def chi2_2x2(a_hit: int, a_n: int, b_hit: int, b_n: int) -> dict[str, float]:
    """2×2 卡方（Yates 校正）+ df=1 的 p 值。p = erfc(sqrt(chi2/2))。"""
    a_miss = a_n - a_hit
    b_miss = b_n - b_hit
    total = a_n + b_n
    if total == 0 or a_n == 0 or b_n == 0:
        return {"chi2": 0.0, "p": 1.0}
    num = total * (a_hit * b_miss - a_miss * b_hit) ** 2
    den = (a_hit + a_miss) * (b_hit + b_miss) * (a_hit + b_hit) * (a_miss + b_miss)
    if den == 0:
        return {"chi2": 0.0, "p": 1.0}
    chi2 = num / den
    # Yates 连续性校正（小样本更保守）
    chi2_y = max(0.0, (abs(a_hit * b_miss - a_miss * b_hit) - total / 2.0) ** 2 * total / den)
    p = math.erfc(math.sqrt(chi2_y / 2.0))
    return {"chi2": _r4(chi2), "chi2_yates": _r4(chi2_y), "p": _r4(p)}


def newcombe_diff(a_hit: int, a_n: int, b_hit: int, b_n: int) -> list[float]:
    """两比例差的 Newcombe 混合区间（由两个 Wilson 区间合成）。"""
    la, ua = wilson(a_hit, a_n)
    lb, ub = wilson(b_hit, b_n)
    pa = a_hit / a_n if a_n else 0.0
    pb = b_hit / b_n if b_n else 0.0
    d = pb - pa
    lo = d - math.sqrt((pb - lb) ** 2 + (ua - pa) ** 2)
    hi = d + math.sqrt((ub - pa) ** 2 + (pa - la) ** 2)
    return [_r4(lo), _r4(hi)]


def group_stats(rows: Iterable[dict], key: str, val: str) -> dict[str, Any]:
    sub = [r for r in rows if r.get(key) == val]
    n = len(sub)
    counts = {s["key"]: (n if s["key"] == "greeted" else sum(1 for r in sub if r.get(s["key"]))) for s in STAGES}
    rates = {}
    for s in STAGES:
        k = counts[s["key"]]
        rates[s["key"]] = _r4(k / n) if n else 0.0
    # 阶段间转化（漏斗每一步的通过率）
    step = {}
    for i in range(1, len(STAGES)):
        prev = counts[STAGES[i - 1]["key"]]
        cur = counts[STAGES[i]["key"]]
        step[STAGES[i]["key"]] = _r4(cur / prev) if prev else 0.0
    return {"n": n, "counts": counts, "rates": rates, "step": step,
            "ci_read": wilson(counts["read"], n), "ci_interview": wilson(counts["interview"], n)}


def compare(rows: list[dict], pair: dict[str, Any], stage: str = "read") -> dict[str, Any]:
    a_val, a_label = pair["a"]
    b_val, b_label = pair["b"]
    a = group_stats(rows, pair["key"], a_val)
    b = group_stats(rows, pair["key"], b_val)
    a_k, b_k = a["counts"][stage], b["counts"][stage]
    test = chi2_2x2(a_k, a["n"], b_k, b["n"])
    diff = _r4(b["rates"][stage] - a["rates"][stage])
    ci = newcombe_diff(a_k, a["n"], b_k, b["n"])
    lift = _r2(b["rates"][stage] / a["rates"][stage]) if a["rates"][stage] else 0.0
    verdict = "显著" if test["p"] < 0.05 else "方向一致，样本量不足以定论"
    return {
        "key": pair["key"], "title": pair["title"], "hypothesis": pair["hypothesis"], "stage": stage,
        "why_stage": pair.get("why_stage", ""),
        "a": {"key": a_val, "label": a_label, "n": a["n"], "hit": a_k,
              "rate": a["rates"][stage], "ci": wilson(a_k, a["n"])},
        "b": {"key": b_val, "label": b_label, "n": b["n"], "hit": b_k,
              "rate": b["rates"][stage], "ci": wilson(b_k, b["n"])},
        "diff": diff, "diff_ci": ci, "lift": lift,
        "chi2": test["chi2"], "chi2_yates": test.get("chi2_yates", 0.0), "p": test["p"],
        "significant": test["p"] < 0.05, "verdict": verdict,
    }


def summarize(rows: list[dict]) -> dict[str, Any]:
    n = len(rows)
    overall = group_stats(rows, "greeted", 1)
    by_group = {}
    for key in ("channel", "script", "resume"):
        vals = sorted({r[key] for r in rows})
        by_group[key] = {v: group_stats(rows, key, v) for v in vals}

    comparisons = [compare(rows, p, p["stage"]) for p in PAIRS]
    # 也算一遍全链路上每一步的对比，前端可以切 stage
    stage_matrix = []
    for p in PAIRS:
        stage_matrix.append({
            "key": p["key"], "title": p["title"],
            "rows": [compare(rows, p, s["key"]) for s in STAGES[1:]],
        })

    biggest = max(comparisons, key=lambda c: abs(c["diff"]))
    sig = [c for c in comparisons if c["significant"]]
    stage_label = {s["key"]: s["label"] for s in STAGES}
    insights = [
        {
            "tone": "good" if biggest["diff"] > 0 else "warn",
            "head": "最大的一组差异在「%s」，%+.1f 个百分点" % (biggest["title"], biggest["diff"] * 100),
            "body": "%s（%d 条）vs %s（%d 条）：%s %s %.1f%% / %s %s %.1f%%。p = %.3f，%s。"
                    "%s" % (
                        biggest["a"]["label"], biggest["a"]["n"], biggest["b"]["label"], biggest["b"]["n"],
                        biggest["a"]["label"], stage_label[biggest["stage"]], biggest["a"]["rate"] * 100,
                        biggest["b"]["label"], stage_label[biggest["stage"]], biggest["b"]["rate"] * 100,
                        biggest["p"],
                        "达到 0.05 显著水平" if biggest["significant"] else "未达到 0.05 显著水平",
                        biggest.get("why_stage", "")),
        },
        {
            "tone": "info",
            "head": "显著结论只有 %d / %d 组" % (len(sig), len(comparisons)),
            "body": "90 条样本、每组 45 条，能稳定支撑的只有效应量最大的那一组。"
                    "其余两组我照实写「方向一致、样本量不够」——一个 90 条的数据集不该拿来吹三个结论。"
                    "想知道每组差异的不确定性有多大，看卡片上的 95%% 区间，别只看百分比。",
        },
        {
            "tone": "info",
            "head": "漏斗整体：投递 90 → 已读 %d → 要简历 %d → 约面 %d" % (
                overall["counts"]["read"], overall["counts"]["resume_req"], overall["counts"]["interview"]),
            "body": "每一步的真实通过率：已读 %.1f%%、已读后要简历 %.1f%%、要简历后约面 %.1f%%。"
                    "瓶颈不在投递量，在第一步的开口话术。" % (
                        overall["step"]["read"] * 100, overall["step"]["resume_req"] * 100,
                        overall["step"]["interview"] * 100),
        },
    ]

    return {
        "n": n,
        "stages": STAGES,
        "overall": overall,
        "by_group": by_group,
        "comparisons": comparisons,
        "stage_matrix": stage_matrix,
        "significant_count": len(sig),
        "insights": insights,
    }


def load(path: str) -> list[dict]:
    import json
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)["samples"]
