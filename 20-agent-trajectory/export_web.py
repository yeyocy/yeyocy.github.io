"""导出 20 号网页数据。"""
import json
import pathlib

ROOT = pathlib.Path(__file__).parent
rep = json.loads((ROOT / "out" / "report.json").read_text(encoding="utf-8"))
trajs = json.loads((ROOT / "data" / "trajectories.json").read_text(encoding="utf-8"))

turns = {r["id"]: r["turns"] for r in trajs["rows"]}
goals = {r["id"]: r["goal"] for r in trajs["rows"]}

rows = []
for r in rep["rows"]:
    rows.append({
        "id": r["id"], "goal": goals.get(r["id"], ""),
        "expected": r["expected"], "actual": r["actual"],
        "fp": r["fp"], "fn": r["fn"],
        "failures": r["failures"],
        "first_fail_turn": r["first_fail_turn"],
    })

payload = {"summary": rep["summary"], "rows": rows, "turns": turns}
out = ROOT / "web" / "data.js"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text("window.DATA=" + json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + ";",
               encoding="utf-8")
print(f"wrote {out} ({out.stat().st_size:,} bytes)｜{len(rows)} 条")
