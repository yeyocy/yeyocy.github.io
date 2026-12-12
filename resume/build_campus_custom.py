"""一企一策 · 2027届大牌网申精细化简历生成器（严格保持真实经历与零重叠时间线，1页A4）。"""

import base64
import json
import os
import pathlib
import re
import time
import urllib.request
import websocket

OUT_DIR = pathlib.Path(r"E:\ai-career\resume\网申定制版")
OUT_DIR.mkdir(parents=True, exist_ok=True)

CSS = """
  @page { size: A4; margin: 9.5mm 11.5mm; }
  * { box-sizing: border-box; }
  html, body { margin: 0; padding: 0; }
  body {
    font-family: "Microsoft YaHei", "PingFang SC", "Source Han Sans SC", sans-serif;
    font-size: 9.7pt; line-height: 1.40; color: #111;
    -webkit-print-color-adjust: exact; print-color-adjust: exact;
  }
  h1 { font-size: 18.5pt; margin: 0 0 2px; letter-spacing: 3px; font-weight: 700; }
  .target { font-size: 10.2pt; font-weight: 700; color: #0b4f9e; margin: 0 0 2px; }
  .meta { font-size: 8.6pt; color: #333; margin: 0 0 4px; }
  .meta span { display: inline-block; margin-right: 7px; white-space: nowrap; }
  .meta a { color: #0b4f9e; text-decoration: none; font-weight: 600; }
  .intro {
    font-size: 9.2pt; color: #222; margin: 0 0 1px; text-align: justify;
    padding: 4.5px 8px; background: #f4f7fb; border-left: 3px solid #0b4f9e;
  }
  h2 {
    font-size: 10.5pt; margin: 7px 0 3px; padding-bottom: 1px;
    border-bottom: 1.2px solid #0b4f9e; color: #0b4f9e;
    letter-spacing: 1px; font-weight: 700;
  }
  h2 .en { font-size: 7.6pt; color: #7a9ac0; font-weight: 400; letter-spacing: 0; margin-left: 6px; }
  .item { margin: 0 0 3.5px; }
  .row { display: flex; align-items: baseline; }
  .org { font-weight: 700; font-size: 9.9pt; }
  .role { color: #333; margin-left: 6px; font-size: 9.4pt; }
  .plink { margin-left: 6px; font-size: 8.2pt; font-weight: 600; }
  .plink a { color: #0b4f9e; text-decoration: none; }
  .date { margin-left: auto; color: #555; font-size: 9pt; white-space: nowrap; padding-left: 8px; }
  ul { margin: 1.5px 0 0; padding-left: 13px; }
  li { margin: 0 0 1.5px; text-align: justify; }
  li::marker { color: #0b4f9e; }
  .skills p { margin: 0 0 1.5px; text-align: justify; }
  .skills b { color: #0b4f9e; }
"""

COMMON = {
    "name": "李成业",
    "meta": [
        "男 · 2004.12",
        "北京（接受全国/异地发展）",
        "19103999136",
        "2910428628@qq.com",
        "微信：yeyocy",
        '作品集：<a href="https://yeyocy.github.io">yeyocy.github.io</a>',
    ],
    "edu": {"org": "北京农学院", "role": "法学（法学学士 · 2027 届本科）", "date": "2023.09 – 2027.06"},
}

