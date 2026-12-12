# -*- coding: utf-8 -*-
"""「AI 味浓度」检测器：给一段打招呼 / 回复文案打 0–100 分，并给出人话改写。

为什么做这个
------------
2027 届秋招我发出去的前 20 条招呼，回读率是 0。复盘时把原文贴进文档一看：
「贵司的业务闭环与我的方法论高度契合，非常荣幸能与您沟通……」——这不是打招呼，
这是把 JD 和公众号黑话搅在一起。后来改成「我做过什么、结果是多少、想问你什么」，
同样的岗位，回读率翻了 3 倍多（见 Tab 3 的 A/B 数据）。

打分口径（整数累加，两端可逐位复现）
--------------------------------------
  buzz      套话浓度：赋能/闭环/沉淀/方法论… 每个词按「HR 的疲劳程度」给分
  structure 结构僵硬：1.2.3. 分点、首先其次最后、超长不分段
  echo      JD 复读：整句抄岗位要求（有 JD 时按 bigram 重合率算，没有时按 JD 黑话密度估）
  salute    过度敬称：每轮都喊「XX 老师好」、贵司、非常荣幸
  empty     空洞：没有数字、没有工具名、只有自我评价形容词
  length    长度异常：打招呼写成小作文，或者短到没有信息量

总分 = 上面六项之和（上限 100）。0–20 自然，21–45 略套，46–70 明显，71+ 是模板本板。
"""

from __future__ import annotations

import re
from typing import Any

# ---------------------------------------------------------------------------
# 词库：term -> (penalty, 改写建议)
# 分值不是拍脑袋：越是被求职博主和 AI 生成器滥用的词，扣得越狠
# ---------------------------------------------------------------------------
BUZZWORDS: dict[str, tuple[int, str]] = {
    "赋能": (12, "「赋能」换成你到底让对方多了什么能力，比如「帮运营把周报从 3 小时压到 20 分钟」"),
    "闭环": (10, "「闭环」换成「从头到尾做完」，然后说清哪几段是你做的"),
    "沉淀": (9, "「沉淀」换成「整理成了一份 X」，给出文件名或份数"),
    "方法论": (10, "「方法论」换成你实际的三步做法，越土越好"),
    "抓手": (10, "「抓手」换成「我先动的那件事」"),
    "底层逻辑": (10, "「底层逻辑」换成「为什么会这样」"),
    "颗粒度": (8, "「颗粒度」换成「细到什么程度」，直接举例"),
    "组合拳": (8, "「组合拳」换成具体做了哪两件事"),
    "链路": (6, "「链路」换成「流程」，或者直接画步骤"),
    "打法": (8, "「打法」换成「我打算怎么做」"),
    "势能": (8, "「势能」这种词在打招呼里没有信息量，删掉"),
    "顶层设计": (8, "「顶层设计」删掉，换成你要解决的第一个具体问题"),
    "降本增效": (8, "「降本增效」换成省了多少钱 / 多少小时"),
    "全链路": (6, "「全链路」换成「从 A 到 B 都跟过」"),
    "拉通": (6, "「拉通」换成「把 X 和 Y 叫到一起对齐」"),
    "对齐": (4, "「对齐」若指开会就说开会，若指确认就说确认"),
    "协同": (4, "「协同」换成「和谁一起做」"),
    "心智": (6, "「心智」删掉，说你观察到的用户行为"),
    "破圈": (6, "「破圈」换成具体涨了多少粉 / 进了哪个渠道"),
    "增长飞轮": (8, "「增长飞轮」删掉，写你跑过的那一轮"),
    "私域": (4, "「私域」若指社群就说社群"),
    "生态位": (8, "「生态位」删掉"),
    "认知": (5, "「认知升级」这类说法删掉，换成你改了什么做法"),
    "价值感": (5, "「价值感」换成对方能拿到什么"),
    "贵司": (10, "「贵司」换成「你们」或直接说公司名，口语里没人这么讲"),
    "非常荣幸": (12, "「非常荣幸」删掉，打招呼不是颁奖致辞"),
    "倍感荣幸": (12, "「倍感荣幸」删掉"),
    "万分感谢": (8, "「万分感谢」换成「谢谢」"),
    "此致敬礼": (10, "「此致敬礼」删掉，这是邮件不是信"),
    "百忙之中": (10, "「感谢您在百忙之中」删掉，HR 每天看 200 条，这句等于没写"),
    "冒昧打扰": (6, "「冒昧打扰」删掉，直接说事"),
    "请多多指教": (6, "「请多多指教」换成具体的一个问题"),
    "期待您的回复": (4, "「期待您的回复」换成「方便的话回我一句就行」"),
    "恳请": (5, "「恳请」换成「想请你」"),
}

