"""导出 19 号网页数据。"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))

from moderation.rules import ALL_RULES, THRESHOLD  # noqa: E402

rep = json.loads((ROOT / "out" / "report.json").read_text(encoding="utf-8"))

rules = [{
    "code": r.code, "name": r.name, "level": r.level,
    "pattern": r.pattern, "weight": r.weight,
    "legal_basis": r.legal_basis, "why": r.why,
} for r in ALL_RULES]

payload = {
    "meta": {
        "rule_count": len(ALL_RULES),
        "l1": sum(1 for r in ALL_RULES if r.level == "L1"),
        "l2": sum(1 for r in ALL_RULES if r.level == "L2"),
        "l3": sum(1 for r in ALL_RULES if r.level == "L3"),
        "dataset_size": 58,
    },
    "metrics": {
        **rep["overall"],
        "threshold_block": THRESHOLD["block"],
        "threshold_review": THRESHOLD["review"],
    },
    "threshold": THRESHOLD,
    "rules": rules,
    "per_rule": rep["per_rule"],
    "sweep": rep["sweep"],
    "fp": rep["fp"],
    "fn": rep["fn"],
}

out = ROOT / "web" / "data.js"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text("window.DATA=" + json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + ";",
               encoding="utf-8")
print(f"wrote {out} ({out.stat().st_size:,} bytes)")
print(f"规则 {len(rules)}｜曲线 {len(rep['sweep'])} 点｜误判 {len(rep['fp'])} 条")
