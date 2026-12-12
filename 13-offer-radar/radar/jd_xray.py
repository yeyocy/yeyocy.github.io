# -*- coding: utf-8 -*-
"""JD 反画饼透视镜：18 类红灯排雷 + 硬门槛抽取 + 5 维能力雷达 + 简历选版推荐。

设计原则
--------
1. **规则是数据，不是 if-else 森林**。18 类规则、硬门槛、5 维词库全部是表驱动，
   `tools/build_bundle.py` 会把这张表原样导出成 `web/rules_data.js`，JS 侧不再抄一遍词库，
   从源头消掉「Python 说命中 3 条、页面说命中 2 条」这类事故。
2. **权重是整数**。风险分、维度权重全用整数累加，两种语言的浮点误差没有机会出现。
3. **不靠单点词判死刑**。高危信号一律要求「主触发词 + 上下文共现」，例如
   「管培」本身不是坑，「管培 + 提成/地推/陌拜」才是坑；
   「抗压能力强」只记黄灯权重，不和「大小周/单休」混为一谈。
   还带一层 **豁免词**（excludes）：「无责任底薪」「公司提供客户资源」「不加班」这类
   正常写法必须能把规则压回去，否则优质岗会被误杀。
4. **原文可回溯**。每条命中都带 `spans`（原文字符区间），前端直接按区间染色，
   不做二次模糊匹配，保证「高亮的字」和「命中的规则」是同一份证据。
"""

from __future__ import annotations

import re
from typing import Any

