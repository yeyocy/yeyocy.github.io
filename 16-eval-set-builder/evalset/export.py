"""把规格变成标注任务单：分发给标注员的可执行文件。

这一步是从"我想了个 rubric"到"别人能照着做"的分水岭。
真实项目里，标注员拿到的是一个自包含的文件：任务说明、每维每级的定义和样例、
不适用情形、以及必须留空的字段。
"""
from __future__ import annotations

import csv
import io
import json
from pathlib import Path

from .spec import DatasetSpec


def to_markdown(spec: DatasetSpec) -> str:
    lines = [
        f"# {spec.name}（v{spec.version}）",
        "",
        f"**任务**：{spec.task}",
        f"**领域**：{spec.domain}｜**标注人数**：{spec.annotator_count}｜**目标规模**：{spec.target_size}",
        "",
        "## 一、你要判断什么",
        "",
    ]
    for i, d in enumerate(spec.dimensions, 1):
        w = f"（权重 {d.weight}）" if d.weight != 1.0 else ""
        lines.append(f"### 维度 {i}：{d.name} `{d.key}`{w}")
        lines.append("")
        lines.append(f"**要回答的问题**：{d.question}")
        lines.append("")
        lines.append("| 等级 | 名称 | 定义 | 正例 | 反例（不算这一级） |")
        lines.append("|---|---|---|---|---|")
        for lv in d.levels:
            ex = "<br>".join(lv.examples) if lv.examples else "—"
            ce = "<br>".join(lv.counter_examples) if lv.counter_examples else "—"
            lines.append(f"| {lv.level} | {lv.name} | {lv.definition} | {ex} | {ce} |")
        if d.applicable_when:
            lines.append("")
            lines.append(f"> **不适用情形**：{d.applicable_when}。遇到这种情况填 `NA`，不要强判。")
        if d.notes:
            lines.append(f"> {d.notes}")
        lines.append("")

    lines.append("## 二、判定规则（按顺序执行）")
    lines.append("")
    for i, g in enumerate(spec.guidelines, 1):
        lines.append(f"{i}. {g}")
    lines.append("")

    lines.append("## 三、明确不管的情况（不要自己加戏）")
    lines.append("")
    for o in spec.out_of_scope:
        lines.append(f"- {o}")
    lines.append("")

    lines.append("## 四、怎么提交")
    lines.append("")
    lines.append("| 字段 | 填什么 |")
    lines.append("|---|---|")
    lines.append("| `id` | 原样保留，不要改 |")
    lines.append("| `text` | 原样保留，不要改 |")
    for d in spec.dimensions:
        lv_desc = " / ".join(f"{lv.level}={lv.name}" for lv in d.levels)
        lines.append(f"| `{d.key}` | {lv_desc}，不适用填 NA |")
    lines.append("| `note` | 判模糊时一句话写理由（会进分歧讨论） |")
    lines.append("")
    lines.append("**不要做的三件事**：改原文、跳过不填、凭印象不按等级定义判。")
    return "\n".join(lines)


def to_csv_template(rows: list[dict], spec: DatasetSpec, path: str | Path) -> Path:
    """生成带表头的任务表。等级列留空，等标注员填。"""
    buf = io.StringIO()
    fields = ["id", "text"] + [d.key for d in spec.dimensions] + ["note"]
    w = csv.DictWriter(buf, fieldnames=fields)
    w.writeheader()
    for r in rows:
        row = {"id": r.get("id", ""), "text": r.get("text", ""),
               "note": ""}
        for d in spec.dimensions:
            row[d.key] = ""
        w.writerow(row)
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(buf.getvalue(), encoding="utf-8-sig")   # BOM 让 Excel 正确识别中文
    return p


def validate_submission(rows: list[dict], spec: DatasetSpec) -> dict:
    """收表时校验：漏填、非法等级、NA 滥用、note 格式。"""
    errors, warnings = [], []
    legal = {d.key: {str(lv.level) for lv in d.levels} | {"NA"} for d in spec.dimensions}

    for i, r in enumerate(rows, 1):
        rid = r.get("id", f"#{i}")
        if not str(r.get("text", "")).strip():
            errors.append(f"{rid}: text 为空")
        for d in spec.dimensions:
            v = r.get(d.key)
            if v is None or str(v).strip() == "":
                errors.append(f"{rid}: 维度 {d.key} 未填")
            elif str(v).strip() not in legal[d.key]:
                errors.append(f"{rid}: 维度 {d.key} 取值 '{v}' 非法（只能是 {sorted(legal[d.key])}）")

    # NA 滥用以 30% 为线
    for d in spec.dimensions:
        if not d.applicable_when:
            na = sum(1 for r in rows if str(r.get(d.key)).strip() == "NA")
            if rows and na / len(rows) > 0.3:
                warnings.append(
                    f"{d.key}: {na}/{len(rows)} 填了 NA，但该维度未定义不适用情形——可能是在跳过判断")

    # 全同标签
    for d in spec.dimensions:
        vals = [str(r.get(d.key)).strip() for r in rows if str(r.get(d.key)).strip() not in ("", "NA")]
        if len(vals) >= 10 and len(set(vals)) == 1:
            warnings.append(f"{d.key}: {len(vals)} 条全部同等级，可能没真正区分（也可能数据确实单峰，需抽检）")

    return {"rows": len(rows), "errors": errors, "warnings": warnings,
            "pass": not errors, "error_count": len(errors), "warning_count": len(warnings)}


def merge_annotations(files: list[tuple[str, Path]], id_key: str = "id") -> list[dict]:
    """把多个标注员的表合并成一张宽表（每人的判断各占一列）。"""
    from collections import defaultdict
    merged: dict[str, dict] = {}
    order: list[str] = []
    for name, path in files:
        text = path.read_text(encoding="utf-8-sig")
        for row in csv.DictReader(io.StringIO(text)):
            rid = row.get(id_key)
            if rid not in merged:
                merged[rid] = {"id": rid, "text": row.get("text", "")}
                order.append(rid)
            for k, v in row.items():
                if k in (id_key, "text", "note"):
                    continue
                merged[rid][f"{k}__{name}"] = v
            merged[rid][f"note__{name}"] = row.get("note", "")
    return [merged[r] for r in order]


def to_jsonl(rows: list[dict], path: str | Path) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    return p
