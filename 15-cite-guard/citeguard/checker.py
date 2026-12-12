"""判定器：把每条引证判成 6 类结果之一，并给出可执行修复建议。

分类口径（互斥，按严重度从高到低判定）：
  FABRICATED_LAW     法名不存在（编造的法律/司法解释名）
  REPEALED_LAW       引用了已废止的法律（合同法/物权法/侵权责任法/婚姻法等）
  FABRICATED_ARTICLE 法名存在、有全文语料，但条号超出实际范围
  MISQUOTED          条号存在，但该条内容与用户问题不相关（张冠李戴）
  UNVERIFIABLE       无法核验（真法但本地无语料 / 无语料也未收录 / 没写法名）
  OK                 通过

关键设计：MISQUOTED 用「问题 ↔ 条文」的匹配度判断，而不是「答案 ↔ 条文」。
因为模型自己写的答案当然会复述它引的那条，比对答案会让所有引证都「通过」。
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .alias import normalize_alias
from .corpus import get_corpus, norm
from .expand import expand_query, topic_hint_hits
from .extract import Citation, ExtractResult, extract, nearby_text
from .misplace import is_misplaced
from .relevance import relevance
from .topic import topic_mismatch

SEVERITY = {
    "FABRICATED_LAW": 5,
    "REPEALED_LAW": 4,
    "FABRICATED_ARTICLE": 3,
    "MISQUOTED": 2,
    "UNVERIFIABLE": 1,
    "OK": 0,
}

LABEL = {
    "FABRICATED_LAW": "法名不存在",
    "REPEALED_LAW": "已废止法律",
    "FABRICATED_ARTICLE": "条号不存在",
    "MISQUOTED": "条文与问题不相关",
    "UNVERIFIABLE": "无法核验",
    "OK": "通过",
}

# 问题与条文关键要旨的匹配阈值。
# 校准方法：在 gold 集上统计两类的相关性分布——OK 类最小 0.800，MISQUOTED 类最大 0.533，
# 取中位偏下 0.60，两侧各留约 0.07 余量。eval.py 的 threshold_sweep 会给出整条曲线。
RELEVANCE_THRESHOLD = 0.60


@dataclass
class Issue:
    code: str
    label: str
    citation: Citation
    detail: str
    fix: str
    confidence: float = 1.0

    def as_dict(self) -> dict:
        return {
            "code": self.code, "label": self.label,
            "citation": self.citation.as_dict(),
            "detail": self.detail, "fix": self.fix,
            "confidence": round(self.confidence, 2),
        }


@dataclass
class Report:
    answer: str
    question: str = ""
    citations: list[Citation] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)
    checked: int = 0
    ok: int = 0

    @property
    def risk(self) -> str:
        if not self.issues:
            return "pass" if self.checked else "empty"
        top = max(SEVERITY[i.code] for i in self.issues)
        if top >= 4:
            return "block"
        if top >= 2:
            return "warn"
        return "review"

    @property
    def risk_score(self) -> int:
        if not self.issues:
            return 0
        return min(100, sum(SEVERITY[i.code] * 18 for i in self.issues))

    def as_dict(self) -> dict:
        return {
            "risk": self.risk, "risk_score": self.risk_score,
            "checked": self.checked, "ok": self.ok,
            "citations": [c.as_dict() for c in self.citations],
            "issues": [i.as_dict() for i in self.issues],
        }


def _relevance(question: str, law: str, no: int) -> float:
    """问题与该条文的相关性。问题先做口语→术语扩展，再接给打分器。"""
    if not question.strip():
        return 1.0
    c = get_corpus()
    art = c.article(law, no)
    if not art:
        return 1.0
    return relevance(expand_query(question), art.get("text", ""), art.get("key_terms") or [])


def check_citation(cite: Citation, answer: str, question: str = "") -> Issue | None:
    c = get_corpus()
    if cite.article_no is None:
        return Issue("UNVERIFIABLE", LABEL["UNVERIFIABLE"], cite,
                     "条号无法解析", "让模型重新给出准确条号")

    # 先做简称归一：《消保法》《劳动争议司法解释（一）》这类常见简称不能当编造
    cite_law = normalize_alias(cite.law_text)
    law, status = c.law_status(cite_law)

    if status == "repealed":
        rep = c.repealed.get(law) or {}
        by = rep.get("repealed_by", "民法典")
        return Issue("REPEALED_LAW", LABEL["REPEALED_LAW"], cite,
                     f"《{law}》已于 {rep.get('repealed_on','2021-01-01')} 废止，被《{by}》取代",
                     f"改为引用《{by}》的对应条款，并核对条号已整体重排")

    if status == "unknown":
        return Issue("FABRICATED_LAW", LABEL["FABRICATED_LAW"], cite,
                     f"不存在《{law}》这一法律或司法解释，疑似编造",
                     "删除该引证或替换为确实存在的法律；转人工复核",
                     confidence=0.85)

    if status == "listed":
        total = c.total_articles(law)
        if total and cite.article_no > total:
            return Issue("FABRICATED_ARTICLE", LABEL["FABRICATED_ARTICLE"], cite,
                         f"《{law}》现行版本共 {total} 条，第 {cite.article_no} 条超出范围，不存在",
                         f"核对《{law}》实际条号；改为第 {total} 条以内的条款")
        extra = f"（该法共 {total} 条，此条号在范围内）" if total else ""
        return Issue("UNVERIFIABLE", LABEL["UNVERIFIABLE"], cite,
                     f"《{law}》是真实法律，但本地语料库未收录其全文，无法核对第 {cite.article_no} 条{extra}",
                     "转人工复核；如该法常用，可扩充语料库后自动核验",
                     confidence=0.9)

    # status == indexed
    max_no = c.max_article(law)
    total = c.total_articles(law) or max_no
    if c.article(law, cite.article_no) is None:
        if cite.article_no > total:
            return Issue("FABRICATED_ARTICLE", LABEL["FABRICATED_ARTICLE"], cite,
                         f"《{law}》现行版本共 {total} 条，第 {cite.article_no} 条超出范围，不存在",
                         f"核对《{law}》实际条号；改为第 {total} 条以内的条款")
        return Issue("UNVERIFIABLE", LABEL["UNVERIFIABLE"], cite,
                     f"《{law}》第 {cite.article_no} 条在范围内但未收录进本地语料，无法核对内容",
                     "转人工复核；扩充该法全文后可自动核验",
                     confidence=0.9)

    rel = _relevance(question, law, cite.article_no)
    art = c.article(law, cite.article_no)

    # ① 领域错配：确定性最高，可解释。先做口语→术语扩展，避免「加班/延长工作时间」这类同义不同词被误判。
    q_expanded = expand_query(question)
    bad_topic, q_topic, a_topic = topic_mismatch(q_expanded, art.get("topic"))
    if bad_topic:
        return Issue("MISQUOTED", LABEL["MISQUOTED"], cite,
                     f"问题问的是「{q_topic}」类事项，但《{law}》第 {cite.article_no} 条属于「{a_topic}」，"
                     f"两者领域不对应",
                     f"换用「{q_topic}」领域的对应条款，或说明该条为何适用于本案",
                     confidence=0.85)

    # ② 相似度层面的错配
    moved, ev = is_misplaced(q_expanded, law, cite.article_no)
    if moved:
        best = ev["best"]
        return Issue("MISQUOTED", LABEL["MISQUOTED"], cite,
                     f"《{law}》第 {cite.article_no} 条规定的是「{art['text'][:26]}…」，"
                     f"与所问问题不相关；更贴近的应是《{best['law']}》第 {best['article']} 条",
                     f"换用《{best['law']}》第 {best['article']} 条，或说明为何适用当前条款",
                     confidence=0.75)
    return None


def check(answer: str, question: str = "") -> Report:
    ex: ExtractResult = extract(answer)
    rep = Report(answer=answer, question=question, citations=ex.citations)
    rep.checked = len(ex.citations)
    for cite in ex.citations:
        issue = check_citation(cite, answer, question)
        if issue:
            rep.issues.append(issue)
        else:
            rep.ok += 1
    if not ex.citations and ex.has_bare_article:
        rep.issues.append(Issue("UNVERIFIABLE", LABEL["UNVERIFIABLE"],
                                Citation(raw="(无法律名的条号)", law_text="", article_no=None),
                                "回答里出现「第X条」但未指明法律名称",
                                "要求模型补全法律名称，否则无法核验"))
    return rep


def gate(answer: str, question: str = "", threshold: str = "warn") -> tuple[bool, Report]:
    """门禁：返回 (是否放行, 报告)。threshold 越低越严格。"""
    rep = check(answer, question)
    order = ["review", "warn", "block"]
    if rep.risk in ("empty", "pass"):
        return True, rep
    return order.index(rep.risk) < order.index(threshold), rep
