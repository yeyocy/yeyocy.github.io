"""中文分词：单字 + 相邻二字。

为什么不用 jieba：
    jieba 要装依赖。而「单字 + 二字」在中小规模法律语料上效果接近，
    零依赖，且**行为完全可解释**——你能说清为什么命中。

为什么单字也要：
    纯二字会漏掉单字查询（如「租」），召回不足。单字保召回，二字保精度。
"""

from __future__ import annotations

import re

_CJK = re.compile(r"[\u4e00-\u9fff]+|[a-z0-9]+")


def tokenize(text: str) -> list[str]:
    out: list[str] = []
    for seg in _CJK.findall((text or "").lower()):
        if "\u4e00" <= seg[0] <= "\u9fff":
            out.extend(seg)                                    # 单字
            out.extend(seg[i:i + 2] for i in range(len(seg) - 1))  # 相邻二字
        else:
            out.append(seg)
    return out