# 结构检测用的模板特征
STRUCT_PATTERNS: list[dict[str, Any]] = [
    {"key": "numbered", "label": "1.2.3. 分点模板", "re": r"(^|\n)\s*[1-9][.、)）]\s*\S", "per": 5, "cap": 14,
     "why": "打招呼分点列举是简历摘要的写法，聊天窗口里读起来像自动回复"},
    {"key": "bullet", "label": "项目符号列表", "re": r"(^|\n)\s*[·•●▪\-—]\s*\S", "per": 4, "cap": 10,
     "why": "HR 在手机上看到一串 bullet，第一反应是「群发的」"},
    {"key": "firstly", "label": "首先 / 其次 / 最后 三段式", "re": r"(首先|其次|再次|最后一点|综上所述)", "per": 8, "cap": 20,
     "why": "三段式是作文腔，口语里一句「我先说结论」就够了"},
    {"key": "ordinal", "label": "第一、第二 枚举", "re": r"(第一[，,、]|第二[，,、]|第三[，,、])", "per": 6, "cap": 12,
     "why": "同上，枚举结构会把聊天变成述职"},
    {"key": "exclaim", "label": "感叹号堆砌", "re": r"[!！]", "per": 2, "cap": 6,
     "why": "感叹号越多，越像营销话术"},
    {"key": "semicolon", "label": "分号串句", "re": r"[;；]", "per": 2, "cap": 6,
     "why": "分号是把三个句子硬缝在一起，拆成短句更好读"},
]

REPEAT_SALUTE = r"(老师好|老师您好|您好老师)"
TEACHER = r"([\u4e00-\u9fa5A-Za-z]{1,4})老师"

# 求职模板 / AI 生成式句式：不是单个黑话词，而是「整句的骨架就是模板」
TEMPLATE_PHRASES: list[tuple[str, int, str]] = [
    (r"应届毕业生", 5, "「应届毕业生」在聊天里是废话，HR 知道你在校招池里"),
    (r"应届生", 5, "「应届生」这类身份标签不提供信息，换成你做过的事"),
    (r"(班干部|学生干部|学生会|社团负责人)", 5, "职务头衔不是证据，「办过什么、多少人」才是"),
    (r"我是\s?20\d{2}\s?届", 5, "开头报届别不如直接报做过什么"),
    (r"(愿意)?从基层做起", 8, "「愿意从基层做起」是十年前的模板句子，没有人会因为这句多看你一眼"),
    (r"服从(公司|领导)?安排", 8, "「服从安排」等于告诉对方你没有判断，改成你能独立推进什么"),
    (r"给我一个机会", 7, "「给我一个机会」是求，不是给。换成「我可以先做个小测试」"),
    (r"感谢您的时间", 6, "「感谢您的时间」是邮件结尾，聊天里说「谢谢」就够"),
    (r"希望(能)?有机会", 5, "「希望有机会」换成一句具体的问题"),
    (r"进一步(沟通|了解|交流)", 5, "「进一步沟通」换成你要问的那件事"),
    (r"匹配度(很|较|非常)?高", 8, "匹配度是自己说的，让对方从证据里自己得出"),
    (r"快速上手", 6, "「快速上手」人人都写，写你多快做完过什么"),
    (r"(为|给)(团队|公司)创造价值", 7, "「创造价值」太抽象，换成具体省了多少成本 / 时间"),
    (r"(深受|被.{0,6})?(启发|吸引)", 6, "「被贵司吸引」是客套，删掉不影响任何信息"),
    (r"令我(印象深刻|向往|神往)", 7, "这类句子删掉，把字数留给证据"),
    (r"深入(了解|理解)", 5, "「深入了解」换成你实际观察到的一个细节"),
    (r"我的优势是", 5, "「我的优势是」后面通常接三个形容词，改成一件事实"),
    (r"核心竞争力", 6, "「核心竞争力」是汇报词，聊天里不用"),
    (r"(求职意向|自我评价|个人优势)", 5, "这是简历的章节名，别搬到聊天里"),
    (r"(非常|十分)(感兴趣|期待|向往)", 6, "「非常感兴趣」是套话，换成你注意到 JD 里的哪一句"),
    (r"尊敬的", 6, "「尊敬的」是公函开头，BOSS / 邮件里写「您好」就够"),
    (r"(如有|若有)(机会|幸)", 5, "「如有机会」是模板尾巴，删掉"),
    (r"(必将|定当|定会)", 5, "「必将」这种书面语会立刻暴露你复制了模板"),
    (r"(具备|拥有)(扎实|良好|较强|丰富)的", 6, "「具备良好的 X 能力」是 JD 的语言，换成你做过的那件事"),
    (r"(责任心|责任感)", 5, "「责任心」需要用一件事证明，写词没用"),
    (r"希望(老师|您)?能?看(一下|看)(我的)?简历", 6, "「希望您看一下简历」换成「简历第三段是 XX，您看对不对」"),
    (r"(快速学习|高效执行|持续创造价值|快速成长)", 6, "「快速学习 / 高效执行」是自我评价，换成一次具体表现"),
    (r"我是应聘.{0,10}的(同学|学生)", 5, "「我是应聘 X 岗的同学」重复了岗位信息，换成你的证据"),
]

JD_JARGON = [
    (r"(熟悉|精通|熟练掌握)(并|、)?", 4, "「熟悉/精通」是 JD 的写法，换成「我用它做过什么」"),
    (r"(任职要求|岗位职责|职位描述)", 6, "别复述 JD 的章节名，HR 自己写的"),
    (r"(具备良好的|有较强的|具有较强的)", 5, "「具备良好的 X 能力」换成一次具体表现"),
    (r"(优先考虑|优先录用)", 4, "「优先考虑」不用复述，直接给证据"),
    (r"(能够独立完成|独立负责)", 4, "「独立完成」换成你独立做完的那件事"),
]