# ---------------------------------------------------------------------------
# 18 类应届生高频雷区（红 = 一票否决级；黄 = 需要当面问清楚的留意项）
#   any    : 主触发词，命中任一即进入候选
#   all    : 上下文共现组，[[a,b],[c]] 表示「a 或 b」且「c」都要出现
#   none   : 豁免词，命中任一即撤销本条（正常写法保护）
# ---------------------------------------------------------------------------
RULES: list[dict[str, Any]] = [
    {
        "code": "R01", "key": "onsite_collection", "severity": "red", "weight": 42,
        "family": "岗位性质", "label": "疑似线下催收 / 外勤回款岗",
        "any": [r"(现场等候|现场蹲守|上门走访|上门催收|外勤走访|上门拜访客户)", r"(案件回款|回款提成|催收回款|逾期账款|欠款回收|清收)"],
        "all": [[r"(现场|上门|外勤|走访)"], [r"(回款|催收|逾期|欠款|清收|案件)"]],
        "none": [r"(无需|不涉及|不做)(上门|催收|外勤)"],
        "advice": "把「现场」「回款」这些词放一起念一遍：这不是法务助理，是把催收话术包装成了合规岗。",
        "ask": "团队每天有多少时间在现场？回款提成占收入比例是多少？",
    },
    {
        "code": "R02", "key": "no_base_salary", "severity": "red", "weight": 40,
        "family": "薪酬结构", "label": "无底薪 / 纯提成 / 底薪面议",
        "any": [r"(无底薪|零底薪|纯提成|全提成|提成制|底薪面议|月薪面议|薪水面议|底薪待定|高提成低底薪|没有固定底薪)"],
        "none": [r"(无责任底薪|底薪保障|底薪\+提成|固定底薪)"],
        "advice": "没有固定底薪意味着你这个月的房租由业绩决定。应届生第一份工作不该自带这种杠杆。",
        "ask": "底薪多少？写进合同吗？试用期是否同薪？",
    },
    {
        "code": "R03", "key": "bring_resources", "severity": "red", "weight": 38,
        "family": "岗位性质", "label": "要求自带客户 / 资源 / 人脉",
        "any": [r"(自带(客户|资源|人脉|渠道|流量)|带资进组|资源自备|自备客户|自带生源)"],
        "none": [r"(无需自带|不需要自带|公司提供(客户|资源|渠道)|提供现成客户)"],
        "advice": "「自带资源」翻译过来是：公司不打算给你获客成本。",
        "ask": "客户线索由公司提供还是自己找？获客预算谁出？",
    },
    {
        "code": "R04", "key": "training_fee", "severity": "red", "weight": 45,
        "family": "资金安全", "label": "入职/培训要交钱（培训费、押金、服装费）",
        "any": [r"(培训费|押金|保证金|服装费|工装费|设备押金|入职费|建档费|体检费自理|材料费)"],
        "all": [[r"(交|缴|收|付|垫付|自理|扣)"], [r"(培训|押金|保证金|服装|工装|设备|入职|建档|材料|体检)"]],
        "none": [r"(不收取任何费用|无需缴纳|免费培训|费用由公司承担)"],
        "advice": "《劳动合同法》第九条明确禁止用人单位向劳动者收取财物。看到这条可以直接截图留证。",
        "ask": "入职前后需要我支付任何费用吗？请书面确认。",
    },
    {
        "code": "R05", "key": "unpaid_trial", "severity": "red", "weight": 44,
        "family": "资金安全", "label": "无薪试岗 / 免费试岗 / 实习期无薪",
        "any": [r"(无薪(试岗|试用|培训|实习)|试岗期?无薪|免费试岗|白干|不发工资|实习期无薪|无薪资实习)"],
        "none": [r"(带薪(试岗|培训|实习)|实习补贴|按时薪结算)"],
        "advice": "「先试岗一周看合不合适」= 免费劳动力。真要试，请要求按日结薪。",
        "ask": "试岗期是否签协议、是否计薪？",
    },
    {
        "code": "R06", "key": "all_round_errands", "severity": "red", "weight": 28,
        "family": "岗位职责", "label": "全能打杂：一人多岗、身兼数职",
        "any": [r"(一人多岗|身兼数职|多面手|什么都要做|啥都干|打杂|杂活|兼顾|一人(负责|干|做|管))"],
        "all": [[r"(行政|前台|助理|考勤|采购)"], [r"(运营|新媒体|文案|设计|客服|销售|采购|考勤|团建|财务|人事)"]],
        "none": [r"(专人专岗|分工明确|有明确岗位职责)"],
        "advice": "一人干三个岗，简历上写不出一个岗的深度。应届生最贵的是「能练出手艺的岗位」。",
        "ask": "这个岗位归属哪个部门？日常 70% 时间花在哪件事上？",
    },
    {
        "code": "R07", "key": "no_mentor", "severity": "red", "weight": 26,
        "family": "成长路径", "label": "无导师 / 无培训 / 上手即战",
        "any": [r"(无导师|没有导师|无培训(体系)?|自行摸索|自学成才|上手即战|来了就能干|独立扛|无人带)"],
        "none": [r"(导师制|一对一带教|安排导师|配备导师|带教老师|mentor|师徒制)"],
        "advice": "「没人带，自己摸索」在应届第一年等于用你的时间给公司试错。",
        "ask": "带教人是谁？他同时带几个人？前三个月有没有明确的学习清单？",
    },
    {
        "code": "R08", "key": "implicit_overtime", "severity": "amber", "weight": 12,
        "family": "工作强度", "label": "隐性加班话术（抗压 / 弹性 / 随时响应）",
        "any": [r"(抗压能力?强|能承受.{0,4}(高强度|压力)|弹性工作|弹性上班|随时响应|on ?call|结果导向)"],
        "all": [[r"(抗压|弹性|随时响应|结果导向)"], [r"(加班|响应|冲刺|随时|强度|出差)"]],
        "none": [r"(不加班|无加班|准点下班|双休|周末不打扰)"],
        "advice": "「抗压能力强」是这份 JD 里唯一没写清楚的东西：到底多强，得问出来。",
        "ask": "部门最近三个月的平均下班时间是几点？周末需要回消息吗？",
    },
    {
        "code": "R09", "key": "illegal_hours", "severity": "red", "weight": 34,
        "family": "工作强度", "label": "工时明显越界（单休 / 大小周 / 两班倒）",
        "any": [r"(单休|周休(一|1)天|月休(1|2|3|4|[一二两三四])天|大小周|做六休一|两班倒|三班倒|夜班|996|早9晚9|每周6天|无固定(休息日|周末|双休))"],
        "none": [r"(双休|周末双休|做五休二|弹性双休)"],
        "advice": "单休一年比双休多上 52 天班，折合两个月。这个成本要算进 offer 比较里。",
        "ask": "是双休还是单休？法定节假日怎么调休？",
    },
    {
        "code": "R10", "key": "trainee_as_sales", "severity": "red", "weight": 36,
        "family": "岗位性质", "label": "「管培生」实为销售岗",
        "any": [r"(管培|储备干部|储备经理|管理培训生|储备店长)"],
        "all": [[r"(管培|储备干部|储备经理|管理培训生|储备店长)"], [r"(提成|业绩|地推|陌拜|扫楼|电销|电话销售|开发客户|销售指标|拜访客户|签单)"]],
        "none": [r"(不涉及销售|非销售岗|无销售指标)"],
        "advice": "管培+提成+扫楼，这个组合的意思是「销售岗，但头衔好听」。",
        "ask": "轮岗包含哪几个部门？定岗后是销售序列还是职能序列？",
    },
    {
        "code": "R11", "key": "cold_call", "severity": "red", "weight": 30,
        "family": "岗位性质", "label": "电销 / 陌拜 / 地推获客",
        "any": [r"(电话销售|电销|陌拜|扫楼|地推|外呼|陌生拜访|开发新客户)"],
        "none": [r"(不涉及(电话|销售|外呼)|非销售岗|无需开发客户)"],
        "advice": "先确认这是不是你要练的能力。电销能练抗压，但练不出产品或专业能力。",
        "ask": "每天外呼量要求多少？客户名单公司给还是自己找？",
    },
    {
        "code": "R12", "key": "kpi_pressure", "severity": "red", "weight": 30,
        "family": "考核机制", "label": "硬性 KPI / 末位淘汰 / 完不成扣钱",
        "any": [r"(日呼\s?\d{2,}\s?通|(每日|每天)(外呼|呼|打)\s?\d{2,}|每月\s?\d+\s?单|签单指标\s?\d+\s?单|末位淘汰|完不成.{0,6}(扣|罚)|KPI(考核)?(严格|硬性|一票)|考核不达标.{0,6}(辞退|淘汰))"],
        "none": [r"(无硬性KPI|不设淘汰|不以(通话|数量)考核)"],
        "advice": "把 KPI 数字抄下来问自己：这个数字靠努力能达到，还是靠运气？",
        "ask": "上一个做这个岗位的人，三个月内的达成率是多少？",
    },
    {
        "code": "R13", "key": "social_insurance", "severity": "red", "weight": 32,
        "family": "劳动权益", "label": "社保公积金打折 / 转正才缴",
        "any": [r"(试用期.{0,6}不缴|转正后(才)?(缴|上|交)社保|五险一金(面议|转正后)|不缴社保|社保补贴|公积金(转正|满一年))"],
        "none": [r"(入职即缴|当月缴纳|五险一金齐全|按实际工资缴纳)"],
        "advice": "社保从入职当月就该缴。用「补贴」代替社保，是把你未来的医保和养老金折现成了现金。",
        "ask": "社保公积金是入职即缴吗？缴纳基数按实际工资还是最低基数？",
    },
    {
        "code": "R14", "key": "vague_duty", "severity": "amber", "weight": 14,
        "family": "岗位职责", "label": "职责模糊：领导交办 / 服从安排",
        "any": [r"(领导交办|交办的其他|服从(领导)?安排|临时性(工作|任务)|听从指挥|机动支援)"],
        "none": [r"(岗位职责明确|有清晰的岗位说明书)"],
        "advice": "「其他领导交办的事」是这份 JD 里弹性最大的一句，问清楚它通常指什么。",
        "ask": "除了写明的职责，过去半年这个岗位临时加过哪些活？",
    },
    {
        "code": "R15", "key": "dispatch_outsourcing", "severity": "amber", "weight": 16,
        "family": "用工形式", "label": "劳务派遣 / 外包驻场 / 第三方合同",
        "any": [r"(劳务派遣|外包(驻场|岗位|员工)|第三方(合同|用工)|驻场(开发|客服|审核|运维)|人力外包|派遣制)"],
        "none": [r"(正式编制|直签合同|自有员工)"],
        "advice": "不是不能去，但要提前知道自己签的是谁的合同、年终和晋升走哪条线。",
        "ask": "劳动合同与哪家公司签？晋升和调薪由谁评定？",
    },
    {
        "code": "R16", "key": "bond_deposit", "severity": "red", "weight": 46,
        "family": "资金安全", "label": "押证件 / 违约金 / 服务期协议",
        "any": [r"(押(身份证|毕业证|证件)|扣(身份证|毕业证)|违约金|服务期(协议|违约金)|培训贷|分期(付|还)培训)"],
        "none": [r"(不押证件|无违约金|不设服务期)"],
        "advice": "除专项培训与竞业限制外，用人单位约定违约金在法律上站不住。押证件更是明令禁止。",
        "ask": "合同里有服务期或违约金条款吗？可以先看合同再签吗？",
    },
    {
        "code": "R17", "key": "discrimination", "severity": "amber", "weight": 18,
        "family": "合规风险", "label": "性别 / 外貌 / 身高限制",
        "any": [r"(限(男|女)性?|仅限(男|女)|男生优先|女生优先|形象气质佳|外貌端正|身高1\d{2}以上|五官端正)"],
        "none": [r"(不限性别|男女不限)"],
        "advice": "这类要求涉嫌就业歧视。可以照投，但把它记进「这家公司的合规水位」里。",
        "ask": "岗位对身体条件有硬性要求吗？具体依据是什么？",
    },
    {
        "code": "R18", "key": "hype_pay", "severity": "amber", "weight": 16,
        "family": "薪酬结构", "label": "画饼式薪酬（上不封顶 / 轻松过万 / 包吃住）",
        "any": [r"(上不封顶|月入(过万|上万|1\d{4})|轻松(月入|过万)|躺赚|包吃包住|年薪(20|30|50)万)"],
        "none": [r"(薪资范围|月薪\d|明确薪酬|13薪|14薪)"],
        "advice": "「上不封顶」的上一句通常是「下不保底」。要问的是下限，不是上限。",
        "ask": "这个岗位的薪资区间是多少？写进 offer 的固定部分是多少？",
    },
]