# Reusable verified bullets (tailored emphasis, zero fabrication)
B = {
    "byte_bd": "<b>跨区域业务对接与全流程交付</b>：深度参与抖音生活服务 在<b>川渝、广东</b>两地招聘小组，与区域业务负责人对齐筛选标准；独立承担初面邀约（日均 6 人）与<b>群面主持</b>（每周 2 场），从表达、抗压、商业认知三维度评估候选人；跟进至入职全流程，<b>累计发出 20+ 个 offer，入职率约 80%</b>。",
    "byte_people": "<b>团队梯队识别与高效沟通</b>：参与抖音生活服务 <b>川渝、广东</b>区域团队搭建，高频对接业务一线管理者对齐用人画像；独立主持群面（每周 2 场）并推进初面邀约（日均 6 人）至入职闭环，累计推动 <b>20+ 个 offer 发放、入职率约 80%</b>。",
    "tal_contract_b2b": "<b>商务与采购合同审核（80+ 份）</b>：围绕主体资质、标的交付、价款账期、违约责任与争议解决五要素，逐条核对市场推广及采购合同 <b>80+ 份</b>，沉淀高频风险清单与商务标准模板，熟悉 B 端合作谈判底线与履约风控。",
    "tal_ops": "<b>合规流程与标准清单沉淀</b>：参与学而思网校 App 上线前合规检查清单起草（权限对应、告知同意、第三方披露），并就 AI 助手与内容权属场景输出内部合规检索报告，具备较强的业务流程梳理与跨部门协作能力。",
    "tal_contract_short": "<b>大批量合同审核与 SOP 沉淀</b>：完成市场推广、采购类合同初审 <b>80+ 份</b>，归纳高频履约风险与审查模板，并参与学而思网校 App 上线合规检查清单制定。",
    "gaotu_b2b": "<b>多区域主体合同与业务风控</b>：跨业务线审核不同区域主体的商务合同，识别履约与回款风险并输出修改建议；协助开展多地区主体设立方案论证与用印归档管理，保障业务推进与风险可控。",
    "court_comm": "<b>高压一线沟通与异常处理</b>：在昌平法院承担开庭通知传达工作，高频面对情绪激动、联系受阻等复杂对象，<b>传达成功率 80%+</b>；另在厚坤律所协助处理 10+ 起案件并整理卷宗 20+ 份，抗压细心。",
    "reporter_lead": "<b>团队统筹与项目落地</b>：担任校大学生记者团团长（6 个月），统筹团队排期与稿件质量，负责学校官微选题策划、撰写、排版与拍摄全流程交付，具备一线带队与多任务协同经验。",
    "reporter_retail": "<b>自主统筹与内容转化运营</b>：作为校级记者团负责人，独立统筹选题规划、人员排班与内容发布全链路，习惯以受众反馈驱动内容迭代，具备较强的用户洞察与团队凝聚力。",
    "proj_contract_biz": "<b>商务合同智能审查工具（ContractAgent v4）</b>：从好未来 80+ 份合同初审痛点出发，独立落地含 112 条规则与脱敏保护的桌面审查工具（已开源发布 Windows 便携版），体现将一线重复工作标准化、工具化的提效能力。",
    "proj_ecom_biz": "<b>商品页诊断器与四平台选题工作流</b>：搭建覆盖搜索覆盖、转化卖点与广告法合规的电商诊断器（42 标注点 F1 96.7%）及四平台选题卡生成器（通过率 90%），具备全渠道商品转化与合规敏感度。",
}

