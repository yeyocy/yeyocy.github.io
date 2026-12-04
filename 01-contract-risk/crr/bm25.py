"""轻量 BM25 检索（零第三方依赖）。

中文没有空格，这里用「单字 + 相邻二字」混合切词：
    - 单字保证召回（「租」「金」都能命中）
    - 二字保证精度（「租金」比「租」+「金」更有区分度）
    这个做法在中小规模中文语料上效果接近 jieba + BM25，且不需要装任何东西。

后面接向量检索时，这个实现会保留作为 baseline —— 评测时要做 BM25 vs 向量 vs 混合的对比，
"我做过检索方案对比" 是面试里比 "我用了 RAG" 值钱得多的表述。
"""

from __future__ import annotations

import math
import re
from collections import Counter

_CJK_SEG = re.compile(r"[\u4e00-\u9fff]+|[a-z0-9]+")


def tokenize(text: str) -> list[str]:
    """中文：单字 + 相邻二字；英文/数字：整词小写。"""
    text = (text or "").lower()
    tokens: list[str] = []
    for seg in _CJK_SEG.findall(text):
        if "\u4e00" <= seg[0] <= "\u9fff":
            tokens.extend(seg)
            tokens.extend(seg[i : i + 2] for i in range(len(seg) - 1))
        else:
            tokens.append(seg)
    return tokens


class BM25:
    """标准 Okapi BM25。"""

    def __init__(self, docs: list[str], k1: float = 1.5, b: float = 0.75):
        self.docs = docs
        self.k1 = k1
        self.b = b
        self.tfs = [Counter(tokenize(d)) for d in docs]
        self.lens = [sum(tf.values()) for tf in self.tfs]
        self.avgdl = (sum(self.lens) / len(self.lens)) if self.lens else 0.0

        df: Counter = Counter()
        for tf in self.tfs:
            df.update(tf.keys())

        n = len(docs)
        self.idf = {
            term: math.log(1 + (n - freq + 0.5) / (freq + 0.5))
            for term, freq in df.items()
        }

    def scores(self, query: str) -> list[float]:
        q_tokens = tokenize(query)
        out: list[float] = []
        for i, tf in enumerate(self.tfs):
            dl = self.lens[i]
            s = 0.0
            for term in q_tokens:
                f = tf.get(term)
                if not f:
                    continue
                idf = self.idf.get(term, 0.0)
                denom = f + self.k1 * (1 - self.b + self.b * dl / (self.avgdl or 1.0))
                s += idf * f * (self.k1 + 1) / denom
            out.append(s)
        return out

    def search(self, query: str, top_k: int = 5) -> list[tuple[int, float]]:
        """返回 [(doc_index, score)]，按分数降序，过滤 0 分。"""
        scored = list(enumerate(self.scores(query)))
        scored.sort(key=lambda x: -x[1])
        return [(i, s) for i, s in scored[:top_k] if s > 0]
