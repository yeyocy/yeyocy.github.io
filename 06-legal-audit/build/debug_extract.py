import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from audit.extract import extract, _segments

ans = Path("data/answer_gpt56sol.txt").read_text(encoding="utf-8")
print("=== 分段 ===")
for i, s in enumerate(_segments(ans)):
    print(f"[{i}] {s[:100]}")
print()
print("=== 抽取结果 ===")
e = extract(ans)
for m in e.money:
    print(f"  {m.claim_id:<20} {m.amount:>12,.2f}  neg={m.negated}  seg={m.segment[:50]}")
print("  total_stated =", e.total_stated)
print("  citations =", e.citations)