# ---------------------------------------------------------------------------
# 硬门槛排雷（不是「坑」，是「你大概率过不了初筛」）
#   level: hard = 明确硬门槛；soft = 明确写着「优先」，可争取
# ---------------------------------------------------------------------------
HARD_GATES: list[dict[str, Any]] = [
    {"code": "G01", "key": "edu_985", "level": "hard", "weight": 18,
     "label": "院校门槛：985 / 211 / 双一流",
     "any": [r"(985|211|双一流|重点院校|重点大学|知名高校)"],
     "note": "院校名单是机器筛的第一道闸，非目标院校投递前先确认是否真的卡。"},
    {"code": "G02", "key": "edu_master", "level": "hard", "weight": 16,
     "label": "学历门槛：硕士起 / 仅限硕士",
     "any": [r"(仅限硕士|硕士及以上|硕士研究生(及以上)?|硕士起步|研究生学历)"],
     "note": "本科投硕士岗，简历大概率在系统里就被过滤，不必浪费投递次数。"},
    {"code": "G03", "key": "edu_master_pref", "level": "soft", "weight": 8,
     "label": "学历倾向：硕士优先",
     "any": [r"(硕士优先|研究生优先|本科及以上.{0,8}硕士优先)"],
     "note": "「优先」不是硬卡，但有硕士竞争者时你会排在后面。"},
    {"code": "G04", "key": "edu_tier", "level": "soft", "weight": 8,
     "label": "学历口径：全日制 / 统招本科 / 一本以上",
     "any": [r"(全日制本科|统招本科|统招全日制|一本(院校)?以上|本科一批|第一批次)"],
     "note": "这类口径常见于国企与部分外企网申，填表时按学信网口径如实填。"},
    {"code": "G05", "key": "cet6", "level": "soft", "weight": 9,
     "label": "语言门槛：CET-6 / 六级 / 英语流利",
     "any": [r"(CET-?6|大学英语六级|英语六级|六级\d{3}分|英语流利|fluent English)"],
     "note": "六级是快消与外企的常见隐形闸门，没过就别把英语写进简历首位。"},
    {"code": "G06", "key": "gpa", "level": "soft", "weight": 9,
     "label": "成绩门槛：GPA / 专业排名",
     "any": [r"(GPA\s?3\.\d|绩点3\.\d|专业前\d+%|年级前\d+%|排名前\d+%)"],
     "note": "成绩门槛通常只在网申表单里校验，简历里主动写排名反而加分。"},
    {"code": "G07", "key": "certificate", "level": "hard", "weight": 14,
     "label": "证书门槛：法考 / CPA / 教师资格",
     "any": [r"(法律职业资格|法考|司法考试|CPA|注册会计师|教师资格证|CFA)"],
     "note": "证书类硬门槛没有替代路径，缺证就换岗，别赌「优秀可以破例」。"},
    {"code": "G08", "key": "onboard", "level": "soft", "weight": 6,
     "label": "到岗要求：立即到岗 / 全职实习 6 个月",
     "any": [r"(立即到岗|随时到岗|一周内到岗|全职实习(6|六)个月|实习期(6|六)个月以上|每周(5|五)天)"],
     "note": "到岗时间是应届生最容易被刷的真实原因，先看自己课表能不能满足。"},
    {"code": "G09", "key": "major_limit", "level": "soft", "weight": 6,
     "label": "专业限制：仅限法学 / 专业对口",
     "any": [r"(仅限法学|法学专业|专业对口|限\S{2,6}专业|相关专业背景)"],
     "note": "专业限制在国企与法务岗最常见，跨专业投递要在开场第一句解释清楚。"},
    {"code": "G10", "key": "party", "level": "soft", "weight": 5,
     "label": "政治面貌：党员优先",
     "any": [r"(党员优先|中共党员|政治面貌)"],
     "note": "央国企综合岗的常见加分项，非党员也可以投，但别把它写进自我介绍去凑。"},
]

