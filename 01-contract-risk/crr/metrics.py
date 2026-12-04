"""评测指标计算（供 CLI 与 Web 共用）。

把"效果好不好"变成可复现的数字，是这类项目能不能进简历的分水岭。
"""

from __future__ import annotations

import json
from pathlib import Path

from .review import DEFAULT_DATA_DIR, review_text


def compute_metrics(data_dir: Path | str | None = None) -> dict:
    """跑全部标注样本，返回结构化指标。"""
    data_dir = Path(data_dir or DEFAULT_DATA_DIR)
    samples_dir = data_dir / "samples"
    labeled = json.loads((data_dir / "eval" / "labeled.json").read_text(encoding="utf-8"))

    rows, missed, false_pos = [], [], []
    total_lab = total_det = total_hit = 0

    for entry in labeled:
        fname = entry["file"]
        text = (samples_dir / fname).read_text(encoding="utf-8")
        report = review_text(text, source=fname, data_dir=data_dir, use_llm=False)

        detected = {(f.clause_index, f.rule_id) for f in report.findings}
        labeled_set = {(p["clause"], p["rule_id"]) for p in entry["points"]}
        notes = {(p["clause"], p["rule_id"]): p["note"] for p in entry["points"]}

        hit = detected & labeled_set
        miss = labeled_set - detected
        fp = detected - labeled_set

        total_lab += len(labeled_set)
        total_det += len(detected)
        total_hit += len(hit)

        for clause, rule in sorted(miss, key=lambda x: (x[0], str(x[1]))):
            missed.append(
                {
                    "file": fname,
                    "clause": clause,
                    "rule": rule,
                    "is_gap": str(rule).startswith("GAP"),
                    "note": notes.get((clause, rule), ""),
                }
            )
        for clause, rule in sorted(fp, key=lambda x: (x[0], str(x[1]))):
            false_pos.append({"file": fname, "clause": clause, "rule": rule})

        rows.append(
            {
                "file": fname,
                "labeled": len(labeled_set),
                "detected": len(detected),
                "hit": len(hit),
                "missed": len(miss),
                "false_pos": len(fp),
                "recall": (len(hit) / len(labeled_set) * 100) if labeled_set else None,
            }
        )

    return {
        "rows": rows,
        "total_labeled": total_lab,
        "total_detected": total_det,
        "total_hit": total_hit,
        "recall": (total_hit / total_lab * 100) if total_lab else 0.0,
        "precision": (total_hit / total_det * 100) if total_det else 0.0,
        "missed": missed,
        "false_pos": false_pos,
    }