SELF_PRAISE = [
    (r"(认真负责|踏实肯干|吃苦耐劳|积极向上|乐观开朗|性格开朗|责任心强)", 5),
    (r"(学习能力强|沟通能力强|抗压能力强|执行力强|适应能力强)", 5),
    (r"(热爱|充满热情|十分向往)", 3),
]

CONCRETE_TOOLS = [
    "Excel", "SQL", "Python", "Figma", "Axure", "飞书", "Notion", "剪映", "PS", "PPT",
    "Tableau", "PowerBI", "Prompt", "大模型", "合同", "报表", "看板", "PRD", "原型",
    "评测", "标注", "爬虫", "埋点", "复盘",
]

# 改写用的「人话替换」：只劫持明显是黑话的词，正常词不动
PLAIN_MAP: dict[str, str] = {
    "赋能": "帮", "闭环": "从头到尾做完", "沉淀": "整理成", "方法论": "做法",
    "抓手": "先动的那件事", "底层逻辑": "原因", "颗粒度": "细到什么程度",
    "组合拳": "两件事一起做", "链路": "流程", "打法": "打算", "势能": "",
    "顶层设计": "", "降本增效": "省了时间和钱", "全链路": "从头到尾",
    "拉通": "叫到一起", "贵司": "你们", "非常荣幸": "", "倍感荣幸": "",
    "万分感谢": "谢谢", "此致敬礼": "", "百忙之中": "", "冒昧打扰": "",
    "请多多指教": "", "期待您的回复": "方便的话回我一句", "恳请": "想请你",
    "首先，": "", "其次，": "", "最后，": "另外",
}

# 整句改写规则：(正则, 替换, 变更说明)。顺序有意义：先删整句，再换词。
# 写成整句而不是单词，是因为「非常荣幸」单独删掉会留下「您好，能与您沟通」这种残句。
REWRITE_RULES: list[tuple[str, str, str]] = [
    (r"感谢您(在)?百忙之中(查看|阅读|浏览)(我的)?(信息|简历|资料|邮件)?[，,]?", "谢谢您看我的消息，", "「感谢您在百忙之中…」"),
    (r"(非常|倍感)荣幸(能)?(与|和)您(沟通|交流|联系)[。！]?", "", "「非常荣幸与您沟通」"),
    (r"(贵司|你们)的?(业务|岗位|方向)与我的?(方法论|做法|理念|经历)高度契合[，,]?", "", "「与我的方法论高度契合」"),
    (r"高度契合", "挺对得上", "「高度契合」"),
    (r"希望(能)?有机会(加入|入职|共事)?(贵司|你们)?[，,]?", "", "「希望有机会加入」"),
    (r"(为|给)(您|你们|贵司)赋能", "帮上忙", "「为您赋能」"),
    (r"(执行力|学习能力|沟通能力|抗压能力|组织协调能力|适应能力)(强|好)", "", "自我评价「X 能力强」"),
    (r"我是应聘.{0,10}的(同学|学生)[，,]?", "", "「我是应聘 X 岗的同学」"),
    (r"我认为自己与?(该|这个)岗位的匹配度(很|较|非常)?高[，,]?", "", "「匹配度很高」"),
    (r"希望(老师|您)?能?看(一下|看)(我的)?简历", "简历发您了", "「希望您看一下简历」"),
    (r"(愿意)?从基层做起[，,]?", "", "「愿意从基层做起」"),
    (r"服从(公司|领导)?安排[，,]?", "", "「服从安排」"),
    (r"(能够)?快速上手", "上手不慢", "「快速上手」"),
    (r"(为|给)(团队|公司)创造价值", "把活干成", "「创造价值」"),
    (r"感谢您的时间", "谢谢", "「感谢您的时间」"),
    (r"(如有|若有)(机会|幸)[，,]?", "", "「如有机会」"),
    (r"我是一名?", "", "「我是一名…」的自我介绍腔"),
    (r"(积极向上|认真负责|踏实肯干|吃苦耐劳|乐观开朗|性格开朗)[、，,]?", "", "自我评价形容词"),
    (r"(在校期间)?(担任过)?(班干部|学生干部|学生会|社团负责人)[，,]?", "", "职务头衔"),
    (r"进一步(沟通|交流|了解)", "聊两句", "「进一步沟通」"),
    (r"尊敬的[^：:，,。]{0,8}[：:，,]?", "您好，", "「尊敬的 …」"),
    (r"首先[，,]?", "", "「首先」"),
    (r"其次[，,]?", "", "「其次」"),
    (r"最后[，,]?", "另外，", "「最后」"),
    (r"应届毕业生|应届生", "", "「应届生」身份标签"),
    (r"我是\s?20\d{2}\s?届", "我是", "开头报届别"),
    (r"(十分|非常)(感兴趣|期待)", "挺想做", "「非常感兴趣」"),
    (r"希望能得到(您的)?认可", "想听听您的判断", "「希望得到认可」"),
    (r"给我一个机会", "可以先给我一个小测试", "「给我一个机会」"),
    (r"我的优势是", "我", "「我的优势是」"),
]