DIM_ORDER = ["biz_product", "ai_tool_eval", "legal_compliance", "cross_team", "data_review"]

DIM_LABEL = {
    "biz_product": "业务 / 产品拆解",
    "ai_tool_eval": "AI 工具 / 评测",
    "legal_compliance": "法务 / 合规底线",
    "cross_team": "跨部门沟通推进",
    "data_review": "数据分析复盘",
}

DIM_SHORT = {
    "biz_product": "业务产品",
    "ai_tool_eval": "AI评测",
    "legal_compliance": "法务合规",
    "cross_team": "沟通推进",
    "data_review": "数据复盘",
}

# 维度词库：term -> 权重（整数）。同一词最多计 2 次，避免长 JD 靠复读刷分。
DIM_LEXICON: dict[str, dict[str, int]] = {
    "biz_product": {
        "产品": 3, "需求": 3, "PRD": 5, "原型": 5, "用户": 3, "业务": 3, "场景": 2,
        "竞品": 4, "增长": 4, "商业化": 5, "转化": 3, "运营": 2, "用户研究": 5,
        "需求文档": 5, "产品设计": 5, "功能": 2, "体验": 3, "行业研究": 4, "策略": 2,
    },
    "ai_tool_eval": {
        "AI": 4, "大模型": 5, "LLM": 5, "Prompt": 5, "提示词": 5, "评测": 5, "调优": 4,
        "Agent": 5, "RAG": 5, "模型": 3, "语料": 4, "标注": 3, "幻觉": 4, "微调": 4,
        "数据集": 4, "生成式": 4, "智能体": 5, "算法": 3,
    },
    "legal_compliance": {
        "法务": 6, "合规": 6, "合同": 5, "风险": 3, "审查": 4, "条款": 4,
        "数据安全": 5, "个人信息保护": 6, "监管": 5, "政策": 4, "诉讼": 5,
        "知识产权": 5, "劳动法": 5, "风控": 5, "法律": 5, "备案": 4,
    },
    "cross_team": {
        "沟通": 4, "协调": 4, "推进": 4, "跨部门": 6, "对接": 4, "协作": 4,
        "推动": 3, "对齐": 4, "汇报": 3, "项目管理": 5, "谈判": 4, "组织": 3, "宣讲": 3,
    },
    "data_review": {
        "数据": 3, "分析": 4, "SQL": 5, "Excel": 4, "指标": 5, "复盘": 5, "埋点": 5,
        "报表": 4, "看板": 4, "BI": 4, "统计": 4, "转化率": 4, "归因": 5, "漏斗": 5, "A/B": 5,
    },
}

