"""把检索结果渲染成报告的一节。

刻意不放在 lc/report.py 里 —— 交接要求「不改动原有 lc/ 目录」。
检索是外挂能力，不应该侵入要件引擎的报告逻辑。
"""

from __future__ import annotations

from .retriever import Article, Retriever

W = 74


def build_query(claims, facts: dict) -> str:
    """从请求权结果和事实里拼检索词。

    为什么不直接拿用户原话检索：
        04 的入口是结构化 facts，用户原话可能在更早的抽取阶段就丢了。
        用「请求权名称 + 解除方式 + 解除理由」拼，语义更集中，也更稳定。
    """
    parts: list[str] = []
    for c in claims:
        if c.status in ("成立", "待补证"):
            parts.append(c.name)
    for k in ("解除方式", "解除理由"):
        v = facts.get(k)
        if v:
            parts.append(str(v))
    return " ".join(parts)


def render(query: str, hits: list[tuple[Article, float]]) -> str:
    out: list[str] = ["", "═" * W, " 检索到的依据（BM25）", "═" * W]
    out.append(f" 检索式　{query}")
    if not hits:
        out.append("")
        out.append(" 未检索到相关条文。")
        out.append(" 这说明检索层覆盖不到这个表述 —— 规则命中的条文仍以上文为准。")
        out.append("═" * W)
        return "\n".join(out)

    out.append("")
    for i, (a, s) in enumerate(hits, 1):
        out.append(f" {i}. {a.cite()}　（相关度 {s:.1f}）")
        out.append(f"    {a.brief(64)}")
    out.append("")
    out.append(" 说明：检索结果是「可能相关的条文」，供人工复核用；")
    out.append("       上文的风险判断仍以规则命中的条文为准，二者互补而非替代。")
    out.append("═" * W)
    return "\n".join(out)


def retrieve_and_render(claims, facts: dict, top_k: int = 5) -> str:
    q = build_query(claims, facts)
    if not q.strip():
        return ""
    r = Retriever()
    return render(q, r.search(q, top_k=top_k))
