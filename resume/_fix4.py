import pathlib
p = pathlib.Path(r"E:\ai-career\resume\build_resumes.py")
s = p.read_text(encoding="utf-8")

old_byte = ('"i_byte": "<b>招聘全流程推进</b>：按 JD 匹配筛选简历，电话/企微沟通候选人意向与面试安排；'
            '<b>主持群面</b>并记录评价维度；与业务侧对齐用人需求，跟进从初筛、面试到入职的各节点——'
            '这段经历让我熟悉了业务方的用人视角与协作方式。",')
new_byte = ('"i_byte": "<b>区域招聘全流程</b>：负责抖音生活服务 BD 在<b>川渝、广东</b>两地的招聘——'
            '日均邀约 6 名候选人参加初面、<b>每周主持 2 场群面</b>并记录评价维度；与业务侧对齐用人标准，'
            '月均发出 7 个 offer，入职转化率约 80%。",')
assert old_byte in s, "i_byte 未找到"
s = s.replace(old_byte, new_byte)

old_ai = ('"i_ai_compliance": "<b>AI 产品合规分析</b>：拆解学习机用户上传内容的权属与侵权风险'
          '（权属判断 → 侵权风险 → 处置建议），结合 <b>AI 助手等产品场景</b>形成检索报告，'
          '覆盖训练数据授权、生成内容权属、生成内容标识三类问题。",')
new_ai = ('"i_ai_compliance": "<b>内容权属与 AI 场景检索</b>：就学习机用户上传内容的权属与侵权风险做法律检索，'
          '结合 <b>AI 助手等产品场景</b>形成检索报告，涉及训练数据授权、生成内容权属、生成内容标识，'
          '供内部合规梳理参考。",')
if old_ai in s:
    s = s.replace(old_ai, new_ai)
    print("i_ai_compliance 已收口")
else:
    print("WARN: i_ai_compliance 原文未精确匹配，跳过")

p.write_text(s, encoding="utf-8")
print("done")