# 岗位族先验：JD 写得再模糊，标题也能透露它到底要什么能力
ROLE_FAMILIES: list[dict[str, Any]] = [
    {"key": "legal", "label": "法务 / 合规", "terms": ["法务", "合规", "风控", "知识产权", "诉讼", "律师", "法律"],
     "prior": {"legal_compliance": 14, "cross_team": 3, "biz_product": 2}},
    {"key": "ai_product", "label": "AI 产品 / 产品", "terms": ["AI产品", "产品经理", "产品运营", "产品实习", "助理产品", "产品助理", "产品设计"],
     "prior": {"biz_product": 14, "ai_tool_eval": 8, "data_review": 3}},
    {"key": "data", "label": "数据 / 分析", "terms": ["数据分析", "数据科学", "BI", "商业分析", "算法", "数据治理"],
     "prior": {"data_review": 14, "ai_tool_eval": 5, "biz_product": 3}},
    {"key": "ops", "label": "运营 / 内容", "terms": ["运营", "内容", "新媒体", "社区", "活动", "增长"],
     "prior": {"biz_product": 10, "data_review": 6, "cross_team": 4}},
    {"key": "mgmt_trainee", "label": "管培 / 储备", "terms": ["管培", "储备干部", "管理培训生", "培训生", "储备店长"],
     "prior": {"cross_team": 10, "biz_product": 5, "data_review": 3}},
    {"key": "hr", "label": "HR / 人力", "terms": ["HR", "人力", "招聘", "组织发展", "薪酬", "培训专员"],
     "prior": {"cross_team": 12, "data_review": 3, "biz_product": 2}},
    {"key": "sales", "label": "销售 / BD", "terms": ["销售", "BD", "商务拓展", "客户经理", "渠道"],
     "prior": {"cross_team": 10, "biz_product": 4, "data_review": 3}},
]

# 简历选版：组织协调类岗位用「含社团版」，专业硬技能类岗位用「去社团版」
RESUME_PROFILES: dict[str, dict[str, Any]] = {
    "no_club": {
        "code": "no_club",
        "version": "去社团版（A 版：实习 + 项目 + 专业能力）",
        "short": "去社团版",
        "why": "这个岗位筛的是可验证的专业产出，学生组织经历在这里只占版面不占分。",
        "keep": ["法务 / 合规相关的实习与项目细节", "AI 工具与评测的实操证据（含工具链、产出物）", "可量化的结果（处理了多少条、错了多少、省了多少时间）"],
        "drop": ["学生会 / 社团职务与活动组织", "与岗位无关的校园比赛经历", "自我评价里的形容词段落"],
    },
    "with_club": {
        "code": "with_club",
        "version": "含社团版（B 版：实习 + 项目 + 组织协调证据）",
        "short": "含社团版",
        "why": "这个岗位每天都在跟人打交道，「组织过什么、推动了谁」本身就是岗位能力证据。",
        "keep": ["学生组织里带团队 / 拉资源 / 办活动的具体数字", "跨部门或跨组织的协调案例", "实习中的沟通与推进细节"],
        "drop": ["纯技术细节的堆砌", "与沟通无关的课程罗列"],
    },
}

RESUME_BY_FAMILY = {
    "legal": "no_club", "ai_product": "no_club", "data": "no_club",
    "ops": "with_club", "mgmt_trainee": "with_club", "hr": "with_club", "sales": "with_club",
    "unknown": "no_club",
}

# 正向信号：不是免责，是让报告别只有红灯，也让「优质岗为什么优质」有据可查
POSITIVE_SIGNALS: list[dict[str, Any]] = [
    {"code": "P01", "label": "双休明确", "any": [r"(双休|周末双休|做五休二)"]},
    {"code": "P02", "label": "薪资区间明确", "any": [r"(\d{3,5}\s?[-~至]\s?\d{3,5}\s?元|\d+[kK]\s?[-~]\s?\d+[kK]|薪资范围)"]},
    {"code": "P03", "label": "有带教 / 导师制", "any": [r"(导师制|一对一带教|带教老师|有导师|师徒制)"]},
    {"code": "P04", "label": "五险一金齐全", "any": [r"(五险一金(齐全|全额)|入职即缴|六险一金)"]},
    {"code": "P05", "label": "职责边界清晰", "any": [r"(岗位职责明确|专人专岗|清晰的岗位说明书|分工明确)"]},
    {"code": "P06", "label": "官方直招 / 校招通道", "any": [r"(校园招聘|校招官网|官方直招|网申通道|校招专区)"]},
    {"code": "P07", "label": "有明确培养路径", "any": [r"(培养计划|成长路径|轮岗(计划|机制)|晋升通道)"]},
    {"code": "P08", "label": "不涉及销售指标", "any": [r"(不涉及销售|非销售岗|无销售指标)"]},
]

VERDICT_RED = 45          # 分数阈值（仅用于文案里的强度说明）
AMBER_MIN = 18            # 只靠黄灯累计到这个分数才转黄
CRITICAL_WEIGHT = 26      # 单条红规则权重达到这个值即可一票判红

VERDICT_TEXT = {
    "red": "红灯：命中高危信号，建议先别急着投，把这几个问题问清楚再说。",
    "amber": "黄灯：没有致命伤，但有需要当面核实的点，问清楚再投不迟。",
    "green": "绿灯：这份 JD 没写出明显坑位，可以正常准备投递。",
}

SUMMARY_TPL = {
    "red": "命中 %d 类高危信号，其中最高权重的是「%s」。",
    "amber": "命中 %d 处留意项，没有一票否决级信号。",
    "green": "未命中 18 类高危信号，硬门槛 %d 项需自行核对。",
}


# ---------------------------------------------------------------------------
# 内部工具
# ---------------------------------------------------------------------------
def _norm(text: str) -> str:
    """把全角标点与空白归一，但**长度保持不变**，这样 spans 依然落在原文上。"""
    out = []
    for ch in text:
        o = ord(ch)
        if o == 0x3000:
            out.append(" ")
        elif 0xFF01 <= o <= 0xFF5E:
            out.append(chr(o - 0xFEE0))
        else:
            out.append(ch)
    return "".join(out)


