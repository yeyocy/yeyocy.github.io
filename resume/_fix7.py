import pathlib
p = pathlib.Path(r"E:\ai-career\resume\build_resumes.py")
s = p.read_text(encoding="utf-8")
old = ('"<b>区域招聘执行</b>：参与抖音生活服务 BD 在<b>川渝、广东</b>两地的招聘小组，'
       '独立承担日均 6 人的初面邀约、<b>每周主持 2 场群面</b>并记录评价维度；与业务侧对齐用人标准，'
       '月均经手 7 个 offer，入职转化率约 80%。"')
new = ('"<b>区域招聘执行</b>：参与抖音生活服务 BD 在<b>川渝、广东</b>两地的招聘小组，'
       '独立承担初面邀约（日均 6 人）与<b>群面主持</b>（每周 2 场），记录表达、抗压、岗位认知等评价维度；'
       '跟进候选人从初面到入职全流程，累计发出 20+ 个 offer，入职率约 80%。"')
assert old in s, "i_byte 未匹配"
s = s.replace(old, new)
p.write_text(s, encoding="utf-8")
print("i_byte 已改为累计口径")
