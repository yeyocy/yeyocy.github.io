"""相对检索式错配检测。

绝对分数阈值不成立：真实口语提问（「网上有人盗用我的图做商用了」）
字面上不含条文的规范用语（「过错」「侵权责任」），绝对分可以低到 0，
但引证完全正确。任何绝对阈值都会把这些判错。

换相对判断：
  1) 用问题在全文语料里检索，算出每个条文的相关度排名
  2) 如果被引条文就在前列 → 通过（不管绝对分多低）
  3) 如果被引条文排名很靠后，且与最佳候选差距悬殊 → 判 MISQUOTED，
     并把「更像的那条」作为证据给出

这样对「干净但口语化」的引证不误伤，对「张冠李戴」能给出可核对的理由。
"""
from __future__ import annotations

from .corpus import get_corpus
from .relevance import relevance

# 被引条文与最佳候选的相对差距超过该倍数，才判错配
GAP_RATIO = 2.5
# 被引条文绝对分至少达到最佳候选的这个比例，也算「在同一量级」
SOFT_RATIO = 0.45
# 语料只有几十条，若用 top-K 放行，同主题邻条会全被放过（实测错引第 28 条因排第 3 而被放行）。
# 所以不用 top-K，只用相对差距。
MIN_BEST_SCORE = 0.35     # 最佳候选本身分太低时不足以为据，不做判断


def rank_articles(question: str) -> list[dict]:
    """按与问题的相关度排列全语料条文。"""
    c = get_corpus()
    out = []
    for law, arts in c.articles.items():
        for no, art in arts.items():
            s = relevance(question, art.get("text", ""), art.get("key_terms") or [])
            out.append({"law": law, "article": no, "score": round(s, 4),
                        "text": art.get("text", "")})
    out.sort(key=lambda x: -x["score"])
    return out


def is_misplaced(question: str, law: str, no: int) -> tuple[bool, dict]:
    """判断引证是否明显引错了条。返回 (是否错配, 证据)。"""
    if not question.strip():
        return False, {}

    ranking = rank_articles(question)
    cited = next((r for r in ranking if r["law"] == law and r["article"] == no), None)
    if cited is None:
        return False, {}

    best = ranking[0]
    cite_score = cited["score"]
    best_score = best["score"]

    if best_score < MIN_BEST_SCORE:
        return False, {}          # 没有足够贴切的候选，不做判断

    if cite_score >= best_score * SOFT_RATIO:
        return False, {}          # 与最佳候选同一量级，允许

    gap = best_score / cite_score if cite_score > 0 else float("inf")
    if gap < GAP_RATIO:
        return False, {}

    return True, {"best": best, "cited_score": cite_score,
                  "gap": round(gap, 2) if gap != float("inf") else "inf",
                  "cited_rank": ranking.index(cited) + 1}