COMPANIES = [
    {
        "file": "李成业_顺丰集团_管培生大客户_2027届",
        "title": "顺丰集团 - 管培生 / 大客户销售",
        "target": "求职意向：顺丰集团经营管理管培生 / 大客户销售经理储备（2027 届校招）",
        "intro": "具备字节跳动抖音生活服务 业务对接、好未来与高途商务合同审核及法院高压沟通实践。熟悉跨区域业务协同、B 端合同账期与履约风控，擅长在高节奏场景下拿结果；持有 C1 驾照，认可实干文化，愿扎根一线历练并长期发展。",
        "internships": [
            {"org": "字节跳动 · 抖音生活服务", "role": "招聘与业务对接实习生", "date": "2026.01 – 2026.03", "bullets": ["byte_bd"]},
            {"org": "好未来（学而思）", "role": "法务实习生 · 商务与采购合同", "date": "2025.09 – 2025.12", "bullets": ["tal_contract_b2b", "tal_ops"]},
            {"org": "高途", "role": "法务实习生 · 多区域业务风控", "date": "2025.03 – 2025.06", "bullets": ["gaotu_b2b"]},
            {"org": "昌平区人民法院 / 北京厚坤律师事务所", "role": "一线沟通与办案助理实习", "date": "2026.04–06 / 2024.07–09", "bullets": ["court_comm"]},
        ],
        "projects": [
            {"org": "一线提效实践：商务合同审查工具（ContractAgent）", "role": "独立完成", "date": "2026.11 – 至今",
             "links": [("GitHub", "https://github.com/yeyocy/ContractAgent")], "bullets": ["proj_contract_biz"]},
        ],
        "campus": {"org": "校大学生记者团", "role": "团长", "date": "2024.09 – 2025.02", "bullets": ["reporter_lead"]},
        "skills": [
            ("基础资质", "<b>CET-4</b> · <b>C1 驾驶证</b> · 抗压强、重结果，完全接受一线基层轮岗、出差及跨城市调配"),
            ("B 端商务与执行", "跨区域业务对齐 · 高压客户沟通与情绪安抚 · B 端报价/账期/违约条款审核 · 团队统筹与推进"),
            ("数据与办公效率", "Excel（数据透视表 / VLOOKUP / 条件格式）· 飞书多维表格 · AI 办公提效与自动化 SOP"),
        ],
    },
    {
        "file": "李成业_京东物流_新锐之星大客户_2027届",
        "title": "京东 - 销售拓展（一线销售方向）",
        "target": "求职意向：京东销售拓展（一线销售方向 · 京东物流/零售/健康 · 2027 届校招）",
        "intro": "具备字节跳动抖音生活服务 跨区域业务对接、好未来与高途 80+ 份商务采购合同审核及法院 80%+ 高压沟通实践，熟悉 B 端客户合作条款、履约风控与跨部门协同落地；具备较强数据敏感度与 AI 提效能力，持有 C1 驾照，抗压强、重结果，愿扎根京东一线销售拓展与客情经营。",
        "internships": [
            {"org": "字节跳动 · 抖音生活服务", "role": "招聘与跨区域业务对接实习生", "date": "2026.01 – 2026.03", "bullets": ["byte_bd"]},
            {"org": "好未来（学而思）", "role": "法务实习生 · 采购与市场商务合同", "date": "2025.09 – 2025.12", "bullets": ["tal_contract_b2b", "tal_ops"]},
            {"org": "高途", "role": "法务实习生 · 多区域业务风控", "date": "2025.03 – 2025.06", "bullets": ["gaotu_b2b"]},
            {"org": "昌平区人民法院 / 北京厚坤律师事务所", "role": "一线高压沟通与办案实习", "date": "2026.04–06 / 2024.07–09", "bullets": ["court_comm"]},
        ],
        "projects": [
            {"org": "商业运营与数据分析提效工具（商品页诊断器 / ContractAgent）", "role": "独立完成", "date": "2026.11 – 至今",
             "links": [("作品集", "https://yeyocy.github.io")], "bullets": ["proj_ecom_biz", "proj_contract_biz"]},
        ],
        "campus": {"org": "校大学生记者团", "role": "团长", "date": "2024.09 – 2025.02", "bullets": ["reporter_lead"]},
        "skills": [
            ("基础资质", "<b>CET-4（502 分）</b> · <b>C1 驾驶证（可驾车拜访客户）</b> · GPA 3.38 · 接受全国调动与一线轮岗"),
            ("销售拓展与客情维护", "B 端客户沟通与谈判底线把控 · 商务合同与履约风控 · 跨部门协调落地 · 高压客情维护"),
            ("商业运营与数据分析", "Excel（透视表 / VLOOKUP / 营运指标分析）· 飞书多维表格 · AI 办公提效与业务复盘"),
        ],
    },
    {
        "file": "李成业_迪卡侬_全渠道运动主管_2027届",
        "title": "迪卡侬 - 运动部门经理（校园招聘）",
        "target": "求职意向：迪卡侬运动部门经理（校园招聘 -- 北京 · 2027 届）",
        "intro": "具备强烈的自主经营意识、团队赋能与跨场景执行力：在校担任记者团团长独立统筹排班、选题与全链路交付；在字节抖音生活服务深度参与区域人才搭建（每周主持 2 场群面、推动 20+ offer 落地、入职率约 80%）；在好未来与高途沉淀 80+ 份商务合规与风控规范，在法院锻炼 80%+ 高压沟通能力；并独立搭建全渠道商品转化与合规诊断工具，匹配迪卡侬“内部企业家”与数字化零售运营要求。",
        "internships": [
            {"org": "字节跳动 · 抖音生活服务", "role": "区域人才招聘与评估实习生", "date": "2026.01 – 2026.03", "bullets": ["byte_people"]},
            {"org": "校大学生记者团", "role": "团长（团队统筹与自主运营）", "date": "2024.09 – 2025.02", "bullets": ["reporter_retail"]},
            {"org": "好未来（学而思）", "role": "法务实习生 · 商务流程与合规标准", "date": "2025.09 – 2025.12", "bullets": ["tal_contract_short"]},
            {"org": "昌平区人民法院 / 高途", "role": "高压顾客沟通与多主体运营风控", "date": "2026.04–06 / 2025.03–06", "bullets": ["court_comm", "gaotu_b2b"]},
        ],
        "projects": [
            {"org": "全渠道商业洞察与数字化工具实践（商品页诊断器 / 选题工作流）", "role": "独立完成", "date": "2026.11 – 至今",
             "links": [("作品集", "https://yeyocy.github.io")], "bullets": ["proj_ecom_biz"]},
        ],
        "campus": None,
        "skills": [
            ("基础资质", "<b>CET-4（502 分，良好英文阅读与外企沟通基础）</b> · <b>C1 驾驶证</b> · 精力充沛、适应快节奏零售与排班"),
            ("团队管理与内部企业家精神", "人才招聘与群面评估 · 团队排班赋能与目标拆解 · 顾客体验维护与高压沟通 · 法律与运营安全合规"),
            ("全渠道与数字化营运", "客群与商品转化诊断 · Excel 绩效与库存数据核算（透视表 / VLOOKUP）· AI 数字化提效工具"),
        ],
    },
    {
        "file": "李成业_小米_新零售管培生_2027届",
        "title": "小米集团 - 中国区-销售管培生",
        "target": "求职意向：小米中国区-销售管培生（2027 届校园招聘 · 北京）",
        "intro": "目标导向、强自驱与跨部门协同能力突出，深度关注消费科技与小米新零售生态。在字节抖音生活服务深度对接川渝/广东两地一线业务团队并完成 20+ offer 量化交付；在好未来、高途审核 80+ 份市场推广与采购商务合同，熟悉渠道合作条款、谈判底线与履约风控；在法院锻炼 80%+ 高压沟通抗压能力，并独立开发电商转化诊断与合同审查效率工具。持有 C1 驾照与 CET-4（502 分），期待投身小米中国区区域渠道销售与 GTM 一线实战。",
        "internships": [
            {"org": "字节跳动 · 抖音生活服务", "role": "区域业务对接与招聘执行实习生", "date": "2026.01 – 2026.03", "bullets": ["byte_bd"]},
            {"org": "好未来（学而思）", "role": "法务实习生 · 市场推广与采购商务合同", "date": "2025.09 – 2025.12", "bullets": ["tal_contract_b2b", "tal_ops"]},
            {"org": "高途", "role": "法务实习生 · 多区域渠道主体风控", "date": "2025.03 – 2025.06", "bullets": ["gaotu_b2b"]},
            {"org": "昌平区人民法院 / 北京厚坤律师事务所", "role": "一线高压沟通与异常处理实习", "date": "2026.04–06 / 2024.07–09", "bullets": ["court_comm"]},
        ],
        "projects": [
            {"org": "全渠道转化与商务提效工具（商品页诊断 / 选题卡 / 合同审查台）", "role": "独立完成", "date": "2026.11 – 至今",
             "links": [("作品集", "https://yeyocy.github.io"), ("GitHub", "https://github.com/yeyocy")], "bullets": ["proj_ecom_biz", "proj_contract_biz"]},
        ],
        "campus": {"org": "校大学生记者团", "role": "团长", "date": "2024.09 – 2025.02", "bullets": ["reporter_retail"]},
        "skills": [
            ("基础资质", "<b>CET-4（502 分）</b> · <b>C1 驾驶证（适配区域渠道巡店与客户拜访）</b> · 接受全国调动与一线轮岗"),
            ("区域销售与渠道运营", "商务谈判与合同履约把控 · 经销商/跨区域团队协同 · 门店转化与营销内容策划 · 高压客情维护"),
            ("数据分析与数字化提效", "Excel（透视表 / VLOOKUP / 销售数据报告）· 飞书多维表格 · 深度运用 AI 工具提效（累计 300+ 次实战）"),
        ],
    },
    {
        "file": "李成业_华为慧通_新零售管培生_2027届",
        "title": "华为慧通 - 新零售管培生",
        "target": "求职意向：华为终端 / 慧通新零售管培生（门店运营管理方向 · 2027 届）",
        "intro": "具备字节跳动区域业务招聘（群面组织与梯队搭建）、好未来与高途严密合同合规流程及法院 80%+ 高压沟通实践。逻辑清晰、抗压稳重、擅长团队统筹与 SOP 执行落地，期待在华为终端新零售体系中快速成长为独当一面的门店运营管理者。",
        "internships": [
            {"org": "字节跳动 · 抖音生活服务", "role": "区域招聘与团队搭建实习生", "date": "2026.01 – 2026.03", "bullets": ["byte_people"]},
            {"org": "好未来（学而思）", "role": "法务实习生 · 商务合同与流程合规", "date": "2025.09 – 2025.12", "bullets": ["tal_contract_b2b", "tal_ops"]},
            {"org": "高途", "role": "法务实习生 · 多区域业务风控", "date": "2025.03 – 2025.06", "bullets": ["gaotu_b2b"]},
            {"org": "昌平区人民法院 / 北京厚坤律师事务所", "role": "一线高频沟通与情绪安抚", "date": "2026.04–06 / 2024.07–09", "bullets": ["court_comm"]},
        ],
        "projects": [
            {"org": "业务标准化与效率工具（ContractAgent / 商品页诊断）", "role": "独立完成", "date": "2026.11 – 至今",
             "links": [("作品集", "https://yeyocy.github.io")], "bullets": ["proj_contract_biz"]},
        ],
        "campus": {"org": "校大学生记者团", "role": "团长", "date": "2024.09 – 2025.02", "bullets": ["reporter_lead"]},
        "skills": [
            ("基础资质", "<b>CET-4</b> · <b>C1 驾驶证</b> · 抗压强、执行到位，接受零售排班及多阶段考核选拔"),
            ("门店管理与沟通", "团队排期统筹 · 群面识人与辅导沟通 · 高压客诉化解与客户体验提升 · 严谨流程执行"),
            ("数据分析与办公", "Excel（透视表 / VLOOKUP / 经营指标统计）· PPT 复盘汇报 · AI 工具高效办公"),
        ],
    },
    {
        "file": "李成业_优衣库_UMC管培生_2027届",
        "title": "优衣库 - UMC 经营管理培训生",
        "target": "求职意向：优衣库 UMC 经营管理培训生（2027 届校招）",
        "intro": "具备高强度一线执行与团队统筹经历：在字节跳动承接川渝/广东两地高频招聘交付（累计 20+ offer），在好未来逐条核对 80+ 份合同沉淀标准模板，在校担任记者团团长独立统筹团队排期与发布。抗压务实、结果导向、英语达标，完全接受全国调动与店铺一线全面轮岗。",
        "internships": [
            {"org": "字节跳动 · 抖音生活服务", "role": "区域招聘执行实习生", "date": "2026.01 – 2026.03", "bullets": ["byte_people"]},
            {"org": "校大学生记者团", "role": "团长（团队排期与运营负责）", "date": "2024.09 – 2025.02", "bullets": ["reporter_retail"]},
            {"org": "好未来（学而思）", "role": "法务实习生 · 合同核对与标准沉淀", "date": "2025.09 – 2025.12", "bullets": ["tal_contract_short"]},
            {"org": "昌平区人民法院 / 高途", "role": "高压一线沟通与多主体风控", "date": "2026.04–06 / 2025.03–06", "bullets": ["court_comm", "gaotu_b2b"]},
        ],
        "projects": [
            {"org": "零售转化与流程标准化实践（商品页诊断 / 审查工具）", "role": "独立完成", "date": "2026.11 – 至今",
             "links": [("作品集", "https://yeyocy.github.io")], "bullets": ["proj_ecom_biz"]},
        ],
        "campus": None,
        "skills": [
            ("基础资质", "<b>CET-4（502 分）</b> · <b>C1 驾驶证</b> · GPA 3.38 · <b>完全接受全国工作调动、店铺全面轮岗及节假日排班</b>"),
            ("经营管理与抗压", "高强度多线程执行 · 团队排班与目标达成 · 异常客诉冷静处理 · 细节标准落地（SOP）"),
            ("数据与效率工具", "Excel 销售与库存数据整理（透视表 / VLOOKUP）· 飞书多维表格 · AI 提效工具"),
        ],
    },
    {
        "file": "李成业_快消B端大客户_十月稻田农夫山泉_2027届",
        "title": "快消与政企 B 端大客户销售 / 管培生",
        "target": "求职意向：B 端大客户销售 / 渠道商务管培生（2027 届校招）",
        "intro": "兼具商务合同风控与跨区域 BD 对接双背景：在好未来、高途累计审核 80+ 份采购与市场推广合同，熟悉企业客户报价、账期、违约与履约全链条；在字节抖音生活服务跟进川渝/广东两地业务团队交付；并做过电商商品页转化与广告法合规诊断。沟通稳健、抗压强、持 C1 驾照，适合深耕企业大客户与特渠业务。",
        "internships": [
            {"org": "好未来（学而思）", "role": "法务实习生 · 采购与市场商务合同", "date": "2025.09 – 2025.12", "bullets": ["tal_contract_b2b", "tal_ops"]},
            {"org": "字节跳动 · 抖音生活服务", "role": "跨区域业务对接实习生", "date": "2026.01 – 2026.03", "bullets": ["byte_bd"]},
            {"org": "高途", "role": "法务实习生 · 多区域主体与业务风控", "date": "2025.03 – 2025.06", "bullets": ["gaotu_b2b"]},
            {"org": "昌平区人民法院 / 北京厚坤律师事务所", "role": "高压沟通与谈判配合实习", "date": "2026.04–06 / 2024.07–09", "bullets": ["court_comm"]},
        ],
        "projects": [
            {"org": "快消与 B 端实战工具（商品页转化合规诊断 / 合同审查台）", "role": "独立完成", "date": "2026.11 – 至今",
             "links": [("作品集", "https://yeyocy.github.io"), ("GitHub", "https://github.com/yeyocy/ContractAgent")], "bullets": ["proj_ecom_biz", "proj_contract_biz"]},
        ],
        "campus": {"org": "校大学生记者团", "role": "团长", "date": "2024.09 – 2025.02", "bullets": ["reporter_lead"]},
        "skills": [
            ("基础资质", "<b>CET-4</b> · <b>C1 驾驶证（可驾车拜访客户/出差）</b> · 吃苦务实、强目标导向"),
            ("B 端大客户与渠道", "企业客户需求沟通 · 报价/账期/违约商务合同把控 · 经销商与渠道合规 · 跨区域业务推进"),
            ("数据与办公工具", "Excel 客户与销售台账（透视表 / VLOOKUP）· PPT 商务方案呈现 · AI 辅助竞品调研"),
        ],
    },
]


