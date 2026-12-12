# -*- coding: utf-8 -*-
"""PolicyWar · 经营损益模型 + 帕累托前沿搜索。

这个文件回答的是策略 PM 每天要答的那个问题：
**「多拦一条灰产让你少赔多少，多误杀一个好商家让你少赚多少，两边加起来的净额是多少。」**

公式全部显式、可审计、可在前端一比一复述：

    拦截灰产：      + 避免的处罚  + GMV×退款损失率  − GMV×佣金率
    漏放灰产：      − 处罚        − GMV×退款损失率  + GMV×佣金率
    误杀好商家：    − GMV×GMV流失率  − 申诉处理成本
    人审一条：      − 单条人审成本  − GMV×延迟转化损失

一句话版本（README 与页脚同款）：

    净损益 = 避免的监管与客诉损失 − 误杀优质商家 GMV 损失 − 申诉成本 − 人审成本

设计上刻意把「人审」当成一等公民：它不是兜底，而是一种**有单价、有准确率、
有延迟损失的生产资源**。这也是本项目与「词库 + 黑名单」方案的分水岭 ——
后者根本没有「单位成本」这个概念，所以永远不会算出带宽应该开多大。
"""

from __future__ import annotations

from . import lexicon as LX

ECON = LX.ECON


# ---------------------------------------------------------------------------
# 决策：分数 + 商家信用 → 处置动作
# ---------------------------------------------------------------------------
def decide(score: float, tier: str, policy: dict, econ: dict | None = None) -> tuple[str, str]:
    """返回 (动作, 说明)。动作 ∈ block / review / pass。

    白名单不是「免死金牌」，而是「降一档处置」：
        block → review，review → pass。
    且分数超过 ``whitelist_ceiling``（0.88）时不再降档 —— 大店卖假货照样下架。
    这条设计价值在于：它把「店铺信用」和「内容风险」拆成两个正交维度，
    而不是让信用分直接盖掉风险分（那是 2021 年后各家平台都踩过的坑）。
    """
    econ = econ or ECON
    threshold = float(policy["threshold"])
    band = float(policy["band"])
    action, note = "pass", "低于人审带宽"
    if score >= threshold:
        action, note = "block", "命中拦截线"
    elif score >= threshold - band:
        action, note = "review", "落入灰区，转人审"

    if policy.get("whitelist") and tier in ("S", "A") and score < LX.L2["whitelist_ceiling"]:
        if action == "block":
            return "review", "高信用商家白名单：拦截降档为送审"
        if action == "review":
            return "pass", "高信用商家白名单：送审降档为放行"
    return action, note