def _find_all(text: str, patterns: list[str]) -> list[list[int]]:
    spans: list[list[int]] = []
    for p in patterns:
        for m in re.finditer(p, text):
            if m.end() > m.start():
                spans.append([m.start(), m.end()])
    spans.sort()
    # 去重 + 去掉被更长区间包含的碎片
    out: list[list[int]] = []
    for s, e in spans:
        if out and s <= out[-1][1] and e <= out[-1][1]:
            continue
        out.append([s, e])
    return out


def _has(text: str, pattern: str) -> bool:
    return re.search(pattern, text) is not None


def _rule_hit(rule: dict[str, Any], text: str) -> dict[str, Any] | None:
    spans = _find_all(text, rule["any"])
    if not spans:
        return None
    for group in rule.get("all", []):
        if not _find_all(text, group):
            return None
    for pat in rule.get("none", []):
        if _has(text, pat):
            return None
    return {
        "code": rule["code"], "key": rule["key"], "label": rule["label"],
        "severity": rule["severity"], "weight": rule["weight"], "family": rule["family"],
        "spans": spans,
        "evidence": text[spans[0][0]:spans[0][1]],
        "advice": rule.get("advice", ""),
        "ask": rule.get("ask", ""),
    }


def _gate_hit(gate: dict[str, Any], text: str) -> dict[str, Any] | None:
    spans = _find_all(text, gate["any"])
    if not spans:
        return None
    return {
        "code": gate["code"], "key": gate["key"], "label": gate["label"],
        "level": gate["level"], "weight": gate["weight"],
        "spans": spans, "evidence": text[spans[0][0]:spans[0][1]],
        "note": gate.get("note", ""),
    }


def _count_terms(low: str, lex: dict[str, int]) -> tuple[int, list[str]]:
    total = 0
    used: list[str] = []
    for term, w in lex.items():
        c = low.count(term.lower())
        if c <= 0:
            continue
        used.append(term)
        total += w * min(c, 2)
    return total, used


def _largest_remainder(raw: dict[str, int]) -> dict[str, int]:
    """把整数权重折算成和为 100 的百分比（最大余数法，两端可逐位复现）。"""
    s = sum(raw.values())
    if s <= 0:
        return {k: 0 for k in DIM_ORDER}
    exact = {k: raw[k] * 100.0 / s for k in DIM_ORDER}
    floor = {k: int(exact[k]) for k in DIM_ORDER}
    rest = 100 - sum(floor.values())
    order = sorted(DIM_ORDER, key=lambda k: (-(exact[k] - floor[k]), DIM_ORDER.index(k)))
    for i in range(rest):
        floor[order[i % len(order)]] += 1
    return floor


# ---------------------------------------------------------------------------
# 公开 API
# ---------------------------------------------------------------------------
def detect_family(text: str) -> dict[str, str]:
    for fam in ROLE_FAMILIES:
        for t in fam["terms"]:
            if t in text:
                return {"key": fam["key"], "label": fam["label"]}
    return {"key": "unknown", "label": "通用岗"}


def score_dims(text: str) -> dict[str, Any]:
    low = text.lower()
    fam = detect_family(text)
    prior = {}
    for f in ROLE_FAMILIES:
        if f["key"] == fam["key"]:
            prior = f["prior"]
    raw: dict[str, int] = {}
    terms: dict[str, list[str]] = {}
    for dim in DIM_ORDER:
        base, used = _count_terms(low, DIM_LEXICON[dim])
        terms[dim] = used
        raw[dim] = base + int(prior.get(dim, 0))
    pct = _largest_remainder(raw)
    top = max(DIM_ORDER, key=lambda d: (raw[d], -DIM_ORDER.index(d)))
    return {"raw": raw, "pct": pct, "terms": terms, "top": top, "family": fam, "prior": prior}


def recommend_resume(text: str, dims: dict[str, Any]) -> dict[str, Any]:
    fam = dims["family"]["key"]
    code = RESUME_BY_FAMILY.get(fam)
    if code is None:
        code = "with_club" if dims["top"] == "cross_team" else "no_club"
    prof = RESUME_PROFILES[code]
    return {
        "code": code, "version": prof["version"], "short": prof["short"],
        "why": prof["why"], "keep": list(prof["keep"]), "drop": list(prof["drop"]),
        "family": fam,
    }