def render_html(c: dict) -> str:
    meta = "".join(f"<span>{m}</span>" for m in COMMON["meta"])
    edu = COMMON["edu"]
    parts = [
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">',
        f"<title>李成业 - {c['title']}</title><style>{CSS}</style></head><body>",
        f"<h1>{COMMON['name']}</h1>",
        f'<p class="target">{c["target"]}</p>',
        f'<p class="meta">{meta}</p>',
        f'<p class="intro">{c["intro"]}</p>',
        '<h2>教育背景<span class="en">EDUCATION</span></h2>',
        f'<div class="item"><div class="row"><span class="org">{edu["org"]}</span>'
        f'<span class="role">{edu["role"]}</span><span class="date">{edu["date"]}</span></div></div>',
        '<h2>实习与实践经历<span class="en">EXPERIENCE</span></h2>',
    ]
    for it in c["internships"]:
        parts.append(
            f'<div class="item"><div class="row"><span class="org">{it["org"]}</span>'
            f'<span class="role">{it["role"]}</span><span class="date">{it["date"]}</span></div><ul>'
        )
        for b in it["bullets"]:
            parts.append(f"<li>{B[b]}</li>")
        parts.append("</ul></div>")

    parts.append('<h2>个人项目与效率实践<span class="en">PROJECTS</span></h2>')
    for p in c["projects"]:
        link_html = ""
        if p.get("links"):
            anchors = " · ".join(f'<a href="{u}">{lbl}</a>' for lbl, u in p["links"])
            link_html = f'<span class="plink">[{anchors}]</span>'
        parts.append(
            f'<div class="item"><div class="row"><span class="org">{p["org"]}</span>'
            f'<span class="role">{p["role"]}</span>{link_html}<span class="date">{p["date"]}</span></div><ul>'
        )
        for b in p["bullets"]:
            parts.append(f"<li>{B[b]}</li>")
        parts.append("</ul></div>")

    if c.get("campus"):
        cm = c["campus"]
        parts.append('<h2>校园统筹经历<span class="en">CAMPUS</span></h2>')
        parts.append(
            f'<div class="item"><div class="row"><span class="org">{cm["org"]}</span>'
            f'<span class="role">{cm["role"]}</span><span class="date">{cm["date"]}</span></div><ul>'
        )
        for b in cm["bullets"]:
            parts.append(f"<li>{B[b]}</li>")
        parts.append("</ul></div>")

    parts.append('<h2>技能<span class="en">SKILLS</span></h2><div class="skills">')
    for lbl, txt in c["skills"]:
        parts.append(f"<p><b>{lbl}：</b>{txt}</p>")
    parts.append("</div></body></html>")
    return "".join(parts)


