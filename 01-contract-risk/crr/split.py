"""条款切分：把整份合同切成「第X条」粒度的条款。

为什么不用定长切分（比如每 500 字一段）：
    法律文本的最小语义单元是「条」。一条之内通常是一个完整的权利义务安排，
    跨条切开会把「条件」和「后果」拆散，后面的规则匹配和法条检索都会失准。
    这是这个项目里最能体现 domain understanding 的一个设计决策。
"""

from __future__ import annotations

import re

# 第X条，X 支持中文数字和阿拉伯数字
_CLAUSE_HEAD = re.compile(r"(第[一二三四五六七八九十百零〇\d]{1,6}条)")

# 没有「第X条」结构时，退化为按空行切段
_BLANK_LINE = re.compile(r"\n\s*\n")


def split_clauses(text: str) -> list[dict]:
    """把合同文本切成条款列表。

    返回 [{"index": int, "head": str, "title": str, "text": str}, ...]
    index=0 表示首部（当事人信息等），正数对应第X条。
    """
    text = (text or "").strip()
    if not text:
        return []

    heads = list(_CLAUSE_HEAD.finditer(text))

    # 兜底：没有条款结构就按空行切
    if not heads:
        blocks = [b.strip() for b in _BLANK_LINE.split(text) if b.strip()]
        return [
            {"index": i + 1, "head": f"段{i + 1}", "title": "", "text": b}
            for i, b in enumerate(blocks)
        ]

    clauses: list[dict] = []

    preamble = text[: heads[0].start()].strip()
    if preamble:
        clauses.append(
            {"index": 0, "head": "首部", "title": "当事人与合同名称", "text": preamble}
        )

    for i, m in enumerate(heads):
        start = m.start()
        end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
        body = text[start:end].strip()

        after_head = text[m.end() : end]
        title = after_head.split("\n", 1)[0].strip()
        # 条款标题过长通常说明它其实是正文，不做标题
        if len(title) > 20:
            title = title[:20] + "…"

        clauses.append(
            {"index": i + 1, "head": m.group(1), "title": title, "text": body}
        )

    return clauses


def clause_locator(clause: dict) -> str:
    """给报告用的位置描述，如「第二条 租赁期限」。"""
    head = clause.get("head") or ""
    title = clause.get("title") or ""
    return f"{head} {title}".strip()
