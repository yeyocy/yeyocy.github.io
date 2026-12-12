import pathlib
p = pathlib.Path(r"E:\ai-career\resume\build_resumes.py")
s = p.read_text(encoding="utf-8")

# 1) 字节：年份纠正 + 职责重写
s = s.replace('"2024.12 – 2025.02"', '"2025.12 – 2026.02"')
old_byte = '"i_byte": "支持业务线招聘全流程：简历初筛、候选人沟通与面试协调；熟悉大厂业务线协作方式与招聘方的筛选逻辑。",'
new_byte = ('"i_byte": "<b>招聘全流程推进</b>：按 JD 匹配筛选简历，电话/企微沟通候选人意向与面试安排；'
            '<b>主持群面</b>并记录评价维度；与业务侧对齐用人需求，跟进从初筛、面试到入职的各节点——'
            '这段经历让我熟悉了业务方的用人视角与协作方式。",')
assert old_byte in s, "i_byte 未找到"
s = s.replace(old_byte, new_byte)

# 2) 记者团提前收尾，避让高途
s = s.replace('"2024.09 – 2025.06"', '"2024.09 – 2025.02"')
# 3) 高途往前提
s = s.replace('"2025.09 – 2025.11"', '"2025.03 – 2025.06"')
# 4) 好未来改到 25 年 9 月
s = s.replace('"2026.03 – 2026.06"', '"2025.09 – 2025.11"')
# 5) 律所 / 法院分段
s = s.replace('"2024.07–2024.09 / 2025.12–2026.02"', '"2024.07–2024.09 / 2026.03–2026.05"')

p.write_text(s, encoding="utf-8")
print("dates + byte bullet patched")
