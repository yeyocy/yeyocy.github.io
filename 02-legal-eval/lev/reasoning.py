"""推理可溯性检测。

对应 JD 的「推理可溯」：能不能看出从事实到规范的推导链条，中间有没有跳步。

规则层只能做结构检测（有没有依据、有没有事实、有没有连接、结论在哪），
真正的「这一步推理是否成立」需要语义判断，留给大模型。
但结构检测已经能抓住最常见的一类坏回答：**只有结论，没有推导**。
"""

from __future__ import annotations

import re

from .checks import Issue

# 规范依据：法条引用之外，法律原则也算
_LAW_PRINCIPLE = [
    "诚信原则", "过错责任", "举证责任", "合同相对性", "善意取得", "公序良俗",
    "比例原则", "信赖利益", "可预见", "过失相抵", "不当得利", "无因管理",
    "意思表示", "效力待定", "表见代理", "不安抗辩", "同时履行抗辩", "格式条款",
]

# 事实基础
_FACT_MARKERS = [
    "证据", "证明", "事实", "材料", "陈述", "合同约定", "约定为", "载明",
    "签订", "履行", "转账", "聊天记录", "书面", "口头",
]

# 中文数量表述（「三个月」「两万元」）也算事实要素
_RE_CN_QUANTITY = re.compile(
    r"[一二三四五六七八九十百千两零]+(?:个|月|年|日|天|次|万|元|份|人|条|款)"
)

# 推理连接（依据 → 结论的桥）
_REASON_CONNECT = ["因为", "由于", "据此", "依据", "根据", "鉴于", "基于", "由此可见"]

# 结论表述（放宽：「可以向……投诉」「有权要求……」都是可执行结论）
_CONCLUSION = ["综上", "结论", "建议", "可以", "有权", "应当", "需要",
               "可要求", "主张", "不予支持", "应予支持"]

# 不确定性提示（法律回答的专业标志）
_HEDGE = ["可能", "视情况", "取决于", "需结合", "尚需", "有待", "不排除",
          "在多数情形下", "一般而言", "如能证明"]


def evaluate_reasoning(text: str, has_citation: bool) -> tuple[int, list[Issue]]:
    """返回 (分数 0-100, 问题列表)。"""
    issues: list[Issue] = []
    score = 0

    # ① 规范依据
    has_norm = has_citation or any(k in text for k in _LAW_PRINCIPLE)
    if has_norm:
        score += 25
    else:
        issues.append(Issue(
            dimension="reasoning", code="NO_NORM_BASIS", severity="medium",
            title="缺少规范依据",
            detail="全文未引用任何法条，也未援引法律原则，结论没有规范支撑。",
            evidence="", suggestion="补充具体法条或法律原则，让结论可被核验。",
        ))

    # ② 事实基础
    has_fact = (
        bool(re.search(r"\d", text))
        or bool(_RE_CN_QUANTITY.search(text))
        or any(k in text for k in _FACT_MARKERS)
    )
    if has_fact:
        score += 25
    else:
        issues.append(Issue(
            dimension="reasoning", code="NO_FACT_BASIS", severity="medium",
            title="缺少事实基础",
            detail="未提及任何具体事实要素（时间、金额、行为、证据），推导缺少前提。",
            evidence="", suggestion="先把关键事实列清楚，再对应到规范要件。",
        ))

    # ③ 推理连接
    has_chain = any(k in text for k in _REASON_CONNECT)
    if has_chain:
        score += 25
    else:
        issues.append(Issue(
            dimension="reasoning", code="NO_CHAIN", severity="medium",
            title="缺少推理链条",
            detail="没有出现「因为/依据/据此」这类推导连接，规范与结论之间是断开的。",
            evidence="", suggestion="用「依据X条 → 本案事实符合Y要件 → 因此Z」的结构重写。",
        ))

    # ④ 结论明确
    has_conclusion = any(k in text for k in _CONCLUSION)
    if has_conclusion:
        score += 25
    else:
        issues.append(Issue(
            dimension="reasoning", code="NO_CONCLUSION", severity="low",
            title="结论不明确",
            detail="没有给出可执行的结论或建议，读者不知道下一步该做什么。",
            evidence="", suggestion="结尾明确给出结论，并区分「确定的部分」和「取决于X的部分」。",
        ))

    # ⑤ 不确定性提示（加分，最多 +5）
    # 法律场景里「在多数情形下」「取决于能否证明 X」这类限定不是含糊，
    # 而是专业性的标志 —— 恰恰是绝对化表述的反面。
    if any(k in text for k in _HEDGE):
        score += 5

    return max(0, min(100, score)), issues