LEVELS = [
    (0, 20, "自然", "读起来就是一个大四学生在说话，保持住。", "#1d7a3f"),
    (21, 45, "略套", "骨架是人的，但有几处词像是从公众号抄来的，替换掉会更舒服。", "#9a6200"),
    (46, 70, "明显", "HR 大概率能看出这是模板或 AI 润色过的，需要重写。", "#c2410c"),
    (71, 100, "重", "整段都是黑话和敬语，几乎没有你的信息。建议按右边思路重写。", "#d70015"),
]

SELFTEST_CORPUS: list[dict[str, str]] = [
    {"id": "A01", "label": "ai", "text": "您好，非常荣幸能与您沟通。贵司的业务闭环与我的方法论高度契合，希望能有机会为您赋能，期待您的回复。"},
    {"id": "A02", "label": "ai", "text": "尊敬的HR老师您好，我是XX大学XX专业的应届生，具备良好的沟通能力和较强的学习能力，熟悉Office办公软件，希望能加入贵司，此致敬礼。"},
    {"id": "A03", "label": "ai", "text": "1. 我具备扎实的数据分析能力；2. 我拥有良好的跨部门协同经验；3. 我对贵司的业务有深入理解。期待与您进一步沟通！"},
    {"id": "A04", "label": "ai", "text": "首先，我被贵司的企业文化深深吸引；其次，我的实习经历与岗位高度匹配；最后，我非常期待能有面试机会。感谢您在百忙之中阅读。"},
    {"id": "A05", "label": "ai", "text": "您好！看到贵司正在招聘AI产品经理，我对此岗位非常感兴趣！我具备较强的产品思维和数据分析能力，希望能为团队赋能！期待您的回复！"},
    {"id": "A06", "label": "ai", "text": "尊敬的招聘负责人：您好。我是一名热爱互联网行业的应届毕业生，具有较强的责任心和执行力，恳请给我一个机会，谢谢！"},
    {"id": "A07", "label": "ai", "text": "老师好，我是应聘运营岗的同学。老师好，我的优势是执行力强、抗压能力强。老师好，希望老师能看一下我的简历。"},
    {"id": "A08", "label": "ai", "text": "岗位要求熟悉SQL、具备良好的沟通能力、有较强的数据分析能力，我完全符合。同时我能独立完成从需求到落地的全链路闭环。"},
    {"id": "A09", "label": "ai", "text": "您好，我关注贵司很久了，贵司在行业内的生态位和增长飞轮令我印象深刻，我的认知与方法论可以快速复用，希望能为您降本增效。"},
    {"id": "A10", "label": "ai", "text": "您好，我是2027届毕业生，性格开朗、积极向上、吃苦耐劳，愿意从基层做起，服从公司安排，期待您的回复。"},
    {"id": "A11", "label": "ai", "text": "尊敬的领导您好！冒昧打扰。第一，我有三段实习；第二，我获得过奖学金；第三，我英语六级。希望能有机会面谈，万分感谢！"},
    {"id": "A12", "label": "ai", "text": "您好，我认为自己与该岗位的匹配度很高，能够快速上手并为团队创造价值，期待能有机会与您进一步沟通，感谢您的时间。"},
    {"id": "A13", "label": "ai", "text": "您好，我对贵司的AI产品岗非常感兴趣，我的专业背景与岗位要求匹配度较高，希望能有机会与您进一步交流，谢谢！"},
    {"id": "A14", "label": "ai", "text": "您好，我是一名积极向上、认真负责的应届生，在校期间担任过班干部，具备较强的组织协调能力，期待您的回复。"},
    {"id": "A15", "label": "ai", "text": "尊敬的HR：您好！首先感谢您百忙之中查看我的信息；其次，我非常认同贵司的企业文化；最后，希望有机会加入，谢谢！"},
    {"id": "A16", "label": "ai", "text": "您好，我想应聘这个岗位。我性格开朗，愿意从基层做起，服从公司安排，希望能得到您的认可，感谢您的时间。"},

    {"id": "H01", "label": "human", "text": "您好，看到岗位要写投放日报。我实习时用Excel做过三个渠道的日报，把出表时间从两小时压到二十分钟。方便的话想问问现在主要看哪几个指标？"},
    {"id": "H02", "label": "human", "text": "老师您好，我投的是法务助理。之前在律所整理过一批合同，主要做条款比对，一天大概八份。想确认下这个岗位审的是哪类合同？"},
    {"id": "H03", "label": "human", "text": "您好，我做过半年的社群运营，一个人管过六个群，日活在四百左右。看到你们在招这个方向，想问下现在社群是归运营还是归市场？"},
    {"id": "H04", "label": "human", "text": "您好，简历发您了。我这边随时可以到岗，实习能保证每周四天。如果简历里有不合适的地方，您说一声我马上改。"},
    {"id": "H05", "label": "human", "text": "您好，我看了 JD 里写要搭评测表。我之前自己做过一个提示词对比表，把二十个提示词按准确率排了序。想请教团队现在评估模型主要看什么？"},
    {"id": "H06", "label": "human", "text": "老师好，我是法学本科，过了法考客观题。看到岗位要处理合规审查，想问问平时主要是审广告文案还是审合同？"},
    {"id": "H07", "label": "human", "text": "您好，我在上一份实习里负责招聘初筛，一天看六十份简历。看到你们招HR实习，想问下现在招聘是走哪个渠道为主？"},
    {"id": "H08", "label": "human", "text": "您好，我做新媒体的时候写过三十多篇笔记，最好的一篇有两万阅读。想问下这个岗位现在是自己写还是和达人合作？"},
    {"id": "H09", "label": "human", "text": "你好，刚看完岗位描述。有个问题想先确认：这个岗位需要出差吗？我下学期还有两门课，想提前把时间排开。"},
    {"id": "H10", "label": "human", "text": "老师好，我看了下要求里写要会SQL。我平时用SQL取数做周报，写过几十条查询。如果方便，我可以先做个小测试题。"},
    {"id": "H11", "label": "human", "text": "您好，我想投产品实习。之前做过一个校园二手交易的小程序原型，在Figma里有二十多个页面。想问问团队现在做的是哪个方向？"},
    {"id": "H12", "label": "human", "text": "您好，我是跨专业投的，本科是中文。做过一年校媒，采访和写稿都是我一个人跑。看到岗位要写内容，想确认下是偏策划还是偏执行？"},
    {"id": "H13", "label": "human", "text": "您好，我投的是数据运营。实习时用SQL取过三个月的订单数据，做过一张复购率的看板。想问问这个岗位更偏取数还是偏分析？"},
    {"id": "H14", "label": "human", "text": "老师好，我是法学本科，在律所实习过四个月，主要做合同归档和条款比对。看到岗位上写要审广告文案，想确认下比例大概多少？"},
    {"id": "H15", "label": "human", "text": "您好，我做过两次校园活动，一次三百人，一次八百人，物料和场地都是我跑的。看到岗位要办线下活动，想问下预算大概什么量级？"},
    {"id": "H16", "label": "human", "text": "您好，简历第二段是我自己写的一个小工具，用Python把周报自动生成，每周省我两个小时。如果你们也在做类似的事，我可以先发个demo给您。"},
]

