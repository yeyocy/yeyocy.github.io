"""领域错配检测：最稳的一层判断。

为什么需要：相似度打分的物理极限是「措辞不同就低分」。
「租房合同到期房东不退押金」引了离婚条款，靠打分可能刚好都低分而漏检；
但「租赁/合同」与「婚姻家庭」是两个领域，这个错配是确定的、可解释的。

规则：
- 给每条语料条文打上领域（合同/劳动/侵权/婚姻家庭/消费/广告/个人信息/竞争/刑事/诉讼/总则）
- 从用户问题里识别领域（关键词命中）
- 两侧都识别出来且不同，且都不是「总则」这种跨领域兜底 → 判 MISQUOTED
"""
from __future__ import annotations

NEUTRAL = "总则"

# 问题 → 领域。顺序有意义：先匹配更专的领域，避免「合同」把劳动问题抢走。
QUESTION_TOPICS: list[tuple[str, list[str]]] = [
    ("劳动", ["加班", "加班费", "工资", "试用期", "劳动合同", "员工", "开除", "解雇",
              "离职", "竞业", "工伤", "社保", "五险一金", "考勤", "调岗", "裁员",
              "年假", "病假", "劳动仲裁", "用人单位", "劳动者"]),
    ("婚姻家庭", ["离婚", "抚养", "孩子归", "夫妻", "结婚", "彩礼", "婚前", "婚后",
                  "子女", "探望权", "继承", "遗产", "遗嘱"]),
    ("个人信息", ["个人信息", "人脸", "隐私", "收集信息", "告知同意", "敏感信息",
                  "数据出境", "用户数据", "个人信息保护", "同意书"]),
    ("广告", ["广告", "宣传语", "文案", "绝对化", "极限词", "推广", "最高级",
              "最佳", "虚假宣传", "代言"]),
    ("消费", ["退货", "消费者", "买到", "商家", "退款", "七天无理由", "三倍赔偿",
              "假货", "预售", "售后", "差评", "会员卡"]),
    ("竞争", ["商业秘密", "不正当竞争", "竞品", "商业诋毁", "刷单", "混淆"]),
    ("刑事", ["诈骗", "犯罪", "判刑", "刑事", "拘留", "盗窃", "职务侵占", "帮信",
              "取保", "量刑"]),
    ("侵权", ["侵权", "肖像", "名誉", "盗用", "泄露客户", "人身损害", "医疗费",
              "赔偿损失", "过错", "撞伤", "交通事故", "产品缺陷"]),
    ("诉讼", ["起诉", "上诉", "仲裁", "诉讼时效", "管辖", "开庭", "判决", "举证",
              "申请执行", "立案"]),
    ("合同", ["合同", "违约金", "履行", "迟延", "格式条款", "定金", "解约", "续签",
              "标的", "要约", "承诺", "租赁", "房东", "押金", "租期", "退租"]),
]


def detect_question_topic(question: str) -> str | None:
    """识别问题所属领域。命中多个时按 QUESTION_TOPICS 顺序取第一个。"""
    if not question.strip():
        return None
    hits = []
    for topic, kws in QUESTION_TOPICS:
        n = sum(1 for k in kws if k in question)
        if n:
            hits.append((n, topic))
    if not hits:
        return None
    # 命中数最多者优先；同分按列表顺序（越靠前越专）
    hits.sort(key=lambda x: -x[0])
    return hits[0][1]


def topic_mismatch(question: str, article_topic: str | None) -> tuple[bool, str | None, str | None]:
    """返回 (是否错配, 问题领域, 条文领域)。

    容忍：民法典合同编/总则普遍适用于消费、劳动等场景。
    把「消费问题引合同条款」判成错配属于误伤——预付卡跑路、网购纠纷确实靠合同解除与违约责任解决。
    真正该判错配的是「劳动问题引婚姻条款」这种确定不搭的。
    """
    q_topic = detect_question_topic(question)
    if not q_topic or not article_topic:
        return False, q_topic, article_topic
    if article_topic == NEUTRAL or q_topic == article_topic:
        return False, q_topic, article_topic

    # 跨领域但法律上确实相通的组合，不算错配
    COMPATIBLE = {
        ("消费", "合同"), ("消费", "侵权"), ("消费", "广告"),
        ("合同", "消费"),
        ("劳动", "侵权"),          # 工伤、工伤赔偿
        ("侵权", "劳动"),
        ("个人信息", "侵权"), ("侵权", "个人信息"),
        ("广告", "消费"), ("消费", "广告"),
        ("广告", "竞争"),
    }
    if (q_topic, article_topic) in COMPATIBLE:
        return False, q_topic, article_topic

    # 诉讼/总则类条文常可跨领域适用，不算错配
    if article_topic in ("诉讼", "总则"):
        return False, q_topic, article_topic
    return True, q_topic, article_topic
