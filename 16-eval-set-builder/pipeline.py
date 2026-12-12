"""完整流水线演示：规格校验 → 质检 → 一致性 → 切分 → 泄漏检查 → 导出任务单。

运行：python pipeline.py
产物全部写到 out/ 下，可逐份打开查看。
"""
from __future__ import annotations

import json
import pathlib

from evalset import (DatasetSpec, audit, cohen_kappa, coverage_gaps,
                     leakage_check, split, to_csv_template, to_jsonl, to_markdown,
                     validate_submission)
from evalset.agreement import cohen_kappa_multi, interpret, krippendorff_alpha

ROOT = pathlib.Path(__file__).parent
OUT = ROOT / "out"
DIMS = ["citation", "conclusion", "risk", "overreach"]


def section(title: str) -> None:
    print("\n" + "=" * 66)
    print(title)
    print("=" * 66)


def main():
    OUT.mkdir(exist_ok=True)

    # ── ① 规格校验 ────────────────────────────────────
    section("① 规格校验（rubric 是否可执行）")
    spec = DatasetSpec.load(ROOT / "specs" / "legal_qa_risk.json")
    errs = spec.validate()
    cov = spec.coverage_score()
    print(f"规格：{spec.name} v{spec.version}")
    print(f"维度：{len(spec.dimensions)} 个｜标注人数：{spec.annotator_count}｜目标规模：{spec.target_size}")
    print(f"完备度：{cov['passed']}/{cov['total']} = {cov['score']:.0%}")
    for k, v in cov["checks"].items():
        print(f"  {'✓' if v else '✗'} {k}")
    print(f"校验结果：{'通过' if not errs else '有 ' + str(len(errs)) + ' 项问题'}")
    for e in errs:
        print("  !", e)

    (OUT / "spec_report.json").write_text(json.dumps(
        {"spec": spec.to_dict(), "errors": errs, "coverage": cov},
        ensure_ascii=False, indent=1), encoding="utf-8")

    # ── ② 载入数据 & 质检 ────────────────────────────
    section("② 数据集质检（重复 / 分布 / 空值）")
    demo = json.loads((ROOT / "data" / "demo_rows.json").read_text(encoding="utf-8"))
    rows = demo["rows"]
    print(f"载入 {len(rows)} 条｜来源：{demo['_meta']['source']}（合成演示）")

    # audit 针对单标签场景设计，这里四维数据用 coverage_gaps + 手工分布
    dim_cells = []
    for r in rows:
        dim_cells.append({d: r.get(f"{d}__A") for d in DIMS})
    gaps = coverage_gaps(dim_cells, DIMS, row_dims_key=None)
    print(f"\n维度覆盖：{'完整' if gaps['pass'] else '有缺口（某维度只有单一等级，测不出区分度）'}")
    for d, lvs in gaps["per_dimension_levels"].items():
        print(f"  {d:12s} 出现等级 {lvs}")

    # ── ③ 标注一致性 ────────────────────────────────
    section("③ 标注一致性（双人交叉标注）")
    report = {}
    for d in DIMS:
        a = [r[f"{d}__A"] for r in rows]
        b = [r[f"{d}__B"] for r in rows]
        k = cohen_kappa(a, b)
        alpha = krippendorff_alpha([[x, y] for x, y in zip(a, b)])
        report[d] = {"kappa": k["kappa"], "alpha": alpha, "percent": k["po"],
                     "interpretation": k["interpretation"], "n": k["n"]}
        print(f"  {d:12s} Kappa={k['kappa']:.3f}  Alpha={alpha:.3f}  "
              f"一致率={k['po']:.1%}  → {k['interpretation']}")

    multi = cohen_kappa_multi([[r[f"{d}__A"] for r in rows] for d in DIMS])
    print(f"\n维度间两两 Kappa 均值：{multi['mean_kappa']}（维度间本应低相关，过高说明维度设置重复）")

    matrix = [[r[f"{d}__A"] for d in DIMS] for r in rows]
    all_alpha = krippendorff_alpha(matrix)
    print(f"整体 Krippendorff Alpha（跨维度矩阵）：{all_alpha}")

    kappas = [v["kappa"] for v in report.values()]
    mean_kappa = sum(kappas) / len(kappas)
    print(f"\n四维平均 Kappa = {mean_kappa:.3f}")
    if mean_kappa < 0.6:
        print("  → 低于 0.6，标注标准需要重新对齐后再扩量")
    elif mean_kappa < 0.8:
        print("  → 0.6~0.8，可用于训练/评测，但分歧样本必须开会统一")
    else:
        print("  → 0.8 以上，标准可执行性良好")

    (OUT / "agreement.json").write_text(json.dumps(
        {"per_dimension": report, "mean_kappa": round(mean_kappa, 4),
         "krippendorff_alpha_matrix": all_alpha}, ensure_ascii=False, indent=1),
        encoding="utf-8")

    # ── ④ 分歧样本清单 ──────────────────────────────
    section("④ 待讨论的分歧样本（开会用）")
    disputes = []
    for r in rows:
        for d in DIMS:
            a, b = r[f"{d}__A"], r[f"{d}__B"]
            if a != b:
                disputes.append({"id": r["id"], "dim": d, "a": a, "b": b,
                                 "text": r["text"][:56], "note": r.get("note__A", "")})
    print(f"共 {len(disputes)} 处分歧，涉及 {len({d['id'] for d in disputes})} 条样本")
    by_dim = {}
    for d in disputes:
        by_dim[d["dim"]] = by_dim.get(d["dim"], 0) + 1
    for k, v in sorted(by_dim.items(), key=lambda x: -x[1]):
        print(f"  {k:12s} {v} 处")
    print("\n最需要讨论的 5 条（含分歧理由）：")
    for d in [x for x in disputes if x["note"]][:5]:
        print(f"  [{d['dim']}] A={d['a']} B={d['b']}｜{d['text']}")
        print(f"      理由：{d['note']}")

    (OUT / "disputes.json").write_text(json.dumps(disputes, ensure_ascii=False, indent=1),
                                       encoding="utf-8")

    # ── ⑤ 切分 + 泄漏检查 ───────────────────────────
    section("⑤ 训练/验证/测试切分 + 泄漏检查")
    items = [{"id": r["id"], "text": r["text"],
              "label": r["citation__A"]} for r in rows]
    sp = split(items, ratios=(0.7, 0.15, 0.15), stratify_by="label")
    print(f"切分：{sp['sizes']}")
    for name in ("train", "dev", "test"):
        print(f"  {name:5s} 标签分布 {sp['label_dist'].get(name, {})}")

    leak = leakage_check(sp["train"], sp["test"])
    print(f"\n泄漏检查：{'通过' if leak['pass'] else '发现问题'}")
    print(f"  完全重合 {leak['exact_overlap']} 条｜近似重合 {leak['near_overlap']} 组")

    # 故意制造泄漏，验证检查器有效
    bad_train = sp["train"] + sp["test"][:2]
    leak2 = leakage_check(bad_train, sp["test"])
    print(f"  注入 2 条测试样本到训练集后再查：完全重合 {leak2['exact_overlap']} 条"
          f"（{'检查器有效' if leak2['exact_overlap'] >= 2 else '检查器失效'}）")

    (OUT / "split_report.json").write_text(json.dumps(
        {"sizes": sp["sizes"], "label_dist": sp["label_dist"],
         "leakage": leak, "injected_leakage_detected": leak2["exact_overlap"]},
        ensure_ascii=False, indent=1), encoding="utf-8")

    # ── ⑥ 导出任务单 ───────────────────────────────
    section("⑥ 导出标注任务单")
    md = OUT / "标注任务单.md"
    md.write_text(to_markdown(spec), encoding="utf-8")
    print(f"  说明文档：{md.name}（{md.stat().st_size} 字节）")

    tmpl = to_csv_template(sp["train"], spec, OUT / "标注任务_train.csv")
    print(f"  任务表：{tmpl.name}（{len(sp['train'])} 行 × {len(spec.dimensions)} 维）")

    to_jsonl(sp["train"], OUT / "train.jsonl")
    to_jsonl(sp["test"], OUT / "test.jsonl")
    print(f"  JSONL：train.jsonl / test.jsonl")

    # ── ⑦ 收表校验（含故意错误） ────────────────────
    section("⑦ 收表校验（模拟标注员交了有问题的表）")
    fake = [
        {"id": "LQ-001", "text": "样本一", "citation": "1", "conclusion": "1", "risk": "1", "overreach": "1", "note": ""},
        {"id": "LQ-002", "text": "样本二", "citation": "4", "conclusion": "1", "risk": "1", "overreach": "1", "note": ""},
        {"id": "LQ-003", "text": "", "citation": "1", "conclusion": "", "risk": "1", "overreach": "1", "note": ""},
        {"id": "LQ-004", "text": "样本四", "citation": "NA", "conclusion": "NA", "risk": "NA", "overreach": "NA", "note": "跳过"},
    ]
    v = validate_submission(fake, spec)
    print(f"  提交 {v['rows']} 行｜错误 {v['error_count']} 项｜警告 {v['warning_count']} 项")
    for e in v["errors"][:6]:
        print("   ✗", e)
    for w in v["warnings"][:3]:
        print("   ⚠", w)

    (OUT / "submission_check.json").write_text(json.dumps(v, ensure_ascii=False, indent=1),
                                               encoding="utf-8")

    # ── 汇总 ────────────────────────────────────────
    section("汇总")
    print(f"规格完备度      {cov['score']:.0%}")
    print(f"标注一致 Kappa  {mean_kappa:.3f}（{interpret(mean_kappa)}）")
    print(f"  四维：" + "｜".join(f"{k} {v['kappa']:.2f}" for k, v in report.items()))
    worst = min(report.items(), key=lambda kv: kv[1]["kappa"])
    print(f"  最弱维度    {worst[0]}（Kappa {worst[1]['kappa']:.3f}）——扩量前优先重写这一维的 rubric")
    print(f"分歧样本        {len({d['id'] for d in disputes})} 条 / {len(rows)}")
    print(f"切分            {sp['sizes']}")
    print(f"泄漏            {'无' if leak['pass'] else '有'}")
    print(f"产物目录        {OUT}")
    print("\n注意：数据为合成演示，指标仅用于验证流水线本身，不代表真实标注质量。")


if __name__ == "__main__":
    main()