def main():
    for k in ['HTTP_PROXY','HTTPS_PROXY','ALL_PROXY','http_proxy','https_proxy','all_proxy']:
        os.environ.pop(k, None)

    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    ver = json.loads(opener.open('http://127.0.0.1:9223/json/version', timeout=4).read().decode('utf-8'))
    ws = websocket.create_connection(ver['webSocketDebuggerUrl'], timeout=25, http_no_proxy=['127.0.0.1','localhost'])
    seq = [0]
    def cdp(method, params=None, sid=None):
        seq[0] += 1
        msg = {'id': seq[0], 'method': method, 'params': params or {}}
        if sid: msg['sessionId'] = sid
        ws.send(json.dumps(msg))
        while True:
            r = json.loads(ws.recv())
            if r.get('id') == seq[0]:
                return r

    tid = cdp('Target.createTarget', {'url': 'about:blank', 'background': True})['result']['targetId']
    sid = cdp('Target.attachToTarget', {'targetId': tid, 'flatten': True})['result']['sessionId']

    for c in COMPANIES:
        html_path = OUT_DIR / f"{c['file']}.html"
        pdf_path = OUT_DIR / f"{c['file']}.pdf"
        html_path.write_text(render_html(c), encoding="utf-8")

        cdp('Page.navigate', {'url': html_path.as_uri()}, sid)
        time.sleep(0.6)
        pdf_res = cdp('Page.printToPDF', {
            'printBackground': True,
            'preferCSSPageSize': True,
            'marginTop': 0, 'marginBottom': 0, 'marginLeft': 0, 'marginRight': 0,
        }, sid)
        raw = base64.b64decode(pdf_res['result']['data'])
        pdf_path.write_bytes(raw)
        pages = len(re.findall(rb'/Type\s*/Page\b', raw))
        print(f"OK {pdf_path.name} | pages={pages} | size={round(len(raw)/1024,1)}KB")

    cdp('Target.detachFromTarget', {'sessionId': sid})
    cdp('Target.closeTarget', {'targetId': tid})
    ws.close()


if __name__ == "__main__":
    main()