def inspect(text: str, with_opening: bool = True) -> dict[str, Any]:
    """核心入口：一段 JD 文本 → 结构化体检报告。所有数值都是整数或有固定精度的浮点。"""
    src = text or ""
    norm = _norm(src)

    hits = [h for h in (_rule_hit(r, norm) for r in RULES) if h]
    hits.sort(key=lambda h: (h["spans"][0][0], h["code"]))
    gates = [g for g in (_gate_hit(g, norm) for g in HARD_GATES) if g]

    red_w = sum(h["weight"] for h in hits if h["severity"] == "red")
    amber_w = sum(h["weight"] for h in hits if h["severity"] == "amber")
    gate_w = sum(g["weight"] for g in gates)
    score = min(100, red_w + amber_w + gate_w)
    red_cnt = sum(1 for h in hits if h["severity"] == "red")
    critical = any(h["severity"] == "red" and h["weight"] >= CRITICAL_WEIGHT for h in hits)

    if critical or score >= VERDICT_RED:
        verdict = "red"
    elif amber_w + gate_w >= AMBER_MIN:
        verdict = "amber"
    else:
        verdict = "green"

    positives = []
    for p in POSITIVE_SIGNALS:
        spans = _find_all(norm, p["any"])
        if spans:
            positives.append({"code": p["code"], "label": p["label"],
                              "spans": spans, "evidence": norm[spans[0][0]:spans[0][1]]})

    dims = score_dims(norm)
    resume = recommend_resume(norm, dims)

    # 高亮区间：所有规则命中的并集（前端据此染色，颜色按最高危的规则取）
    marks = []
    for h in hits:
        for s, e in h["spans"]:
            marks.append({"s": s, "e": e, "code": h["code"], "sev": h["severity"], "label": h["label"]})
    for g in gates:
        for s, e in g["spans"]:
            marks.append({"s": s, "e": e, "code": g["code"], "sev": "gate", "label": g["label"]})
    marks.sort(key=lambda m: (m["s"], -m["e"]))

    top_label = hits[0]["label"] if hits else "无"
    if verdict == "red":
        summary = SUMMARY_TPL["red"] % (len(hits), top_label)
    elif verdict == "amber":
        summary = SUMMARY_TPL["amber"] % len(hits)
    else:
        summary = SUMMARY_TPL["green"] % len(gates)

    out = {
        "text": src,
        "norm_len": len(norm),
        "verdict": verdict,
        "score": score,
        "red_weight": red_w,
        "amber_weight": amber_w,
        "gate_weight": gate_w,
        "red_count": red_cnt,
        "hits": hits,
        "gates": gates,
        "positives": positives,
        "marks": marks,
        "dims": {"raw": dims["raw"], "pct": dims["pct"], "top": dims["top"],
                 "family": dims["family"], "terms": dims["terms"]},
        "resume": resume,
        "summary": summary,
        "verdict_text": VERDICT_TEXT[verdict],
    }
    if with_opening:
        from radar import ai_smell  # 延迟导入，避免循环
        out["openings"] = suggest_opening(norm, dims, out)
        out["opening_scores"] = [ai_smell.score(o["text"])["score"] for o in out["openings"]]
    return out


def suggest_opening(text: str, dims: dict[str, Any], res: dict[str, Any]) -> list[dict[str, str]]:
    """按 JD 的真实痛点生成 2–3 句口语开场（随后会被 AI 味检测器再扫一遍）。

    刻意写成「有具体动作 + 有具体数字位置 + 反问」的结构：面试官一眼能看出这不是模板。
    """
    fam = dims["family"]["key"]
    top = dims["top"]
    out: list[dict[str, str]] = []

    if fam == "legal":
        out.append({"tag": "合规口径切入", "text": "您好，看到这个岗位要处理合规审查和风险条款。我在律所实习时按「先看责任条款、再看违约」的顺序过过一批合同，想请教这个岗位主要审哪一类文本？"})
    elif fam in ("ai_product", "data"):
        out.append({"tag": "工具链切入", "text": "您好，岗位里提到 AI 评测和数据分析。我自己搭过一套提示词评测表，把模型的错误分成了几类。想了解团队现在主要评估哪几个指标？"})
    elif fam in ("ops", "mgmt_trainee"):
        out.append({"tag": "结果切入", "text": "您好，看到这个岗位要跟进活动和转化。我在实习时负责过一场活动，从物料到复盘都是我跑的，最后把报名到到场的转化从一半提到七成。想了解团队现在的核心指标是哪一个？"})
    elif fam == "hr":
        out.append({"tag": "流程切入", "text": "您好，这个岗位偏招聘全流程。我之前帮学院做过一次招聘会的岗位对接，知道候选人在等回复的时候最在意什么。想请教团队目前招聘节奏是怎样的？"})
    else:
        out.append({"tag": "专业切入", "text": "您好，我看了岗位要求里提到的几项能力，其中一项我在实习里做过完整的闭环（从需求到落地）。想确认下这个岗位现在最急的是哪块？"})

    if res["gates"]:
        g = res["gates"][0]
        out.append({"tag": "主动对齐门槛", "text": "还有个想提前问的：「%s」这条会不会卡人？我这边是%s，卡在这里就不浪费您时间了。" % (
            g["evidence"], "符合条件的" if g["level"] == "soft" else "可能需要您帮我判断的")})
    if res["hits"]:
        h = res["hits"][0]
        out.append({"tag": "把疑虑问在前面", "text": "还想问一句：JD 里「%s」具体指什么？我怕自己理解的和团队要的不是同一件事。" % h["evidence"]})
    else:
        out.append({"tag": "落到具体动作", "text": "我这边可以随时到岗，简历里附了一份针对这个岗位改过的一页版，您方便的时候看一眼，哪里不对我马上改。"})

    return out[:3]


