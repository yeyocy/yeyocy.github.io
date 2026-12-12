"""标注一致性：Cohen's Kappa / Krippendorff's Alpha / 百分比一致。

为什么必须算这个：招聘方判断一个人是不是真做过数据标注，
最直接的问法是「你的标注一致性怎么保证、Kappa 多少」。
只交一份标注表、没有一致性指标，等于没做过。
"""
from __future__ import annotations

from collections import Counter
from itertools import combinations


def cohen_kappa(a: list, b: list) -> dict:
    """两个标注者、同一批样本的 Cohen's Kappa。"""
    if len(a) != len(b):
        raise ValueError("两个标注序列长度必须相同")
    n = len(a)
    if n == 0:
        return {"kappa": None, "n": 0, "po": None, "pe": None}

    po = sum(1 for x, y in zip(a, b) if x == y) / n
    ca, cb = Counter(a), Counter(b)
    labels = set(ca) | set(cb)
    pe = sum((ca[l] / n) * (cb[l] / n) for l in labels)

    if pe >= 1.0:
        kappa = 1.0 if po >= 1.0 else 0.0
    else:
        kappa = (po - pe) / (1 - pe)

    return {"kappa": round(kappa, 4), "n": n, "po": round(po, 4), "pe": round(pe, 4),
            "interpretation": interpret(kappa)}


def interpret(k: float) -> str:
    """Landis & Koch 的常用分档，但措辞按实际项目习惯。"""
    if k < 0:
        return "低于随机（标注标准有问题）"
    if k < 0.20:
        return "极低（标准不清）"
    if k < 0.40:
        return "偏低（需重写 rubric）"
    if k < 0.60:
        return "中等（可继续但需讨论分歧）"
    if k < 0.80:
        return "较高（可用于训练/评测）"
    return "很高（可直接发布）"


def krippendorff_alpha(matrix: list[list], level: str = "nominal") -> float | None:
    """Krippendorff's Alpha（nominal）。matrix: 每个单元是一个标注者列表，None 表示缺失。

    支持任意标注者数量、任意缺失——这是它比 Cohen's Kappa 更适合真实标注场景的原因。
    """
    units = [[v for v in unit if v is not None] for unit in matrix]
    units = [u for u in units if len(u) >= 2]
    if not units:
        return None

    # 观测到的分歧
    do_num = 0.0
    do_den = 0
    for u in units:
        m = len(u)
        pairs = list(combinations(range(m), 2))
        for i, j in pairs:
            do_num += 0 if u[i] == u[j] else 1
        do_den += len(pairs)
    do = do_num / do_den if do_den else 0.0

    # 期望分歧（基于全体边际分布）
    all_vals = [v for u in units for v in u]
    counts = Counter(all_vals)
    n_total = len(all_vals)
    if n_total < 2:
        return None
    de = 1 - sum((c / n_total) ** 2 for c in counts.values())

    if de == 0:
        return 1.0 if do == 0 else 0.0
    return round(1 - do / de, 4)


def percent_agreement(a: list, b: list) -> float:
    if not a:
        return 0.0
    return round(sum(1 for x, y in zip(a, b) if x == y) / len(a), 4)


def confusion(a: list, b: list) -> dict[str, dict[str, int]]:
    """a 为人工金标，b 为模型/另一人预测。"""
    out: dict[str, dict[str, int]] = {}
    for x, y in zip(a, b):
        out.setdefault(str(x), {}).setdefault(str(y), 0)
        out[str(x)][str(y)] += 1
    return out


def cohen_kappa_multi(annotations: list[list]) -> dict:
    """多人标注：返回两两 Kappa 与均值（超过 2 人时的实用做法）。"""
    n_ann = len(annotations)
    if n_ann < 2:
        return {"pairs": [], "mean_kappa": None}
    pairs = []
    for i, j in combinations(range(n_ann), 2):
        r = cohen_kappa(annotations[i], annotations[j])
        pairs.append({"a": i, "b": j, "kappa": r["kappa"], "po": r["po"]})
    vals = [p["kappa"] for p in pairs if p["kappa"] is not None]
    return {"pairs": pairs, "mean_kappa": round(sum(vals) / len(vals), 4) if vals else None}