# 与上面 32 条**不重叠**的 12 条：用来检查词库是不是只认我调过的写法。
# 这组跑出来的成绩照实写进 eval_report，不拿来回改词库。
HOLDOUT_CORPUS: list[dict[str, str]] = [
    {"id": "X01", "label": "ai", "text": "您好！我是XX，想应聘贵司的岗位。我具备较强的学习能力和团队协作精神，希望有机会加入，谢谢！"},
    {"id": "X02", "label": "ai", "text": "尊敬的面试官您好，我是一名对贵司充满向往的应届生，盼复。"},
    {"id": "X03", "label": "ai", "text": "您好，首先感谢您提供的机会，其次我想表达我对该岗位的热情，最后期待您的回复。"},
    {"id": "X04", "label": "ai", "text": "老师好，老师好，请问岗位还在招吗？老师好，我可以发简历。"},
    {"id": "X05", "label": "ai", "text": "您好，我的核心竞争力在于快速学习与高效执行，能够为团队持续创造价值。"},
    {"id": "X06", "label": "ai", "text": "您好，了解到贵司正在招聘，我非常感兴趣。我熟悉SQL与数据分析，具备良好的沟通能力与项目管理经验，期待进一步沟通。"},
    {"id": "X07", "label": "human", "text": "老师好，想问下这个岗还招人吗？我做过半年社群，一个人带六个群。"},
    {"id": "X08", "label": "human", "text": "您好，简历刚发您。我下周三之后随时能到岗，实习可以做六个月。"},
    {"id": "X09", "label": "human", "text": "您好，看到要写投放日报。我用Excel做过两个渠道的日报，出表时间大概半小时。"},
    {"id": "X10", "label": "human", "text": "老师好，我是法学本科，过了法考客观题。想问下岗位主要审哪类合同？"},
    {"id": "X11", "label": "human", "text": "您好，我运营过学校公众号，粉丝一千二，写过二十多篇。想问问你们现在主要发什么内容？"},
    {"id": "X12", "label": "human", "text": "您好，我做招聘实习三个月，一天筛六十份简历。想了解下团队现在的招聘节奏？"},
]


def _find(text: str, pattern: str) -> list[list[int]]:
    out = []
    for m in re.finditer(pattern, text, re.M):
        if m.end() > m.start():
            out.append([m.start(), m.end()])
    return out


def _round_half_up(x: float) -> int:
    """显式四舍五入（非银行家舍入），保证与 JS Math.round 逐位一致。"""
    return int(x + 0.5) if x >= 0 else -int(-x + 0.5)


# 「有数量证据」：阿拉伯数字，或中文数字 + 量词（「六个群」「半年」这类真实写法）
QUANTITY = re.compile(
    r"[0-9]|([一二两三四五六七八九十百千万]+(个|条|次|份|天|周|月|年|篇|人|群|小时|分钟|页|成|倍|场|轮|届))")


def _bigrams(text: str) -> set[str]:
    chars = re.sub(r"[^\u4e00-\u9fa5A-Za-z0-9]", "", text)
    return {chars[i:i + 2] for i in range(len(chars) - 1)}


def echo_ratio(text: str, jd: str) -> float:
    """文本的二字组有多大比例原封不动来自 JD。整句复读会接近 1，正常提到技能约 0.1–0.3。"""
    if not jd:
        return 0.0
    t = _bigrams(text)
    if not t:
        return 0.0
    j = _bigrams(jd)
    return round(len(t & j) / len(t), 4)


