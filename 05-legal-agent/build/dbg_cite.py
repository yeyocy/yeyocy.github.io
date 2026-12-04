import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent.loop import SimulatedUser
from agent.team import TeamSession

Q = ("我在公司干了 3 年 2 个月，月薪 12000，公司一直没签书面合同，"
     "上周说我严重违纪把我辞退了，没给任何补偿。")
user = SimulatedUser({"存在劳动关系": "有劳动合同", "入职日": "2023-03-01",
                      "离职日": "2026-05-15", "月工资": "12000",
                      "解除方式": "公司单方辞退"})
s = TeamSession(Q, answerer=user)
s.advance()
m = s.memory

print("=== 申请书里的引用 ===")
import re
text = m.drafts.get("仲裁申请书", "")
for x in re.findall(r"《[^》]+》第[一二三四五六七八九十百千零〇\d]+条", text):
    print("  ", x)

print("\n=== 校验结果 ===")
for c in (m.citation_issues or []):
    print("  ", c)
