"""相关性打分：把「用户问题」和「条文特征」做轻量中文匹配。

关键教训（来自 holdout 误报）：
  拿问题去比「整条法条全文」会失效——法条全文充满「当事人」「应当」「可以」
  「下列」「规定」这类跨条通用词，导致任意相邻条文都能拿到高分
  （实测「加班费」问题能匹配到《民法典》格式条款第 496 条）。
所以只用「有区分度的东西」参与比较：key_terms + 去通用词后的条文核心词。
"""
from __future__ import annotations

import re

from .corpus import norm

# 通用法律用语：几乎每条都有，不能作为区分依据
_BOILERPLATE = set("""
当事人 应当 可以 不得 下列 情形 规定 依照 按照 根据 依据 本法 本条 其他 或者 以及
行为 权利 义务 法律 行政 依法 约定 视为 之一 以下 以上 以内 超过 不满 有权 请求
民法 法典 合同 单位 个人 信息 处理 国家 有关 部门 机构 人员 造成 损害 承担 赔偿
责任 支付 期间 期限 有效 无效 成立 履行 变更 解除 终止 确认 证明 提供 要求 相关
""".split())

_STOP = set("的了吗呢吧啊是在有和或与及其他这个那个什么怎么能不能可以应该是否"
            "对于关于如果因为所以但是而且一个一些我们你们他们多少几")

_CJK = re.compile(r"[\u4e00-\u9fa5]")


def _cjk(s: str) -> str:
    return "".join(_CJK.findall(norm(s)))


def _segments(text: str) -> list[str]:
    """把条文切成有区分度的词块（按标点切，剔掉通用词）。"""
    parts = re.split(r"[，。；：、（）()「」“”\s]+", text)
    out = []
    for p in parts:
        p = _cjk(p)
        if len(p) < 2 or p in _BOILERPLATE:
            continue
        out.append(p)
    return out


def _bigrams(s: str) -> set[str]:
    s = _cjk(s)
    return {s[i:i + 2] for i in range(len(s) - 1) if s[i:i + 2] not in _BOILERPLATE}


def _coverage(term: str, question: str) -> float:
    """该术语的 2-gram 有多大比例出现在问题里。

    不能用单字：实测「合规」里的「合」会跟 key_term「解除合同」中的「合」撞上，
    把无关条文抬到误报阈值以上。2-gram 要求连续两个字都匹配。
    """
    tg = _bigrams(term)
    if not tg:
        return 0.0
    qg = _bigrams(question)
    return len(tg & qg) / len(tg)


def relevance(question: str, article_text: str, key_terms: list[str]) -> float:
    """0~1。只用有区分度的片段参与比较。"""
    if not question.strip():
        return 1.0

    # ① key_terms 整体命中（最强信号）
    if key_terms:
        q = norm(question)
        whole = sum(1 for t in key_terms if norm(t) in q) / len(key_terms)
    else:
        whole = 0.0

    # ② key_terms 与问题的字覆盖（处理被插入虚词的情况）
    partial = max((_coverage(t, question) for t in key_terms), default=0.0)

    # ③ 条文核心片段与问题的 2-gram 重叠
    segs = _segments(article_text) + [_cjk(t) for t in key_terms]
    article_grams: set[str] = set()
    for s in segs:
        article_grams |= _bigrams(s)
    qg = _bigrams(question)
    gram = len(qg & article_grams) / len(qg) if qg else 0.0

    return max(whole, partial * 0.7, gram * 0.85)