def score(text: str, jd: str = "") -> dict[str, Any]:
    """只要一个总分时的轻量入口（jd_xray 给开场建议打分用）。"""
    return diagnose(text, jd)


def diagnose(text: str, jd: str = "") -> dict[str, Any]:
    src = text or ""
    low = src.lower()
    hits: list[dict[str, Any]] = []
    parts = {"buzz": 0, "structure": 0, "echo": 0, "salute": 0, "empty": 0, "length": 0}

    # -- buzz：套话词库 -----------------------------------------------------
    for term, (pen, why) in BUZZWORDS.items():
        spans = _find(src, re.escape(term))
        if not spans:
            continue
        # 「对齐」「协同」这类正常词只计一次，避免一句话里数出现次数被放大
        take = 1 if pen <= 5 else len(spans)
        add = min(pen * take, 24)
        parts["buzz"] += add
        hits.append({"part": "buzz", "term": term, "spans": spans, "penalty": add,
                     "why": why, "suggest": PLAIN_MAP.get(term, "")})

    # -- buzz 第二层：整句模板骨架 ------------------------------------------
    for pat, pen, why in TEMPLATE_PHRASES:
        spans = _find(src, pat)
        if not spans:
            continue
        add = min(pen * len(spans), 16)
        parts["buzz"] += add
        hits.append({"part": "buzz", "term": "模板句：「%s」" % src[spans[0][0]:spans[0][1]],
                     "spans": spans, "penalty": add, "why": why,
                     "suggest": "这句整句拿掉，换成你做过的具体一件事"})

    # -- structure：结构僵硬 ------------------------------------------------
    for sp in STRUCT_PATTERNS:
        spans = _find(src, sp["re"])
        if not spans:
            continue
        add = min(sp["per"] * len(spans), sp["cap"])
        if sp["key"] == "numbered" and len(spans) < 2:
            add = min(add, 5)
        parts["structure"] += add
        hits.append({"part": "structure", "term": sp["label"], "spans": spans,
                     "penalty": add, "why": sp["why"], "suggest": "拆成两三句自然的话，把分点变成一个具体的例子"})
    # 超长不分段：单句 > 60 字
    long_sent = [m for m in re.finditer(r"[^。！？!?\n]{55,}", src)]
    if long_sent:
        add = min(6 * len(long_sent), 10)
        parts["structure"] += add
        hits.append({"part": "structure", "term": "超长句（>55 字不断句）",
                     "spans": [[m.start(), m.end()] for m in long_sent][:3],
                     "penalty": add, "why": "手机上超过三行不换气，读到一半就滑走了",
                     "suggest": "在「但是 / 所以 / 结果」处断开，一句一个信息"})

    # -- echo：复读 JD ------------------------------------------------------
    if jd:
        r = echo_ratio(src, jd)
        add = 0
        if r > 0.30:
            add = min(30, _round_half_up((r - 0.30) / 0.70 * 30))
        if add:
            parts["echo"] += add
            hits.append({"part": "echo", "term": "与 JD 原文重合 %.0f%%" % (r * 100),
                         "spans": [], "penalty": add,
                         "why": "整句复读岗位要求 = 把 HR 自己写的话还给他",
                         "suggest": "改成「我做过 X，结果是 Y」，让重合的只有技能名"})
    else:
        jar = 0
        for pat, pen, why in JD_JARGON:
            spans = _find(src, pat)
            if spans:
                add = pen * min(len(spans), 2)
                jar += add
                hits.append({"part": "echo", "term": "JD 腔：「%s」" % src[spans[0][0]:spans[0][1]],
                             "spans": spans, "penalty": add, "why": why,
                             "suggest": "把要求改成你做过的动作"})
        if jar:
            parts["echo"] += min(jar, 20)

    # -- salute：过度敬称 ---------------------------------------------------
    rep = _find(src, REPEAT_SALUTE)
    if len(rep) >= 2:
        add = min(8 * (len(rep) - 1), 20)
        parts["salute"] += add
        hits.append({"part": "salute", "term": "每轮都喊「老师好」（%d 次）" % len(rep), "spans": rep[:4],
                     "penalty": add, "why": "已经聊上了还每句都喊老师好，等于把对话重置回第一次",
                     "suggest": "第一句问好后就直接说事，后面的回复不用再喊"})
    teachers = _find(src, TEACHER)
    if len(teachers) >= 2:
        add = min(4 * (len(teachers) - 1), 10)
        parts["salute"] += add
        hits.append({"part": "salute", "term": "重复称呼「XX老师」（%d 次）" % len(teachers),
                     "spans": teachers[:4], "penalty": add,
                     "why": "同一个称呼在一段话里出现三次以上，像客服话术",
                     "suggest": "一段话里叫一次就够"})

    # -- empty：空洞 --------------------------------------------------------
    if not QUANTITY.search(src):
        parts["empty"] += 8
        hits.append({"part": "empty", "term": "没有任何数量", "spans": [], "penalty": 8,
                     "why": "没有数量就没有证据，HR 无法判断你说的是真是假",
                     "suggest": "补一个数量：做过多长时间、多少条、提升了多少"})
    has_tool = any(t.lower() in low for t in CONCRETE_TOOLS)
    if not has_tool:
        parts["empty"] += 6
        hits.append({"part": "empty", "term": "没有具体工具 / 作品名", "spans": [], "penalty": 6,
                     "why": "具体名词是可信度的来源，比形容词有用得多",
                     "suggest": "写上你用的工具或做出来的东西（Excel / Figma / 一份 XX 表）"})
    for pat, pen in SELF_PRAISE:
        spans = _find(src, pat)
        if spans:
            parts["empty"] += min(pen * len(spans), 10)
            hits.append({"part": "empty", "term": "自我评价形容词", "spans": spans,
                         "penalty": min(pen * len(spans), 10),
                         "why": "「认真负责」这类词人人都会写，写它等于不写",
                         "suggest": "换成一件能证明它的小事"})

    # -- length：长度异常 ---------------------------------------------------
    n = len(re.sub(r"\s", "", src))
    if n > 400:
        parts["length"] += 8
        hits.append({"part": "length", "term": "打招呼写了 %d 字" % n, "spans": [], "penalty": 8,
                     "why": "BOSS / 邮件里超过 200 字基本没人读完",
                     "suggest": "压到 120 字以内：一句身份 + 一句证据 + 一句提问"})
    elif 0 < n < 12:
        parts["length"] += 6
        hits.append({"part": "length", "term": "只有 %d 字" % n, "spans": [], "penalty": 6,
                     "why": "太短等于没投，HR 无法判断你和别人的区别",
                     "suggest": "至少说清：投什么岗 + 你做过什么 + 想问什么"})

    total = min(100, sum(parts.values()))
    # 密度校准：短消息里出现两个套话就已经很刺眼，长文章里同样两个词会被稀释。
    # 120 字以上不放大，越短放大越多（最多 ×1.5），这样「一句话模板」不会被长度洗白。
    boost = 1.0 + min(0.5, max(0.0, (120 - n) / 240.0))
    final = min(100, _round_half_up(total * boost))
    level = LEVELS[-1]
    for lo, hi, name, advice, color in LEVELS:
        if lo <= final <= hi:
            level = (lo, hi, name, advice, color)
            break

    hits.sort(key=lambda h: -h["penalty"])
    return {
        "text": src,
        "score": final,
        "raw_score": total,
        "boost": _round_half_up(boost * 1000) / 1000.0,
        "level": level[2],
        "level_range": [level[0], level[1]],
        "advice": level[3],
        "color": level[4],
        "parts": parts,
        "hits": hits,
        "chars": n,
        "echo_ratio": echo_ratio(src, jd) if jd else 0.0,
        "rewrite": rewrite(src, hits, jd),
    }


