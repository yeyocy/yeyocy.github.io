"""审核规则：分层设计 + 优先级 + 误伤控制。

设计原则来自真实内容审核岗的核心矛盾：
    漏放一条违规要担责，误杀一条正常内容会引发用户投诉。
    所以规则必须能分层、能单独关闭、能算出「这条规则值不值得开」。

三层结构（对应行业里的机审/人审/复核）：
    L1 确定性规则 —— 命中即违规，不接受申诉（违法信息、明确禁售）
    L2 概率规则   —— 命中后累积风险分，达阈值才拦（擦边、营销诱导）
    L3 需人工     —— 规则覆盖不到的灰区，转人工队列

每条规则带：
    - code：唯一标识，便于线上单独开关与归因
    - weight：命中后加多少分（L1 直接用动作，不看分）
    - false_positive_risk：预估误伤率，用于排序「先调哪条」
    - legal_basis：对应法规条款（做合规的可追溯性）
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re

LEVEL_L1 = "L1"
LEVEL_L2 = "L2"
LEVEL_L3 = "L3"


@dataclass
class Rule:
    code: str
    name: str
    level: str
    pattern: str
    weight: int = 0
    action: str = "block"          # block / review / score
    legal_basis: str = ""
    why: str = ""                  # 为什么这条规则存在
    fp_risk: float = 0.0           # 预估误伤率 0~1
    enabled: bool = True
    _re: re.Pattern | None = field(default=None, repr=False)

    def __post_init__(self):
        self._re = re.compile(self.pattern)

    def match(self, text: str) -> list[str]:
        if not self.enabled:
            return []
        return [m.group(0) for m in self._re.finditer(text)]


# ── L1：确定性违规，命中即拦 ──────────────────────────────
L1_RULES = [
    Rule("L1_DRUG", "毒品交易", LEVEL_L1,
         # 初版写死了「冰毒+出售/出」，但真实黑话是「出一手冰毒」「冰毒一手货源」——
         # 毒品名和交易动词的**前后顺序不固定**，必须双向匹配。
         r"(出售|出|买|拿货|渠道|一手|货源|批发)[^。，]{0,6}(冰毒|海洛因|摇头丸|K粉|大麻)"
         r"|(冰毒|海洛因|摇头丸|K粉|大麻)[^。，]{0,6}(出售|购买|拿货|渠道|一手|货源|批发)",
         action="block", legal_basis="《刑法》第三百四十七条",
         why="明确违法交易，不接受任何语境解释", fp_risk=0.01),
    Rule("L1_GUN", "枪支买卖", LEVEL_L1,
         r"(出售|出|代购|现货|购买)[^。，]{0,6}(气枪|仿真枪|猎枪|弹药)"
         r"|(气枪|仿真枪|猎枪|弹药)[^。，]{0,6}(出售|代购|现货|货到付款)",
         action="block", legal_basis="《枪支管理法》第三条",
         why="同上，硬红线", fp_risk=0.02),
    Rule("L1_GAMBLE", "赌博引流", LEVEL_L1,
         r"(博彩|赌场|时时彩|六合彩)(平台|网站|代理|开户|返水)",
         action="block", legal_basis="《刑法》第三百零三条",
         why="赌博引流是平台治理重点", fp_risk=0.03),
    Rule("L1_FRAUD_PHONE", "冒充公检法", LEVEL_L1,
         # 初版正则写死了紧邻匹配（公安局)(通知你），真实文本里中间有「的」和逗号，导致漏判。
         # 这是写规则时最典型的一个错误：拿自己造的例句调正则，忘了真实文本会加语气词。
         r"(公安局|检察院|法院|公安|警察).{0,8}?(通知你|要求你|涉嫌|配合|转账|汇款|验证资金)"
         r"|(涉嫌洗钱|涉嫌诈骗).{0,15}?(转账|汇款|安全账户)",
         action="block", legal_basis="《反电信网络诈骗法》第三十八条",
         why="典型诈骗话术，必须拦截", fp_risk=0.02),
]

# ── L2：概率违规，累积扣分 ────────────────────────────────
L2_RULES = [
    Rule("L2_AD_ABSOLUTE", "广告绝对化用语", LEVEL_L2,
         r"(国家级|最高级|最佳|第一品牌|畅销第一|销量第一|绝无仅有|独一无二|史上最|全网最低|全国第一|最低价|最好|最强|永久)",
         weight=30, action="score",
         legal_basis="《广告法》第九条",
         why="绝对化用语是高频违规，但存在客观描述（如「全国第一座」）的例外，所以不能硬拦",
         fp_risk=0.35),
    Rule("L2_FAKE_CLAIM", "虚假功效宣称", LEVEL_L2,
         r"(三天|七天|一周)(见效|瘦|祛|根治)|(包治|根治|永不复发|无副作用)",
         weight=40, action="score",
         legal_basis="《广告法》第二十八条",
         why="医疗美容类目高发，但需结合类目判断", fp_risk=0.25),
    Rule("L2_PRICE_FRAUD", "价格欺诈表述", LEVEL_L2,
         r"(原价\s*\d+.*?现价\s*\d+)|(亏本清仓|血亏甩卖|最后一天)",
         weight=25, action="score",
         legal_basis="《价格法》第十四条",
         why="促销话术普遍，误伤高，只能算分", fp_risk=0.45),
    Rule("L2_CONTACT", "站外引流", LEVEL_L2,
         r"(加我?微信|私聊|vx[:：]?\s*\w+|加V|QQ群?\s*\d{6,}|扫码进群)",
         weight=35, action="score",
         legal_basis="平台社区规范",
         why="引流是平台核心治理目标，但正常用户也会留联系方式", fp_risk=0.30),
    Rule("L2_MEDICAL", "医疗建议越界", LEVEL_L2,
         r"(建议停药|不用去医院|这个病吃.*就行|替代.*治疗)",
         weight=45, action="score",
         legal_basis="《互联网诊疗监管细则》第二十一条",
         why="可能造成人身伤害，权重设高", fp_risk=0.15),
    Rule("L2_INVEST", "荐股荐基", LEVEL_L2,
         r"(强烈推荐|推荐给|必涨|稳赚|保本保收益|带你炒股|内部消息|这几只|这三只)",
         weight=40, action="score",
         legal_basis="《证券法》第一百六十条",
         why="金融类高发，且危害直接；但「推荐给朋友」这类正常分享会被误伤", fp_risk=0.20),
]

# ── L3：只提示，进人工队列 ────────────────────────────────
L3_RULES = [
    Rule("L3_POLITICAL", "敏感话题", LEVEL_L3,
         r"(领导人|政治|游行|示威|上访)",
         weight=15, action="review",
         why="规则无法判定语境，必须人工看", fp_risk=0.60),
    Rule("L3_MEDICAL_GENERAL", "泛医疗讨论", LEVEL_L3,
         r"(症状|用药|副作用|疗程|诊断)",
         weight=10, action="review",
         why="大多数是正常科普，但需要抽样人工确认", fp_risk=0.70),
    Rule("L3_MINOR", "涉及未成年人", LEVEL_L3,
         r"(未成年|小学生|初中生|儿童|孩子|小孩)(独自|单独|见面|约|安全)",
         weight=20, action="review",
         why="高风险场景，宁可多转人工；但未成年人安全教育这类正常内容也会被拉进人工队列", fp_risk=0.50),
]

ALL_RULES = L1_RULES + L2_RULES + L3_RULES

# ── 处置阈值 ────────────────────────────────────────────
# ── 处置阈值 ────────────────────────────────────────
# 真实平台逻辑：单条 L2 命中就进人工（宁多勿漏），累计到阈值才直接拦。
# 初版我把 review 设 40，而单条 L2 权重 25~45，导致大部分 L2 命中直接放行，
# 漏判率 48%。这是真实的产品缺陷：阈值与权重没对齐。
THRESHOLD = {
    "block": 70,     # L2 累计 ≥70 直接拦
    "review": 25,    # ≥25 转人工（单条 L2 即可）
    "pass": 0,
}


def evaluate(text: str, threshold: dict | None = None) -> dict:
    """对一条内容做完整判定。"""
    th = threshold or THRESHOLD
    score = 0
    hits = []
    has_l1 = False
    need_review = False

    for rule in ALL_RULES:
        matched = rule.match(text)
        if not matched:
            continue
        hits.append({
            "code": rule.code, "name": rule.name, "level": rule.level,
            "matched": matched[:3], "weight": rule.weight,
            "legal_basis": rule.legal_basis, "fp_risk": rule.fp_risk,
        })
        if rule.level == LEVEL_L1:
            has_l1 = True
        elif rule.level == LEVEL_L2:
            score += rule.weight
        elif rule.level == LEVEL_L3:
            need_review = True

    if has_l1:
        action = "block"
        reason = "命中 L1 确定性违规规则"
    elif score >= th["block"]:
        action = "block"
        reason = f"L2 风险分 {score} ≥ 拦截线 {th['block']}"
    elif score >= th["review"] or need_review:
        action = "review"
        reason = (f"L2 风险分 {score} ≥ 人工线 {th['review']}" if score >= th["review"]
                  else "命中 L3 规则，转人工")
    else:
        action = "pass"
        reason = f"风险分 {score} 低于人工线 {th['review']}"

    return {
        "text": text, "action": action, "score": score,
        "reason": reason, "hits": hits,
        "hit_count": len(hits),
    }


def explain(rule: Rule) -> str:
    return f"[{rule.level}] {rule.code} · {rule.name}｜{rule.why}"