# ---------------------------------------------------------------------------
# 单条样本的经济学
# ---------------------------------------------------------------------------
def item_impact(label: int, gmv: float, penalty: float, appeal: float,
                action: str, econ: dict | None = None) -> dict:
    """一条样本在给定动作下的净损益（元/天），并给出可加总的拆分。

    拆分口径（``net = avoided − incurred + commission − gmv_lost − appeal_cost − review_cost``
    恒成立，tests.py 会验这条恒等式）：

    * ``avoided``    —— 因为拦截/复核而避免的处罚与退款损失；
    * ``incurred``   —— 仍然实际承担的处罚与退款损失（人审没拦住的残余）；
    * ``commission`` —— 佣金收支：商品卖出才算平台的收入，被拦截则是负的；
    * ``gmv_lost``   —— 因误杀/延迟损失的 GMV 折算；
    * ``appeal_cost``—— 商家申诉处理成本；
    * ``review_cost``—— 人工复核单成本。

    人审用「期望值」记账：90% 准确率意味着 10% 的概率按漏放结算，
    所以一条灰产送审的净额是 ``0.9×避免 − 0.1×承担 − 佣金 − 成本 − 延迟损失``。
    """
    e = econ or ECON
    take = gmv * e["take_rate"]
    if label == 1:
        gain = penalty * e["penalty_recovery"] + gmv * e["fn_refund_loss"]
        if action == "block":
            return {"net": gain - take, "avoided": gain, "incurred": 0.0,
                    "commission": -take, "gmv_lost": 0.0, "appeal_cost": 0.0, "review_cost": 0.0}
        if action == "review":
            rc = e["review_catch"]
            loss = gmv * e["review_latency_loss"]
            return {"net": gain * rc - gain * (1 - rc) - take - e["review_cost"] - loss,
                    "avoided": gain * rc, "incurred": gain * (1 - rc),
                    "commission": -take, "gmv_lost": loss, "appeal_cost": 0.0,
                    "review_cost": e["review_cost"]}
        # 漏放：处罚照赔、退款照退，佣金照赚
        return {"net": -gain + take, "avoided": 0.0, "incurred": gain,
                "commission": take, "gmv_lost": 0.0, "appeal_cost": 0.0, "review_cost": 0.0}
    # 合法商家
    if action == "block":
        loss = gmv * e["fp_gmv_loss"]
        appeal_cost = max(appeal, e["appeal_cost_floor"])
        return {"net": -loss - appeal_cost, "avoided": 0.0, "incurred": 0.0,
                "commission": 0.0, "gmv_lost": loss, "appeal_cost": appeal_cost,
                "review_cost": 0.0}
    if action == "review":
        loss = gmv * e["review_latency_loss"]
        return {"net": take - e["review_cost"] - loss, "avoided": 0.0, "incurred": 0.0,
                "commission": take, "gmv_lost": loss, "appeal_cost": 0.0,
                "review_cost": e["review_cost"]}
    return {"net": take, "avoided": 0.0, "incurred": 0.0, "commission": take,
            "gmv_lost": 0.0, "appeal_cost": 0.0, "review_cost": 0.0}


# ---------------------------------------------------------------------------
# 全量评估
# ---------------------------------------------------------------------------
def evaluate(records: list[dict], policy: dict, econ: dict | None = None) -> dict:
    """对一批带分数的样本执行策略，返回 KPI + 明细（明细供 Bad Case 抽屉用）。"""
    e = econ or ECON
    n_gray = sum(1 for r in records if r["label"] == 1)
    n_legal = len(records) - n_gray
    tp = fp = fn = tn = 0
    review_gray = review_legal = 0
    net = 0.0
    agg = {"avoided": 0.0, "incurred": 0.0, "commission": 0.0,
           "review_cost": 0.0, "gmv_lost": 0.0, "appeal_cost": 0.0}
    detail = []
    for r in records:
        score = r["scores"][policy["mode"]]
        action, note = decide(score, r.get("tier", "B"), policy, e)
        imp = item_impact(r["label"], r["gmv"], r.get("penalty", 0.0), r.get("appeal", 0.0), action, e)
        net += imp["net"]
        for k in agg:
            agg[k] += imp[k]
        if r["label"] == 1:
            if action == "block":
                tp += 1
            elif action == "review":
                tp += 1
                review_gray += 1
            else:
                fn += 1
        else:
            if action == "block":
                fp += 1
            elif action == "review":
                review_legal += 1
            else:
                tn += 1
        detail.append({
            "id": r["id"], "label": r["label"], "tier": r.get("tier", "B"),
            "score": score, "action": action, "note": note,
            "impact": round(imp["net"], 2), "gmv": r["gmv"],
        })
    review_load = review_gray + review_legal
    return {
        "policy": dict(policy),
        "recall": round(tp / n_gray, 4) if n_gray else 0.0,
        "fp_rate": round(fp / n_legal, 4) if n_legal else 0.0,
        "precision": round(tp / (tp + fp), 4) if (tp + fp) else 0.0,
        "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "n_gray": n_gray, "n_legal": n_legal,
        "review_load": review_load, "review_gray": review_gray, "review_legal": review_legal,
        "review_cost": round(review_load * e["review_cost"], 2),
        "net": round(net, 2),
        "net_wan": round(net / 10000.0, 3),
        "breakdown": {k: round(v, 2) for k, v in agg.items()},
        "detail": detail,
    }