def _clean(src: str, changes: list[dict[str, str]]) -> str:
    """把模板整句、黑话、重复称呼、分点结构清掉，返回「剩下的信息」。"""
    out = src

    for pat, repl, label in REWRITE_RULES:
        if re.search(pat, out):
            out = re.sub(pat, repl, out)
            changes.append({"from": label, "to": repl or "（删除）"})
    for term, plain in PLAIN_MAP.items():
        if term in out:
            before = out
            out = out.replace(term, plain)
            if out != before:
                changes.append({"from": term, "to": plain or "（删除）"})

    # 重复称呼只留第一次（「聊上了还每轮喊老师好」）
    counter = {"n": 0}

    def _one_salute(m: re.Match) -> str:
        counter["n"] += 1
        return m.group(0) if counter["n"] == 1 else ""

    if len(_find(out, REPEAT_SALUTE)) >= 2:
        out = re.sub(REPEAT_SALUTE, _one_salute, out)
        changes.append({"from": "重复「老师好」", "to": "只保留第一次问好"})
    out = re.sub(r"(您好|你好)[，,]?\s*(您好|你好)[，,]?", r"\1，", out)

    # 分点 / 编号 → 连成一句话（换行或分号分隔都要能拆）
    if re.search(r"(^|[；;\n])\s*[1-9][.、)）]\s*\S", out):
        items = re.split(r"(^|[；;\n])\s*[1-9][.、)）]\s*", out)
        items = [x.strip(" \n；;。") for x in items if x and x.strip(" \n；;。")]
        if items:
            out = "，".join(items[:3])
            changes.append({"from": "1.2.3. 分点结构", "to": "连成一句话"})
    if "首先" in out or "其次" in out:
        out = re.sub(r"[，,]?\s*(首先|其次|再次|最后)[，,]?", lambda m: "，" if m.group(1) != "最后" else "，另外，", out)
        changes.append({"from": "首先/其次/最后", "to": "直接说事"})

    out = re.sub(r"[ \t]+", " ", out)
    out = re.sub(r"\n{2,}", "\n", out)
    out = out.replace("。，", "。").replace("，。", "。").replace("，,", "，")
    out = re.sub(r"([，,、；;])\s*([，,、；;。])+", r"\1", out)
    out = re.sub(r"[，,]+\s*([！!？?])", r"\1", out)
    out = re.sub(r"^[，,、；;。！!\s]+", "", out)
    out = re.sub(r"[，,、；;]\s*(。)", r"\1", out)
    out = re.sub(r"(我|本人)\s*[、，]\s*", "", out)
    out = re.sub(r"[（(]\s*[)）]", "", out)
    out = re.sub(r"(^|[。！？])\s*(谢谢|感谢)[。！]?$", "", out)
    return out.strip(" ，,、；;。\n")


