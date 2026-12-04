import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent.loop import SimulatedUser
from agent.team import TeamSession

Q = ("我在公司干了 3 年 2 个月，月薪 12000，公司一直没签书面合同，"
     "上周说我严重违纪把我辞退了，没给任何补偿。")

user = SimulatedUser({
    "存在劳动关系": "有劳动合同",
    "入职日": "2023-03-01",
    "离职日": "2026-05-15",
    "月工资": "12000",
    "解除方式": "公司单方辞退",
})

s = TeamSession(Q, answerer=user)
st = s.advance()
r = s.result()

print(f"status={st}  handoffs={len(r.handoffs)}  turns={len(r.memory.turns)}  {r.ms:.0f}ms\n")
print("=== 专员交接 ===")
for h in r.handoffs:
    print(f"  {'✓' if h.ok else '–'} {h.name:<8} {h.steps} 步  {h.ms:>6.0f}ms  {h.deliverable}")

print("\n=== 轨迹 ===")
for t in r.memory.turns:
    mark = "✓" if t.observation.ok else "✗"
    print(f"  [{t.n:>2}] {t.by:<8} {t.action:<18} {mark}")

print(f"\n=== 产出 ===")
print(f"  可主张 {r.memory.total_amount():,.2f} 元")
print(f"  文书 {list(r.memory.drafts.keys())}")
print(f"  报告 {len(r.memory.report or '')} 字")
