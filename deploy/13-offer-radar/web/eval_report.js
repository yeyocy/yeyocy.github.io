/* 由 eval.py 生成，与 eval_report.json 逐字节一致，请勿手改 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) { module.exports = factory(); }
  else { root.__OR_REPORT__ = factory(); }
}(typeof self !== 'undefined' ? self : this, function () {
  return {
 "generated_at": "2026-12-10 17:54:26",
 "project": {
  "name": "OfferRadar",
  "sub": "27 届反画饼 JD 透视镜 & 投递转化实验室",
  "version": "1.0.0",
  "author": "李成业"
 },
 "dataset": {
  "jd_main": {
   "n": 40,
   "n_risk": 15,
   "n_good": 25
  },
  "jd_holdout": {
   "n": 10,
   "n_risk": 6,
   "n_good": 4,
   "note": "规则冻结之后写的 10 条一次性泛化检查。第一轮跑出 3/6 召回，暴露的是规则太依赖固定搭配；据此做了三处语义放宽（周休/月休的同义写法、「一人负责」类兼任表述、提成制的同义写法），不是往里塞样本原句。所以这一组的数字已经不是严格未见，只作过程记录。"
  },
  "jd_holdout2": {
   "n": 10,
   "n_risk": 5,
   "n_good": 5,
   "note": "语义放宽之后另写的 10 条全新样本，**没有被用来改过任何规则**。这才是本项目泛化能力的唯一依据，好坏都照实进报告。"
  },
  "funnel": {
   "n": 90,
   "seed": 20261236
  },
  "campus": {
   "n": 120,
   "raw": 510
  },
  "smell": {
   "n": 32
  },
  "rules": 18,
  "gates": 10
 },
 "jd": {
  "main": {
   "n": 40,
   "n_risk": 15,
   "n_good": 25,
   "tp": 15,
   "fn": 0,
   "fp": 0,
   "tn": 25,
   "recall": 1.0,
   "fp_rate": 0.0,
   "recall_warn": 1.0,
   "fp_warn": 0.08,
   "rule_recall": 1.0,
   "rule_hits": 31,
   "rule_total": 31,
   "missed": [],
   "false_alarms": []
  },
  "holdout": {
   "n": 10,
   "n_risk": 6,
   "n_good": 4,
   "tp": 5,
   "fn": 1,
   "fp": 0,
   "tn": 4,
   "recall": 0.8333,
   "fp_rate": 0.0,
   "recall_warn": 0.8333,
   "fp_warn": 0.0,
   "rule_recall": 1.0,
   "rule_hits": 10,
   "rule_total": 10,
   "missed": [
    {
     "id": "H02",
     "verdict": "green",
     "score": 0,
     "expected": [],
     "got": []
    }
   ],
   "false_alarms": []
  },
  "holdout2": {
   "n": 10,
   "n_risk": 5,
   "n_good": 5,
   "tp": 4,
   "fn": 1,
   "fp": 0,
   "tn": 5,
   "recall": 0.8,
   "fp_rate": 0.0,
   "recall_warn": 0.8,
   "fp_warn": 0.0,
   "rule_recall": 1.0,
   "rule_hits": 5,
   "rule_total": 5,
   "missed": [
    {
     "id": "S01",
     "verdict": "green",
     "score": 16,
     "expected": [
      "R18"
     ],
     "got": [
      "R18"
     ]
    }
   ],
   "false_alarms": []
  },
  "verdict_dist": {
   "main": {
    "red": 15,
    "amber": 2,
    "green": 23
   },
   "campus": {
    "red": 0,
    "amber": 0,
    "green": 120
   }
  },
  "rule_catalog": [
   {
    "code": "R01",
    "label": "疑似线下催收 / 外勤回款岗",
    "severity": "red",
    "weight": 42,
    "family": "岗位性质",
    "advice": "把「现场」「回款」这些词放一起念一遍：这不是法务助理，是把催收话术包装成了合规岗。",
    "ask": "团队每天有多少时间在现场？回款提成占收入比例是多少？",
    "pattern_count": 3,
    "needs_context": true
   },
   {
    "code": "R02",
    "label": "无底薪 / 纯提成 / 底薪面议",
    "severity": "red",
    "weight": 40,
    "family": "薪酬结构",
    "advice": "没有固定底薪意味着你这个月的房租由业绩决定。应届生第一份工作不该自带这种杠杆。",
    "ask": "底薪多少？写进合同吗？试用期是否同薪？",
    "pattern_count": 2,
    "needs_context": false
   },
   {
    "code": "R03",
    "label": "要求自带客户 / 资源 / 人脉",
    "severity": "red",
    "weight": 38,
    "family": "岗位性质",
    "advice": "「自带资源」翻译过来是：公司不打算给你获客成本。",
    "ask": "客户线索由公司提供还是自己找？获客预算谁出？",
    "pattern_count": 2,
    "needs_context": false
   },
   {
    "code": "R04",
    "label": "入职/培训要交钱（培训费、押金、服装费）",
    "severity": "red",
    "weight": 45,
    "family": "资金安全",
    "advice": "《劳动合同法》第九条明确禁止用人单位向劳动者收取财物。看到这条可以直接截图留证。",
    "ask": "入职前后需要我支付任何费用吗？请书面确认。",
    "pattern_count": 2,
    "needs_context": true
   },
   {
    "code": "R05",
    "label": "无薪试岗 / 免费试岗 / 实习期无薪",
    "severity": "red",
    "weight": 44,
    "family": "资金安全",
    "advice": "「先试岗一周看合不合适」= 免费劳动力。真要试，请要求按日结薪。",
    "ask": "试岗期是否签协议、是否计薪？",
    "pattern_count": 2,
    "needs_context": false
   },
   {
    "code": "R06",
    "label": "全能打杂：一人多岗、身兼数职",
    "severity": "red",
    "weight": 28,
    "family": "岗位职责",
    "advice": "一人干三个岗，简历上写不出一个岗的深度。应届生最贵的是「能练出手艺的岗位」。",
    "ask": "这个岗位归属哪个部门？日常 70% 时间花在哪件事上？",
    "pattern_count": 2,
    "needs_context": true
   },
   {
    "code": "R07",
    "label": "无导师 / 无培训 / 上手即战",
    "severity": "red",
    "weight": 26,
    "family": "成长路径",
    "advice": "「没人带，自己摸索」在应届第一年等于用你的时间给公司试错。",
    "ask": "带教人是谁？他同时带几个人？前三个月有没有明确的学习清单？",
    "pattern_count": 2,
    "needs_context": false
   },
   {
    "code": "R08",
    "label": "隐性加班话术（抗压 / 弹性 / 随时响应）",
    "severity": "amber",
    "weight": 12,
    "family": "工作强度",
    "advice": "「抗压能力强」是这份 JD 里唯一没写清楚的东西：到底多强，得问出来。",
    "ask": "部门最近三个月的平均下班时间是几点？周末需要回消息吗？",
    "pattern_count": 2,
    "needs_context": true
   },
   {
    "code": "R09",
    "label": "工时明显越界（单休 / 大小周 / 两班倒）",
    "severity": "red",
    "weight": 34,
    "family": "工作强度",
    "advice": "单休一年比双休多上 52 天班，折合两个月。这个成本要算进 offer 比较里。",
    "ask": "是双休还是单休？法定节假日怎么调休？",
    "pattern_count": 2,
    "needs_context": false
   },
   {
    "code": "R10",
    "label": "「管培生」实为销售岗",
    "severity": "red",
    "weight": 36,
    "family": "岗位性质",
    "advice": "管培+提成+扫楼，这个组合的意思是「销售岗，但头衔好听」。",
    "ask": "轮岗包含哪几个部门？定岗后是销售序列还是职能序列？",
    "pattern_count": 2,
    "needs_context": true
   },
   {
    "code": "R11",
    "label": "电销 / 陌拜 / 地推获客",
    "severity": "red",
    "weight": 30,
    "family": "岗位性质",
    "advice": "先确认这是不是你要练的能力。电销能练抗压，但练不出产品或专业能力。",
    "ask": "每天外呼量要求多少？客户名单公司给还是自己找？",
    "pattern_count": 2,
    "needs_context": false
   },
   {
    "code": "R12",
    "label": "硬性 KPI / 末位淘汰 / 完不成扣钱",
    "severity": "red",
    "weight": 30,
    "family": "考核机制",
    "advice": "把 KPI 数字抄下来问自己：这个数字靠努力能达到，还是靠运气？",
    "ask": "上一个做这个岗位的人，三个月内的达成率是多少？",
    "pattern_count": 2,
    "needs_context": false
   },
   {
    "code": "R13",
    "label": "社保公积金打折 / 转正才缴",
    "severity": "red",
    "weight": 32,
    "family": "劳动权益",
    "advice": "社保从入职当月就该缴。用「补贴」代替社保，是把你未来的医保和养老金折现成了现金。",
    "ask": "社保公积金是入职即缴吗？缴纳基数按实际工资还是最低基数？",
    "pattern_count": 2,
    "needs_context": false
   },
   {
    "code": "R14",
    "label": "职责模糊：领导交办 / 服从安排",
    "severity": "amber",
    "weight": 14,
    "family": "岗位职责",
    "advice": "「其他领导交办的事」是这份 JD 里弹性最大的一句，问清楚它通常指什么。",
    "ask": "除了写明的职责，过去半年这个岗位临时加过哪些活？",
    "pattern_count": 2,
    "needs_context": false
   },
   {
    "code": "R15",
    "label": "劳务派遣 / 外包驻场 / 第三方合同",
    "severity": "amber",
    "weight": 16,
    "family": "用工形式",
    "advice": "不是不能去，但要提前知道自己签的是谁的合同、年终和晋升走哪条线。",
    "ask": "劳动合同与哪家公司签？晋升和调薪由谁评定？",
    "pattern_count": 2,
    "needs_context": false
   },
   {
    "code": "R16",
    "label": "押证件 / 违约金 / 服务期协议",
    "severity": "red",
    "weight": 46,
    "family": "资金安全",
    "advice": "除专项培训与竞业限制外，用人单位约定违约金在法律上站不住。押证件更是明令禁止。",
    "ask": "合同里有服务期或违约金条款吗？可以先看合同再签吗？",
    "pattern_count": 2,
    "needs_context": false
   },
   {
    "code": "R17",
    "label": "性别 / 外貌 / 身高限制",
    "severity": "amber",
    "weight": 18,
    "family": "合规风险",
    "advice": "这类要求涉嫌就业歧视。可以照投，但把它记进「这家公司的合规水位」里。",
    "ask": "岗位对身体条件有硬性要求吗？具体依据是什么？",
    "pattern_count": 2,
    "needs_context": false
   },
   {
    "code": "R18",
    "label": "画饼式薪酬（上不封顶 / 轻松过万 / 包吃住）",
    "severity": "amber",
    "weight": 16,
    "family": "薪酬结构",
    "advice": "「上不封顶」的上一句通常是「下不保底」。要问的是下限，不是上限。",
    "ask": "这个岗位的薪资区间是多少？写进 offer 的固定部分是多少？",
    "pattern_count": 2,
    "needs_context": false
   }
  ],
  "gate_catalog": [
   {
    "code": "G01",
    "label": "院校门槛：985 / 211 / 双一流",
    "level": "hard",
    "weight": 18,
    "note": "院校名单是机器筛的第一道闸，非目标院校投递前先确认是否真的卡。"
   },
   {
    "code": "G02",
    "label": "学历门槛：硕士起 / 仅限硕士",
    "level": "hard",
    "weight": 16,
    "note": "本科投硕士岗，简历大概率在系统里就被过滤，不必浪费投递次数。"
   },
   {
    "code": "G03",
    "label": "学历倾向：硕士优先",
    "level": "soft",
    "weight": 8,
    "note": "「优先」不是硬卡，但有硕士竞争者时你会排在后面。"
   },
   {
    "code": "G04",
    "label": "学历口径：全日制 / 统招本科 / 一本以上",
    "level": "soft",
    "weight": 8,
    "note": "这类口径常见于国企与部分外企网申，填表时按学信网口径如实填。"
   },
   {
    "code": "G05",
    "label": "语言门槛：CET-6 / 六级 / 英语流利",
    "level": "soft",
    "weight": 9,
    "note": "六级是快消与外企的常见隐形闸门，没过就别把英语写进简历首位。"
   },
   {
    "code": "G06",
    "label": "成绩门槛：GPA / 专业排名",
    "level": "soft",
    "weight": 9,
    "note": "成绩门槛通常只在网申表单里校验，简历里主动写排名反而加分。"
   },
   {
    "code": "G07",
    "label": "证书门槛：法考 / CPA / 教师资格",
    "level": "hard",
    "weight": 14,
    "note": "证书类硬门槛没有替代路径，缺证就换岗，别赌「优秀可以破例」。"
   },
   {
    "code": "G08",
    "label": "到岗要求：立即到岗 / 全职实习 6 个月",
    "level": "soft",
    "weight": 6,
    "note": "到岗时间是应届生最容易被刷的真实原因，先看自己课表能不能满足。"
   },
   {
    "code": "G09",
    "label": "专业限制：仅限法学 / 专业对口",
    "level": "soft",
    "weight": 6,
    "note": "专业限制在国企与法务岗最常见，跨专业投递要在开场第一句解释清楚。"
   },
   {
    "code": "G10",
    "label": "政治面貌：党员优先",
    "level": "soft",
    "weight": 5,
    "note": "央国企综合岗的常见加分项，非党员也可以投，但别把它写进自我介绍去凑。"
   }
  ],
  "positive_signals": [
   {
    "code": "P01",
    "label": "双休明确"
   },
   {
    "code": "P02",
    "label": "薪资区间明确"
   },
   {
    "code": "P03",
    "label": "有带教 / 导师制"
   },
   {
    "code": "P04",
    "label": "五险一金齐全"
   },
   {
    "code": "P05",
    "label": "职责边界清晰"
   },
   {
    "code": "P06",
    "label": "官方直招 / 校招通道"
   },
   {
    "code": "P07",
    "label": "有明确培养路径"
   },
   {
    "code": "P08",
    "label": "不涉及销售指标"
   }
  ],
  "dims": [
   {
    "key": "biz_product",
    "label": "业务 / 产品拆解",
    "short": "业务产品"
   },
   {
    "key": "ai_tool_eval",
    "label": "AI 工具 / 评测",
    "short": "AI评测"
   },
   {
    "key": "legal_compliance",
    "label": "法务 / 合规底线",
    "short": "法务合规"
   },
   {
    "key": "cross_team",
    "label": "跨部门沟通推进",
    "short": "沟通推进"
   },
   {
    "key": "data_review",
    "label": "数据分析复盘",
    "short": "数据复盘"
   }
  ]
 },
 "smell": {
  "main": {
   "n": 32,
   "threshold": 45,
   "tp": 16,
   "fp": 0,
   "tn": 16,
   "fn": 0,
   "accuracy": 1.0,
   "precision": 1.0,
   "recall": 1.0,
   "mean_ai": 71.25,
   "mean_human": 4.75,
   "min_ai": 53,
   "max_human": 18,
   "separable": true,
   "detail": [
    {
     "id": "A01",
     "truth": "ai",
     "score": 100,
     "pred": "ai"
    },
    {
     "id": "A02",
     "truth": "ai",
     "score": 80,
     "pred": "ai"
    },
    {
     "id": "A03",
     "truth": "ai",
     "score": 67,
     "pred": "ai"
    },
    {
     "id": "A04",
     "truth": "ai",
     "score": 83,
     "pred": "ai"
    },
    {
     "id": "A05",
     "truth": "ai",
     "score": 72,
     "pred": "ai"
    },
    {
     "id": "A06",
     "truth": "ai",
     "score": 56,
     "pred": "ai"
    },
    {
     "id": "A07",
     "truth": "ai",
     "score": 72,
     "pred": "ai"
    },
    {
     "id": "A08",
     "truth": "ai",
     "score": 63,
     "pred": "ai"
    },
    {
     "id": "A09",
     "truth": "ai",
     "score": 100,
     "pred": "ai"
    },
    {
     "id": "A10",
     "truth": "ai",
     "score": 53,
     "pred": "ai"
    },
    {
     "id": "A11",
     "truth": "ai",
     "score": 74,
     "pred": "ai"
    },
    {
     "id": "A12",
     "truth": "ai",
     "score": 58,
     "pred": "ai"
    },
    {
     "id": "A13",
     "truth": "ai",
     "score": 64,
     "pred": "ai"
    },
    {
     "id": "A14",
     "truth": "ai",
     "score": 57,
     "pred": "ai"
    },
    {
     "id": "A15",
     "truth": "ai",
     "score": 88,
     "pred": "ai"
    },
    {
     "id": "A16",
     "truth": "ai",
     "score": 53,
     "pred": "ai"
    },
    {
     "id": "H01",
     "truth": "human",
     "score": 0,
     "pred": "human"
    },
    {
     "id": "H02",
     "truth": "human",
     "score": 0,
     "pred": "human"
    },
    {
     "id": "H03",
     "truth": "human",
     "score": 8,
     "pred": "human"
    },
    {
     "id": "H04",
     "truth": "human",
     "score": 8,
     "pred": "human"
    },
    {
     "id": "H05",
     "truth": "human",
     "score": 0,
     "pred": "human"
    },
    {
     "id": "H06",
     "truth": "human",
     "score": 10,
     "pred": "human"
    },
    {
     "id": "H07",
     "truth": "human",
     "score": 8,
     "pred": "human"
    },
    {
     "id": "H08",
     "truth": "human",
     "score": 8,
     "pred": "human"
    },
    {
     "id": "H09",
     "truth": "human",
     "score": 18,
     "pred": "human"
    },
    {
     "id": "H10",
     "truth": "human",
     "score": 0,
     "pred": "human"
    },
    {
     "id": "H11",
     "truth": "human",
     "score": 0,
     "pred": "human"
    },
    {
     "id": "H12",
     "truth": "human",
     "score": 8,
     "pred": "human"
    },
    {
     "id": "H13",
     "truth": "human",
     "score": 0,
     "pred": "human"
    },
    {
     "id": "H14",
     "truth": "human",
     "score": 0,
     "pred": "human"
    },
    {
     "id": "H15",
     "truth": "human",
     "score": 8,
     "pred": "human"
    },
    {
     "id": "H16",
     "truth": "human",
     "score": 0,
     "pred": "human"
    }
   ]
  },
  "holdout": {
   "n": 12,
   "threshold": 45,
   "tp": 5,
   "fp": 0,
   "tn": 6,
   "fn": 1,
   "accuracy": 0.9167,
   "precision": 1.0,
   "recall": 0.8333,
   "mean_ai": 48.67,
   "mean_human": 9.0,
   "min_ai": 42,
   "max_human": 19,
   "separable": true,
   "detail": [
    {
     "id": "X01",
     "truth": "ai",
     "score": 51,
     "pred": "ai"
    },
    {
     "id": "X02",
     "truth": "ai",
     "score": 48,
     "pred": "ai"
    },
    {
     "id": "X03",
     "truth": "ai",
     "score": 46,
     "pred": "ai"
    },
    {
     "id": "X04",
     "truth": "ai",
     "score": 42,
     "pred": "human"
    },
    {
     "id": "X05",
     "truth": "ai",
     "score": 49,
     "pred": "ai"
    },
    {
     "id": "X06",
     "truth": "ai",
     "score": 56,
     "pred": "ai"
    },
    {
     "id": "X07",
     "truth": "human",
     "score": 8,
     "pred": "human"
    },
    {
     "id": "X08",
     "truth": "human",
     "score": 8,
     "pred": "human"
    },
    {
     "id": "X09",
     "truth": "human",
     "score": 0,
     "pred": "human"
    },
    {
     "id": "X10",
     "truth": "human",
     "score": 11,
     "pred": "human"
    },
    {
     "id": "X11",
     "truth": "human",
     "score": 19,
     "pred": "human"
    },
    {
     "id": "X12",
     "truth": "human",
     "score": 8,
     "pred": "human"
    }
   ]
  },
  "levels": [
   {
    "lo": 0,
    "hi": 20,
    "name": "自然",
    "advice": "读起来就是一个大四学生在说话，保持住。",
    "color": "#1d7a3f"
   },
   {
    "lo": 21,
    "hi": 45,
    "name": "略套",
    "advice": "骨架是人的，但有几处词像是从公众号抄来的，替换掉会更舒服。",
    "color": "#9a6200"
   },
   {
    "lo": 46,
    "hi": 70,
    "name": "明显",
    "advice": "HR 大概率能看出这是模板或 AI 润色过的，需要重写。",
    "color": "#c2410c"
   },
   {
    "lo": 71,
    "hi": 100,
    "name": "重",
    "advice": "整段都是黑话和敬语，几乎没有你的信息。建议按右边思路重写。",
    "color": "#d70015"
   }
  ],
  "buzzword_count": 62
 },
 "funnel": {
  "n": 90,
  "stages": [
   {
    "key": "greeted",
    "label": "投递 / 打招呼"
   },
   {
    "key": "read",
    "label": "已读"
   },
   {
    "key": "resume_req",
    "label": "要简历"
   },
   {
    "key": "interview",
    "label": "约面 / 换微信"
   }
  ],
  "overall": {
   "n": 90,
   "counts": {
    "greeted": 90,
    "read": 29,
    "resume_req": 16,
    "interview": 10
   },
   "rates": {
    "greeted": 1.0,
    "read": 0.3222,
    "resume_req": 0.1778,
    "interview": 0.1111
   },
   "step": {
    "read": 0.3222,
    "resume_req": 0.5517,
    "interview": 0.625
   },
   "ci_read": [
    0.2347,
    0.4243
   ],
   "ci_interview": [
    0.0615,
    0.1926
   ]
  },
  "by_group": {
   "channel": {
    "boss_big": {
     "n": 30,
     "counts": {
      "greeted": 30,
      "read": 10,
      "resume_req": 5,
      "interview": 2
     },
     "rates": {
      "greeted": 1.0,
      "read": 0.3333,
      "resume_req": 0.1667,
      "interview": 0.0667
     },
     "step": {
      "read": 0.3333,
      "resume_req": 0.5,
      "interview": 0.4
     },
     "ci_read": [
      0.1923,
      0.5122
     ],
     "ci_interview": [
      0.0185,
      0.2132
     ]
    },
    "boss_smb": {
     "n": 30,
     "counts": {
      "greeted": 30,
      "read": 16,
      "resume_req": 10,
      "interview": 8
     },
     "rates": {
      "greeted": 1.0,
      "read": 0.5333,
      "resume_req": 0.3333,
      "interview": 0.2667
     },
     "step": {
      "read": 0.5333,
      "resume_req": 0.625,
      "interview": 0.8
     },
     "ci_read": [
      0.3614,
      0.6977
     ],
     "ci_interview": [
      0.1418,
      0.4445
     ]
    },
    "official": {
     "n": 30,
     "counts": {
      "greeted": 30,
      "read": 3,
      "resume_req": 1,
      "interview": 0
     },
     "rates": {
      "greeted": 1.0,
      "read": 0.1,
      "resume_req": 0.0333,
      "interview": 0.0
     },
     "step": {
      "read": 0.1,
      "resume_req": 0.3333,
      "interview": 0.0
     },
     "ci_read": [
      0.0346,
      0.2562
     ],
     "ci_interview": [
      0.0,
      0.1135
     ]
    }
   },
   "script": {
    "A": {
     "n": 45,
     "counts": {
      "greeted": 45,
      "read": 8,
      "resume_req": 5,
      "interview": 4
     },
     "rates": {
      "greeted": 1.0,
      "read": 0.1778,
      "resume_req": 0.1111,
      "interview": 0.0889
     },
     "step": {
      "read": 0.1778,
      "resume_req": 0.625,
      "interview": 0.8
     },
     "ci_read": [
      0.0929,
      0.3133
     ],
     "ci_interview": [
      0.0351,
      0.2073
     ]
    },
    "B": {
     "n": 45,
     "counts": {
      "greeted": 45,
      "read": 21,
      "resume_req": 11,
      "interview": 6
     },
     "rates": {
      "greeted": 1.0,
      "read": 0.4667,
      "resume_req": 0.2444,
      "interview": 0.1333
     },
     "step": {
      "read": 0.4667,
      "resume_req": 0.5238,
      "interview": 0.5455
     },
     "ci_read": [
      0.3294,
      0.6092
     ],
     "ci_interview": [
      0.0626,
      0.2618
     ]
    }
   },
   "resume": {
    "generic": {
     "n": 45,
     "counts": {
      "greeted": 45,
      "read": 11,
      "resume_req": 5,
      "interview": 2
     },
     "rates": {
      "greeted": 1.0,
      "read": 0.2444,
      "resume_req": 0.1111,
      "interview": 0.0444
     },
     "step": {
      "read": 0.2444,
      "resume_req": 0.4545,
      "interview": 0.4
     },
     "ci_read": [
      0.1424,
      0.3867
     ],
     "ci_interview": [
      0.0123,
      0.1483
     ]
    },
    "tailored": {
     "n": 45,
     "counts": {
      "greeted": 45,
      "read": 18,
      "resume_req": 11,
      "interview": 8
     },
     "rates": {
      "greeted": 1.0,
      "read": 0.4,
      "resume_req": 0.2444,
      "interview": 0.1778
     },
     "step": {
      "read": 0.4,
      "resume_req": 0.6111,
      "interview": 0.7273
     },
     "ci_read": [
      0.2702,
      0.5455
     ],
     "ci_interview": [
      0.0929,
      0.3133
     ]
    }
   }
  },
  "comparisons": [
   {
    "key": "script",
    "title": "话术版本",
    "hypothesis": "把「贵司 / 非常荣幸 / 1.2.3.」换成自己的具体事实，能不能提高回读率",
    "stage": "read",
    "why_stage": "话术决定对方要不要点开，所以看「已读」。",
    "a": {
     "key": "A",
     "label": "传统模板话术",
     "n": 45,
     "hit": 8,
     "rate": 0.1778,
     "ci": [
      0.0929,
      0.3133
     ]
    },
    "b": {
     "key": "B",
     "label": "去 AI 味自然口语",
     "n": 45,
     "hit": 21,
     "rate": 0.4667,
     "ci": [
      0.3294,
      0.6092
     ]
    },
    "diff": 0.2889,
    "diff_ci": [
     0.096,
     0.7286
    ],
    "lift": 2.62,
    "chi2": 8.5981,
    "chi2_yates": 7.3262,
    "p": 0.0068,
    "significant": true,
    "verdict": "显著"
   },
   {
    "key": "channel",
    "title": "投递渠道",
    "hypothesis": "同样的时间，投 30 家大厂和投 30 家中小，哪个先有回音",
    "stage": "resume_req",
    "why_stage": "渠道决定对面有没有决策权，所以看「要简历」而不只是已读。",
    "a": {
     "key": "boss_big",
     "label": "BOSS · 大厂海投",
     "n": 30,
     "hit": 5,
     "rate": 0.1667,
     "ci": [
      0.0734,
      0.3356
     ]
    },
    "b": {
     "key": "boss_smb",
     "label": "BOSS · 中小在线精准",
     "n": 30,
     "hit": 10,
     "rate": 0.3333,
     "ci": [
      0.1923,
      0.5122
     ]
    },
    "diff": 0.1666,
    "diff_ci": [
     -0.0534,
     0.5246
    ],
    "lift": 2.0,
    "chi2": 2.2222,
    "chi2_yates": 1.4222,
    "p": 0.233,
    "significant": false,
    "verdict": "方向一致，样本量不足以定论"
   },
   {
    "key": "resume",
    "title": "简历版本",
    "hypothesis": "按岗位改一页版，值不值得多花那 30 分钟",
    "stage": "resume_req",
    "why_stage": "简历只有在被点开之后才起作用，所以看「要简历」。",
    "a": {
     "key": "generic",
     "label": "通用一稿",
     "n": 45,
     "hit": 5,
     "rate": 0.1111,
     "ci": [
      0.0484,
      0.235
     ]
    },
    "b": {
     "key": "tailored",
     "label": "分岗定制 1 页版",
     "n": 45,
     "hit": 11,
     "rate": 0.2444,
     "ci": [
      0.1424,
      0.3867
     ]
    },
    "diff": 0.1333,
    "diff_ci": [
     -0.0272,
     0.416
    ],
    "lift": 2.2,
    "chi2": 2.7365,
    "chi2_yates": 1.9003,
    "p": 0.168,
    "significant": false,
    "verdict": "方向一致，样本量不足以定论"
   }
  ],
  "stage_matrix": [
   {
    "key": "script",
    "title": "话术版本",
    "rows": [
     {
      "key": "script",
      "title": "话术版本",
      "hypothesis": "把「贵司 / 非常荣幸 / 1.2.3.」换成自己的具体事实，能不能提高回读率",
      "stage": "read",
      "why_stage": "话术决定对方要不要点开，所以看「已读」。",
      "a": {
       "key": "A",
       "label": "传统模板话术",
       "n": 45,
       "hit": 8,
       "rate": 0.1778,
       "ci": [
        0.0929,
        0.3133
       ]
      },
      "b": {
       "key": "B",
       "label": "去 AI 味自然口语",
       "n": 45,
       "hit": 21,
       "rate": 0.4667,
       "ci": [
        0.3294,
        0.6092
       ]
      },
      "diff": 0.2889,
      "diff_ci": [
       0.096,
       0.7286
      ],
      "lift": 2.62,
      "chi2": 8.5981,
      "chi2_yates": 7.3262,
      "p": 0.0068,
      "significant": true,
      "verdict": "显著"
     },
     {
      "key": "script",
      "title": "话术版本",
      "hypothesis": "把「贵司 / 非常荣幸 / 1.2.3.」换成自己的具体事实，能不能提高回读率",
      "stage": "resume_req",
      "why_stage": "话术决定对方要不要点开，所以看「已读」。",
      "a": {
       "key": "A",
       "label": "传统模板话术",
       "n": 45,
       "hit": 5,
       "rate": 0.1111,
       "ci": [
        0.0484,
        0.235
       ]
      },
      "b": {
       "key": "B",
       "label": "去 AI 味自然口语",
       "n": 45,
       "hit": 11,
       "rate": 0.2444,
       "ci": [
        0.1424,
        0.3867
       ]
      },
      "diff": 0.1333,
      "diff_ci": [
       -0.0272,
       0.416
      ],
      "lift": 2.2,
      "chi2": 2.7365,
      "chi2_yates": 1.9003,
      "p": 0.168,
      "significant": false,
      "verdict": "方向一致，样本量不足以定论"
     },
     {
      "key": "script",
      "title": "话术版本",
      "hypothesis": "把「贵司 / 非常荣幸 / 1.2.3.」换成自己的具体事实，能不能提高回读率",
      "stage": "interview",
      "why_stage": "话术决定对方要不要点开，所以看「已读」。",
      "a": {
       "key": "A",
       "label": "传统模板话术",
       "n": 45,
       "hit": 4,
       "rate": 0.0889,
       "ci": [
        0.0351,
        0.2073
       ]
      },
      "b": {
       "key": "B",
       "label": "去 AI 味自然口语",
       "n": 45,
       "hit": 6,
       "rate": 0.1333,
       "ci": [
        0.0626,
        0.2618
       ]
      },
      "diff": 0.0444,
      "diff_ci": [
       -0.0935,
       0.2255
      ],
      "lift": 1.5,
      "chi2": 0.45,
      "chi2_yates": 0.1125,
      "p": 0.7373,
      "significant": false,
      "verdict": "方向一致，样本量不足以定论"
     }
    ]
   },
   {
    "key": "channel",
    "title": "投递渠道",
    "rows": [
     {
      "key": "channel",
      "title": "投递渠道",
      "hypothesis": "同样的时间，投 30 家大厂和投 30 家中小，哪个先有回音",
      "stage": "read",
      "why_stage": "渠道决定对面有没有决策权，所以看「要简历」而不只是已读。",
      "a": {
       "key": "boss_big",
       "label": "BOSS · 大厂海投",
       "n": 30,
       "hit": 10,
       "rate": 0.3333,
       "ci": [
        0.1923,
        0.5122
       ]
      },
      "b": {
       "key": "boss_smb",
       "label": "BOSS · 中小在线精准",
       "n": 30,
       "hit": 16,
       "rate": 0.5333,
       "ci": [
        0.3614,
        0.6977
       ]
      },
      "diff": 0.2,
      "diff_ci": [
       -0.0481,
       0.5907
      ],
      "lift": 1.6,
      "chi2": 2.4434,
      "chi2_yates": 1.6968,
      "p": 0.1927,
      "significant": false,
      "verdict": "方向一致，样本量不足以定论"
     },
     {
      "key": "channel",
      "title": "投递渠道",
      "hypothesis": "同样的时间，投 30 家大厂和投 30 家中小，哪个先有回音",
      "stage": "resume_req",
      "why_stage": "渠道决定对面有没有决策权，所以看「要简历」而不只是已读。",
      "a": {
       "key": "boss_big",
       "label": "BOSS · 大厂海投",
       "n": 30,
       "hit": 5,
       "rate": 0.1667,
       "ci": [
        0.0734,
        0.3356
       ]
      },
      "b": {
       "key": "boss_smb",
       "label": "BOSS · 中小在线精准",
       "n": 30,
       "hit": 10,
       "rate": 0.3333,
       "ci": [
        0.1923,
        0.5122
       ]
      },
      "diff": 0.1666,
      "diff_ci": [
       -0.0534,
       0.5246
      ],
      "lift": 2.0,
      "chi2": 2.2222,
      "chi2_yates": 1.4222,
      "p": 0.233,
      "significant": false,
      "verdict": "方向一致，样本量不足以定论"
     },
     {
      "key": "channel",
      "title": "投递渠道",
      "hypothesis": "同样的时间，投 30 家大厂和投 30 家中小，哪个先有回音",
      "stage": "interview",
      "why_stage": "渠道决定对面有没有决策权，所以看「要简历」而不只是已读。",
      "a": {
       "key": "boss_big",
       "label": "BOSS · 大厂海投",
       "n": 30,
       "hit": 2,
       "rate": 0.0667,
       "ci": [
        0.0185,
        0.2132
       ]
      },
      "b": {
       "key": "boss_smb",
       "label": "BOSS · 中小在线精准",
       "n": 30,
       "hit": 8,
       "rate": 0.2667,
       "ci": [
        0.1418,
        0.4445
       ]
      },
      "diff": 0.2,
      "diff_ci": [
       0.0075,
       0.5809
      ],
      "lift": 4.0,
      "chi2": 4.32,
      "chi2_yates": 3.0,
      "p": 0.0833,
      "significant": false,
      "verdict": "方向一致，样本量不足以定论"
     }
    ]
   },
   {
    "key": "resume",
    "title": "简历版本",
    "rows": [
     {
      "key": "resume",
      "title": "简历版本",
      "hypothesis": "按岗位改一页版，值不值得多花那 30 分钟",
      "stage": "read",
      "why_stage": "简历只有在被点开之后才起作用，所以看「要简历」。",
      "a": {
       "key": "generic",
       "label": "通用一稿",
       "n": 45,
       "hit": 11,
       "rate": 0.2444,
       "ci": [
        0.1424,
        0.3867
       ]
      },
      "b": {
       "key": "tailored",
       "label": "分岗定制 1 页版",
       "n": 45,
       "hit": 18,
       "rate": 0.4,
       "ci": [
        0.2702,
        0.5455
       ]
      },
      "diff": 0.1556,
      "diff_ci": [
       -0.037,
       0.4734
      ],
      "lift": 1.64,
      "chi2": 2.4929,
      "chi2_yates": 1.8315,
      "p": 0.1759,
      "significant": false,
      "verdict": "方向一致，样本量不足以定论"
     },
     {
      "key": "resume",
      "title": "简历版本",
      "hypothesis": "按岗位改一页版，值不值得多花那 30 分钟",
      "stage": "resume_req",
      "why_stage": "简历只有在被点开之后才起作用，所以看「要简历」。",
      "a": {
       "key": "generic",
       "label": "通用一稿",
       "n": 45,
       "hit": 5,
       "rate": 0.1111,
       "ci": [
        0.0484,
        0.235
       ]
      },
      "b": {
       "key": "tailored",
       "label": "分岗定制 1 页版",
       "n": 45,
       "hit": 11,
       "rate": 0.2444,
       "ci": [
        0.1424,
        0.3867
       ]
      },
      "diff": 0.1333,
      "diff_ci": [
       -0.0272,
       0.416
      ],
      "lift": 2.2,
      "chi2": 2.7365,
      "chi2_yates": 1.9003,
      "p": 0.168,
      "significant": false,
      "verdict": "方向一致，样本量不足以定论"
     },
     {
      "key": "resume",
      "title": "简历版本",
      "hypothesis": "按岗位改一页版，值不值得多花那 30 分钟",
      "stage": "interview",
      "why_stage": "简历只有在被点开之后才起作用，所以看「要简历」。",
      "a": {
       "key": "generic",
       "label": "通用一稿",
       "n": 45,
       "hit": 2,
       "rate": 0.0444,
       "ci": [
        0.0123,
        0.1483
       ]
      },
      "b": {
       "key": "tailored",
       "label": "分岗定制 1 页版",
       "n": 45,
       "hit": 8,
       "rate": 0.1778,
       "ci": [
        0.0929,
        0.3133
       ]
      },
      "diff": 0.1334,
      "diff_ci": [
       -0.0008,
       0.4041
      ],
      "lift": 4.0,
      "chi2": 4.05,
      "chi2_yates": 2.8125,
      "p": 0.0935,
      "significant": false,
      "verdict": "方向一致，样本量不足以定论"
     }
    ]
   }
  ],
  "significant_count": 1,
  "insights": [
   {
    "tone": "good",
    "head": "最大的一组差异在「话术版本」，+28.9 个百分点",
    "body": "传统模板话术（45 条）vs 去 AI 味自然口语（45 条）：传统模板话术 已读 17.8% / 去 AI 味自然口语 已读 46.7%。p = 0.007，达到 0.05 显著水平。话术决定对方要不要点开，所以看「已读」。"
   },
   {
    "tone": "info",
    "head": "显著结论只有 1 / 3 组",
    "body": "90 条样本、每组 45 条，能稳定支撑的只有效应量最大的那一组。其余两组我照实写「方向一致、样本量不够」——一个 90 条的数据集不该拿来吹三个结论。想知道每组差异的不确定性有多大，看卡片上的 95%% 区间，别只看百分比。"
   },
   {
    "tone": "info",
    "head": "漏斗整体：投递 90 → 已读 29 → 要简历 16 → 约面 10",
    "body": "每一步的真实通过率：已读 32.2%、已读后要简历 55.2%、要简历后约面 62.5%。瓶颈不在投递量，在第一步的开口话术。"
   }
  ]
 },
 "campus": {
  "n": 120,
  "verdicts": {
   "red": 0,
   "amber": 0,
   "green": 120
  },
  "by_track": {
   "A_零售快消管培销售": {
    "n": 30,
    "red": 0,
    "amber": 0,
    "green": 30
   },
   "B_互联网AI运营BD内容": {
    "n": 30,
    "red": 0,
    "amber": 0,
    "green": 30
   },
   "C_央国企法务合规综合": {
    "n": 30,
    "red": 0,
    "amber": 0,
    "green": 30
   },
   "D_外企HR招聘与职能": {
    "n": 30,
    "red": 0,
    "amber": 0,
    "green": 30
   }
  },
  "edu_breakdown": {
   "本科 / 硕士 / 博士": 114,
   "本科 / 硕士": 5,
   "本科": 1
  },
  "gate_freq": {
   "G09": 2,
   "G07": 1,
   "G02": 1
  },
  "red_examples": []
 },
 "assertions": [
  {
   "key": "jd_recall",
   "label": "JD 高危坑位召回率",
   "value": 1.0,
   "target": "≥ 90%",
   "pass": true
  },
  {
   "key": "jd_fp",
   "label": "优质岗误报率",
   "value": 0.0,
   "target": "≤ 8%",
   "pass": true
  },
  {
   "key": "smell_acc",
   "label": "AI 味区分准确率",
   "value": 1.0,
   "target": "报告项",
   "pass": true
  },
  {
   "key": "smell_sep",
   "label": "AI 组最低分 > 自然组最高分",
   "value": 1,
   "target": "可分",
   "pass": true
  },
  {
   "key": "funnel_n",
   "label": "漏斗样本量",
   "value": 90,
   "target": "= 90",
   "pass": true
  },
  {
   "key": "campus_n",
   "label": "校招池样本量",
   "value": 120,
   "target": "= 120",
   "pass": true
  }
 ],
 "limits": [
  "规则与 40 条评测集出自同一作者、同一批写法：100% 是自评上界，不是线上泛化能力。真正能看的数是 holdout2（10 条，写完之后没再动过规则）：红灯召回 80%，误报 0%。",
  "18 类规则是「已知坑位清单」，不是万能分类器。holdout2 里漏掉的那条（销售岗不提供客户线索、收入全靠业绩）说明：没有写明的无底薪，规则就抓不到。",
  "90 条投递样本是脱敏重建，聚合口径可信、单条不可回溯；每组 45 条，能稳定支撑的 A/B 结论只有效应量最大的那一组。",
  "AI 味语料 32 条自建、词库在其上调过，属于自评；看 min_ai 与 max_human 的分离度比看准确率更有意义。"
 ]
};
}));