def _extract_facts(src: str) -> list[str]:
    """捞出真正有用的信息句：含数量、或含具体工具 / 作品名的分句。"""
    clauses = [c.strip(" ，,、；;。！!\n\t") for c in re.split(r"[。；;！!？?\n]", src)]
    facts = []
    for c in clauses:
        if len(c) < 8:
            continue
        c = re.sub(r"^\s*[0-9]+[.、)）]\s*", "", c)          # 去掉 1. / 2、 这类列表序号
        c = re.sub(r"^(您好|你好|老师好|老师您好|尊敬的[^，,：:]{0,8})[，,：:]?\s*", "", c)
        if not c or len(c) < 8:
            continue
        has_q = bool(QUANTITY.search(c))
        has_tool = any(t.lower() in c.lower() for t in CONCRETE_TOOLS)
        if not (has_q or has_tool):
            continue
        facts.append(c)
    # 有数字的优先、更长的优先；同一句不重复
    facts.sort(key=lambda c: (not QUANTITY.search(c), -len(c)))
    out: list[str] = []
    for f in facts:
        if all(f not in o and o not in f for o in out):
            out.append(f)
    return out[:2]


def rewrite(text: str, hits: list[dict[str, Any]] | None = None, jd: str = "") -> dict[str, Any]:
    """给出「改写骨架」而不是替你写完的一封情书。

    为什么不是直接输出一段成品：工具不知道你真做过什么。它能做的是
    「把套话拿掉 + 把你原本就有的事实句挑出来 + 给你一个三句话的骨架」，
    最后那个数字必须你自己填。PRD 里这条写得很清楚：给的是改写思路。
    """
    src = (text or "").strip()
    changes: list[dict[str, str]] = []
    cleaned = _clean(src, changes)
    facts = _extract_facts(src)

    role = ""
    if jd:
        m = re.search(r"【岗位名称】([^\n]+)", jd)
        if m:
            role = m.group(1).strip()
        else:
            first = [ln.strip() for ln in jd.splitlines() if ln.strip()]
            if first and len(first[0]) <= 24:
                role = re.sub(r"[（(].*?[)）]", "", first[0]).strip()

    line1 = "您好，" + ("看到你们在招%s。" % role if role else "看到这个岗位。")
    line2 = facts[0] + "。" if facts else "（这里换成你做过的一件事 + 一个数字，比如「用 Excel 把日报从两小时压到二十分钟」）。"
    line3 = "想先问一下，这个岗位现在最急的是哪一块？"
    skeleton = line1 + line2 + line3

    if len(re.sub(r"\s", "", cleaned)) < 16:
        changes.append({"from": "套话删完没剩信息", "to": "骨架里留了事实空位，需要你自己填"})

    return {
        "text": cleaned if re.search(r"[。！？!?]$", cleaned) or not cleaned else cleaned + "。",
        "skeleton": skeleton,
        "facts": facts,
        "role": role,
        "changes": changes[:10],
        "note": "骨架只用三句：问好 → 你的一条事实 → 一个具体问题。"
                "中间那条事实必须是你自己填的，工具不替你编经历。",
    }


def evaluate(corpus: list[dict[str, str]] | None = None, threshold: int = 45) -> dict[str, Any]:
    """AI 味区分度评测：判「AI 味 ≥ threshold」为正例，算精确率 / 召回 / 准确率。"""
    rows = corpus if corpus is not None else SELFTEST_CORPUS
    tp = fp = tn = fn = 0
    detail = []
    for r in rows:
        sc = diagnose(r["text"])["score"]
        pred = sc >= threshold
        truth = r["label"] == "ai"
        if pred and truth:
            tp += 1
        elif pred and not truth:
            fp += 1
        elif not pred and truth:
            fn += 1
        else:
            tn += 1
        detail.append({"id": r["id"], "truth": r["label"], "score": sc, "pred": "ai" if pred else "human"})
    n = len(rows)
    acc = round((tp + tn) / n, 4) if n else 0.0
    prec = round(tp / (tp + fp), 4) if (tp + fp) else 0.0
    rec = round(tp / (tp + fn), 4) if (tp + fn) else 0.0
    ai_scores = [d["score"] for d in detail if d["truth"] == "ai"]
    hu_scores = [d["score"] for d in detail if d["truth"] == "human"]
    return {
        "n": n, "threshold": threshold,
        "tp": tp, "fp": fp, "tn": tn, "fn": fn,
        "accuracy": acc, "precision": prec, "recall": rec,
        "mean_ai": round(sum(ai_scores) / len(ai_scores), 2) if ai_scores else 0.0,
        "mean_human": round(sum(hu_scores) / len(hu_scores), 2) if hu_scores else 0.0,
        "min_ai": min(ai_scores) if ai_scores else 0,
        "max_human": max(hu_scores) if hu_scores else 0,
        "separable": bool(ai_scores and hu_scores and min(ai_scores) > max(hu_scores)),
        "detail": detail,
    }