def evaluate(texts_with_labels: list[dict[str, Any]]) -> dict[str, Any]:
    """给 eval.py 用：跑一批带标注的 JD，算红灯召回 / 误报。"""
    tp = fn = fp = tn = 0
    tp_w = fn_w = fp_w = tn_w = 0
    rule_hit = 0
    rule_total = 0
    missed: list[dict[str, Any]] = []
    false_alarms: list[dict[str, Any]] = []
    for row in texts_with_labels:
        res = inspect(row["text"], with_opening=False)
        flagged = res["verdict"] == "red"
        warned = res["verdict"] in ("red", "amber")
        truth = row["label"] == "risk"
        if truth and flagged:
            tp += 1
        elif truth and not flagged:
            fn += 1
            missed.append({"id": row["id"], "verdict": res["verdict"], "score": res["score"],
                           "expected": row.get("expected_rules", []),
                           "got": [h["code"] for h in res["hits"]]})
        elif not truth and flagged:
            fp += 1
            false_alarms.append({"id": row["id"], "score": res["score"],
                                 "got": [h["code"] for h in res["hits"]]})
        else:
            tn += 1
        # 放宽口径：判红或判黄都算「提示到了」，用来解释「判黄未判红」的那部分
        if truth and warned:
            tp_w += 1
        elif truth:
            fn_w += 1
        elif warned:
            fp_w += 1
        else:
            tn_w += 1
        for code in row.get("expected_rules", []):
            rule_total += 1
            if any(h["code"] == code for h in res["hits"]):
                rule_hit += 1
    n_risk = tp + fn
    n_good = fp + tn
    return {
        "n": len(texts_with_labels), "n_risk": n_risk, "n_good": n_good,
        "tp": tp, "fn": fn, "fp": fp, "tn": tn,
        "recall": round(tp / n_risk, 4) if n_risk else 0.0,
        "fp_rate": round(fp / n_good, 4) if n_good else 0.0,
        "recall_warn": round(tp_w / n_risk, 4) if n_risk else 0.0,
        "fp_warn": round(fp_w / n_good, 4) if n_good else 0.0,
        "rule_recall": round(rule_hit / rule_total, 4) if rule_total else 0.0,
        "rule_hits": rule_hit, "rule_total": rule_total,
        "missed": missed, "false_alarms": false_alarms,
    }


def rule_catalog() -> list[dict[str, Any]]:
    """给前端「规则库」抽屉用：不暴露正则，只给可读说明。"""
    return [{
        "code": r["code"], "label": r["label"], "severity": r["severity"],
        "weight": r["weight"], "family": r["family"], "advice": r.get("advice", ""),
        "ask": r.get("ask", ""), "pattern_count": len(r["any"]) + len(r.get("none", [])),
        "needs_context": bool(r.get("all")),
    } for r in RULES]


# ---------------------------------------------------------------------------
# Tab 1 的 5 个一键案例：覆盖 红灯 / 黄灯 / 绿灯 三种结论与 5 类岗位
# 每条都保留了真实 JD 的排版（编号、分号、公司话术），因为排版本身也是信号
# ---------------------------------------------------------------------------
PRESETS: list[dict[str, str]] = [
    {
        "id": "P1", "tag": "绿灯 · 该投", "title": "真·AI 产品实习生",
        "expect": "green",
        "text": "AI 产品实习生（大模型应用方向）\n岗位职责：\n1. 参与 AI 产品需求调研，输出 PRD 与交互原型；\n2. 搭建 Prompt 评测集，对大模型输出做抽样评测与调优；\n3. 与算法、运营跨部门协作推进功能落地。\n任职要求：本科及以上，熟悉 LLM 与 Prompt 设计，有 Agent 或 RAG 相关实践优先。\n实习安排：每周到岗 4 天，可实习 6 个月。\n我们提供：导师一对一带教、双休、实习补贴 200-260 元/天。",
    },
    {
        "id": "P2", "tag": "红灯 · 别投", "title": "疑似线下催收伪装法务岗",
        "expect": "red",
        "text": "法务专员（合规催收方向）\n岗位职责：\n1. 负责逾期案件的电话沟通与案件回款跟进，按回款提成；\n2. 对重点客户需现场等候、上门走访，配合函件送达；\n3. 协助整理诉讼材料与证据清单。\n任职要求：法学相关专业，大专及以上，有驾照优先，能接受出差。\n薪资结构：底薪 4000 + 回款提成，上不封顶，表现优秀者月入过万。",
    },
    {
        "id": "P3", "tag": "黄灯 · 先问清楚", "title": "隐性 985 + 六级 快消管培",
        "expect": "amber",
        "text": "市场管培生（快消事业部）\n岗位职责：\n1. 参与品牌年度campaign的策划与执行；\n2. 负责区域终端门店的陈列与促销落地；\n3. 跟进市场费用核销与效果复盘。\n任职要求：985/211 院校本科及以上，CET-6 500 分以上，市场营销相关专业优先；能适应出差。\n培养机制：轮岗 12 个月，配备导师。\n工作时间：双休。",
    },
    {
        "id": "P4", "tag": "绿灯 · 该投", "title": "电商合规策略管培",
        "expect": "green",
        "text": "电商合规策略管培生\n岗位职责：\n1. 负责平台规则与商家行为的合规审查，输出风险处置建议；\n2. 跟踪电子商务法与个人信息保护相关监管动态；\n3. 参与合规策略的数据复盘，推动规则迭代。\n任职要求：法学、公共管理相关专业本科及以上，已通过法律职业资格考试者优先。\n培养机制：导师制带教，轮岗 6 个月。\n福利：双休，入职即缴五险一金，13 薪。",
    },
    {
        "id": "P5", "tag": "红灯 · 别投", "title": "高薪游戏运营秋招",
        "expect": "red",
        "text": "游戏运营（高薪诚聘）\n岗位职责：\n1. 负责游戏公会与玩家的日常维护，通过电话与微信开发新玩家；\n2. 完成每日充值流水指标，业绩不达标扣减绩效；\n3. 配合地推活动与线下赛事执行。\n任职要求：不限学历，抗压能力强，能接受弹性工作与临时加班。\n薪资：底薪 3000 + 提成，上不封顶，包吃包住。\n工作时间：单休，排班制。",
    },
]
