"""数据集质量体检：给出可执行的结论，而不是一堆指标。

真实项目里，数据集交付前要回答五个问题：
1. 标准一致吗？（Kappa 够不够）
2. 有重复吗？
3. 标签均衡吗？
4. 测试集真的没用过吗？（泄漏检查）
5. 边界样本留了吗？（全对的数据集没有评测价值）
"""
from __future__ import annotations

from collections import Counter

from .agreement import cohen_kappa, confusion, krippendorff_alpha, percent_agreement
from .sampling import balance_report, fingerprint, near_duplicate_groups


def audit(rows: list[dict], label_key: str = "label",
          annotator_keys: tuple[str, ...] = (), text_key: str = "text") -> dict:
    """rows: [{"text":..., "label":..., "annotator_a":..., "annotator_b":...}, ...]"""
    n = len(rows)
    report: dict = {"n": n, "issues": [], "warnings": [], "pass": True}

    if n == 0:
        report["pass"] = False
        report["issues"].append("数据集为空")
        return report

    # ① 标签分布
    bal = balance_report(rows, label_key)
    report["balance"] = bal
    if bal["imbalance_warning"]:
        report["warnings"].append(
            f"标签分布不均：{max(bal['share'].values()):.0%} 的样本集中在同一个标签，评测结果会失真")

    # ② 重复
    fps = Counter(fingerprint(r[text_key]) for r in rows)
    dups = {k: v for k, v in fps.items() if v > 1}
    report["duplicates"] = {"groups": len(dups), "extra_rows": sum(v - 1 for v in dups.values())}
    if dups:
        report["issues"].append(f"有 {len(dups)} 组完全重复样本，多出 {sum(v-1 for v in dups.values())} 条")

    # ③ 近似重复
    nd = near_duplicate_groups(rows, text_key, threshold=0.85)
    report["near_duplicates"] = {"groups": len(nd), "details": [[rows[i]["text"][:32] for i in g] for g in nd[:3]]}
    if nd:
        report["warnings"].append(f"有 {len(nd)} 组近似重复（同义改写），建议合并或明确保留理由")

    # ④ 一致性
    if len(annotator_keys) >= 2:
        a = [r.get(annotator_keys[0]) for r in rows]
        b = [r.get(annotator_keys[1]) for r in rows]
        valid = [(x, y) for x, y in zip(a, b) if x is not None and y is not None]
        if valid:
            va = [x for x, _ in valid]
            vb = [y for _, y in valid]
            k = cohen_kappa(va, vb)
            alpha = krippendorff_alpha([[x, y] for x, y in valid])
            report["agreement"] = {
                "n": len(valid), "kappa": k["kappa"], "alpha": alpha,
                "percent": percent_agreement(va, vb),
                "interpretation": k["interpretation"],
                "confusion": confusion(va, vb),
                "disagreed": [{"text": r[text_key][:50], "a": x, "b": y}
                              for r, (x, y) in zip(rows, zip(a, b))
                              if x is not None and y is not None and x != y][:10],
            }
            if k["kappa"] is not None and k["kappa"] < 0.6:
                report["issues"].append(
                    f"标注一致性 Kappa={k['kappa']}（{k['interpretation']}），低于 0.6 的训练/评测可用线")
            elif k["kappa"] is not None and k["kappa"] < 0.8:
                report["warnings"].append(
                    f"Kappa={k['kappa']}（{k['interpretation']}），建议就分歧样本开会统一标准")
    else:
        report["agreement"] = None
        report["warnings"].append("没有标注者交叉信息，无法计算一致性——真实标注项目必须至少双人标同一批")

    # ⑤ 单标签塌陷
    labels = Counter(str(r.get(label_key)) for r in rows)
    if len(labels) == 1:
        report["issues"].append("所有样本同一个标签：这样的数据集测不出任何区分度")

    # ⑥ 空文本
    empties = sum(1 for r in rows if not str(r.get(text_key, "")).strip())
    if empties:
        report["issues"].append(f"{empties} 条样本正文为空")
    report["empty_rows"] = empties

    report["pass"] = len(report["issues"]) == 0
    report["verdict"] = ("可交付" if report["pass"] and not report["warnings"]
                         else "可交付但有风险" if report["pass"]
                         else "需返工")
    return report


def leakage_check(train: list[dict], test: list[dict], text_key: str = "text") -> dict:
    """训练/测试泄漏：同一段文本（或近似改写）同时出现在两边，测试分数就是假的。"""
    train_fp = {fingerprint(t[text_key]) for t in train}
    overlap = [t for t in test if fingerprint(t[text_key]) in train_fp]
    nd = []
    if not overlap and test and train:
        # 近似检查：只抽样比对，避免 O(n²) 在大集上过慢
        sample = test[: min(200, len(test))]
        idx = {fingerprint(t[text_key]): t for t in train}
        groups = near_duplicate_groups(train[:400] + sample, text_key, threshold=0.9)
        n_train = min(400, len(train))
        for g in groups:
            if any(i < n_train for i in g) and any(i >= n_train for i in g):
                nd.append([train[i]["text"][:40] if i < n_train else sample[i - n_train]["text"][:40] for i in g])
    return {"exact_overlap": len(overlap), "exact_examples": [o[text_key][:50] for o in overlap[:5]],
            "near_overlap": len(nd), "near_examples": nd[:3],
            "pass": not overlap and not nd}


def coverage_gaps(rows: list[dict], spec_dimensions: list[str],
                  row_dims_key: str | None = "dims") -> dict:
    """规格里定义的维度，在数据里有没有被覆盖到（是否每个维度都有非零等级）。

    row_dims_key=None 表示维度直接就是行的一级字段（如 {citation: 1, risk: 2}）。
    """
    present: dict[str, set] = {d: set() for d in spec_dimensions}
    for r in rows:
        src = r if row_dims_key is None else (r.get(row_dims_key) or {})
        for dim, lv in src.items():
            if dim in present and lv is not None and str(lv).strip() != "":
                present[dim].add(str(lv))
    gaps = {d: sorted(v) for d, v in present.items() if len(v) < 2}
    missing = [d for d, v in present.items() if not v]
    return {"per_dimension_levels": {d: sorted(v) for d, v in present.items()},
            "single_level_dims": list(gaps),
            "uncovered_dims": missing,
            "pass": not gaps and not missing}