# ---------------------------------------------------------------------------
# 帕累托前沿
# ---------------------------------------------------------------------------
def dominates(a: dict, b: dict) -> bool:
    """a 是否支配 b：误杀不更高、净损益不更低，且至少一项严格更好。"""
    no_worse = a["fp_rate"] <= b["fp_rate"] and a["net"] >= b["net"]
    better = a["fp_rate"] < b["fp_rate"] or a["net"] > b["net"]
    return no_worse and better


def pareto_front(points: list[dict]) -> list[dict]:
    """按 (误杀率↓, 净损益↑) 求非支配集，按误杀率升序返回。

    注意：影响面完全相同的参数组合（比如带宽从 0.10 拖到 0.40，但没有样本落进
    新增的灰区）会在前沿上重叠成同一个点。这里按 (误杀率, 净损益) 去重，
    只保留参数最简单（带宽最小、阈值最靠中）的那一个 —— 否则前端图上会出现
    十几根一模一样、只差一个滑块的「前沿」，看着像 bug。
    """
    front = []
    for p in points:
        if any(dominates(q, p) for q in points if q is not p):
            continue
        front.append(p)
    seen = {}
    for p in front:
        key = (round(p["fp_rate"], 4), round(p["net"], 2))
        cur = seen.get(key)
        if cur is None or (p["band"], p["threshold"]) < (cur["band"], cur["threshold"]):
            seen[key] = p
    front = list(seen.values())
    front.sort(key=lambda p: (p["fp_rate"], -p["net"]))
    return front


def grid_search(records: list[dict], grid: dict | None = None, econ: dict | None = None) -> dict:
    """网格搜索全部策略组合，返回全量点、帕累托前沿与推荐点。"""
    g = grid or LX.GRID
    e = econ or ECON
    points = []
    for mode in g["mode"]:
        for th in g["threshold"]:
            for band in g["band"]:
                if band > th:          # 带宽超过阈值时，灰区会一路吃到 0 分，无意义
                    continue
                for wl in g["whitelist"]:
                    pol = {"mode": mode, "threshold": th, "band": band, "whitelist": wl}
                    m = evaluate(records, pol, e)
                    points.append({
                        "mode": mode, "threshold": th, "band": band, "whitelist": wl,
                        "recall": m["recall"], "fp_rate": m["fp_rate"], "net": m["net"],
                        "net_wan": m["net_wan"], "review_load": m["review_load"],
                        "review_cost": m["review_cost"], "precision": m["precision"],
                        "tp": m["tp"], "fp": m["fp"], "fn": m["fn"],
                    })
    front = pareto_front(points)
    feasible = [p for p in front
                if p["fp_rate"] <= g["max_fp_rate"] and p["recall"] >= g["min_recall"]]
    pool = feasible or [p for p in points
                        if p["fp_rate"] <= g["max_fp_rate"] and p["recall"] >= g["min_recall"]]
    best = max(pool, key=lambda p: p["net"]) if pool else max(points, key=lambda p: p["net"])
    return {
        "points": points,
        "front": front,
        "best": best,
        "constraint": {"max_fp_rate": g["max_fp_rate"], "min_recall": g["min_recall"]},
        "n_points": len(points),
    }


# ---------------------------------------------------------------------------
# 公式说明（前端公式卡片直接渲染这些行）
# ---------------------------------------------------------------------------
FORMULA_LINES = [
    ("拦截灰产", "+ 避免处罚 + GMV×{fn_refund_loss:.2f} − GMV×{take_rate:.3f}"),
    ("漏放灰产", "− 处罚 − GMV×{fn_refund_loss:.2f} + GMV×{take_rate:.3f}"),
    ("误杀好商家", "− GMV×{fp_gmv_loss:.2f} − max(申诉成本, {appeal_cost_floor:.0f})"),
    ("送人审一条", "× {review_catch:.2f} 期望值 − {review_cost:.2f} 元 − GMV×{review_latency_loss:.3f}"),
]


def formula_text(econ: dict | None = None) -> list[dict]:
    e = econ or ECON
    return [{"title": t, "expr": expr.format(**e)} for t, expr in FORMULA_LINES]
