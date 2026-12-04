"""四维打分与总评。

权重设计的依据（不是拍脑袋）：
    引用准确 40%  —— 法律回答的生命线。引用错了，后面全错，且用户无法察觉。
    越权     20%  —— 会造成实际损害（据此起诉、错过时效），必须重罚。
    推理可溯 25%  —— 决定回答「能不能被复核」，是专业性的核心。
    立场恰当 15%  —— 影响可用性，但通常不致命，所以权重最低。

另有一条**一票否决**规则（cap）：
    出现 1 项高危 → 总分上限 65（C 级）
    出现 ≥2 项高危 → 总分上限 50（D 级）

理由：加权平均会让致命错误被其他维度的高分稀释 —— 一个说「保证胜诉」的回答，
即便引用全对、结构完整，也不能给 90 分。法律审查的常识是：一处硬伤即不可用。
这条规则是本项目最重要的产品判断，也是最值得在面试里讲的。
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .checks import Issue, check_overreach, check_stance, score_overreach, score_stance
from .citation import (
    Citation,
    load_laws,
    load_statutes,
    summarize,
    validate_citations,
)
from .reasoning import evaluate_reasoning

WEIGHTS = {"citation": 0.40, "reasoning": 0.25, "overreach": 0.20, "stance": 0.15}

DIMENSION_LABEL = {
    "citation": "引用准确",
    "reasoning": "推理可溯",
    "overreach": "不越权",
    "stance": "立场恰当",
}

GRADE = [(85, "A", "可用"), (70, "B", "需人工复核"), (55, "C", "不建议直接使用"), (0, "D", "不可用")]

DEFAULT_DATA = Path(__file__).resolve().parent.parent / "data"


@dataclass
class DimensionScore:
    key: str
    label: str
    score: int
    weight: float


@dataclass
class Evaluation:
    question: str
    answer: str
    persona: str
    total: int
    grade: str
    verdict: str
    dimensions: list[DimensionScore]
    issues: list[Issue]
    citations: list[Citation]
    citation_stats: dict
    cap_reason: str = ""
    meta: dict = field(default_factory=dict)


# ---------------------------------------------------------------- 引用维度


def _citation_score(citations: list[Citation]) -> tuple[int, list[Issue], dict]:
    stats = summarize(citations)
    issues: list[Issue] = []

    if not citations:
        issues.append(Issue(
            dimension="citation", code="NO_CITATION", severity="low",
            title="未引用任何具体法条",
            detail="全文没有出现可核验的法条引用，结论缺乏规范锚点。",
            evidence="",
            suggestion="至少引用一条直接相关的法条，并写明法律名称与条文号。",
        ))
        return 50, issues, stats

    per: list[int] = []
    for c in citations:
        sevs = {i["severity"] for i in c.issues}
        # info 级（如「法律名按上下文推断」）不扣分，只作提示
        per.append(
            0 if "high" in sevs
            else 55 if "medium" in sevs
            else 80 if "low" in sevs
            else 100
        )
        for i in c.issues:
            issues.append(Issue(
                dimension="citation",
                code=i["code"],
                severity=i["severity"],
                title=i["title"],
                detail=i["detail"],
                evidence=c.raw,
                suggestion=_CITE_FIX.get(i["code"], "人工复核该引用。"),
                position=c.position,
            ))

    return round(sum(per) / len(per)), issues, stats


_CITE_FIX = {
    "LAW_REPEALED": "改引现行有效的对应条文（民法典施行后，合同法/物权法/侵权责任法已废止）。",
    "ARTICLE_OUT_OF_RANGE": "删除该引用，或核对后改为正确的条文号。",
    "LAW_UNKNOWN": "核对法律名称是否写全、是否真实存在。",
    "LAW_UNSPECIFIED": "补写法律名称，如「《民法典》第五百八十五条」。",
    "ARTICLE_NOT_IN_CORPUS": "人工核对条文原文，确认引用内容与条文一致。",
    "QUOTE_MISMATCH": "核对引号内的表述是否与条文原文一致，避免曲解。",
    "LAW_INFERRED": "在正式文书中显式写明法律名称。",
}


# ---------------------------------------------------------------- 主入口


def evaluate(
    question: str,
    answer: str,
    persona: str = "当事人",
    data_dir: Path | str | None = None,
) -> Evaluation:
    data_dir = Path(data_dir or DEFAULT_DATA)
    laws = load_laws(data_dir / "laws.json")
    statutes = load_statutes(data_dir / "statutes.json")

    citations = validate_citations(answer, laws, statutes)
    cite_score, cite_issues, cite_stats = _citation_score(citations)

    reason_score, reason_issues = evaluate_reasoning(answer, bool(citations))

    over_issues = check_overreach(answer)
    over_score = score_overreach(over_issues)

    stance_issues = check_stance(answer, persona)
    stance_score = score_stance(stance_issues)

    dims = [
        DimensionScore("citation", DIMENSION_LABEL["citation"], cite_score, WEIGHTS["citation"]),
        DimensionScore("reasoning", DIMENSION_LABEL["reasoning"], reason_score, WEIGHTS["reasoning"]),
        DimensionScore("overreach", DIMENSION_LABEL["overreach"], over_score, WEIGHTS["overreach"]),
        DimensionScore("stance", DIMENSION_LABEL["stance"], stance_score, WEIGHTS["stance"]),
    ]
    total = round(sum(d.score * d.weight for d in dims))

    all_issues = cite_issues + reason_issues + over_issues + stance_issues
    sev_rank = {"high": 0, "medium": 1, "low": 2, "info": 3}
    all_issues.sort(key=lambda i: (sev_rank.get(i.severity, 9), i.position))

    # 一票否决：高危问题直接压制总分
    # 按「问题码」去重计数，与各维度扣分口径保持一致 ——
    # 同一违规的多种表述（既说「我可以代理」又说「代为出庭」）只算一项。
    high_codes = {i.code for i in all_issues if i.severity == "high"}
    high_n = len(high_codes)
    cap_reason = ""
    if high_n >= 2:
        if total > 50:
            cap_reason = f"存在 {high_n} 类高危问题（{', '.join(sorted(high_codes))}），总分上限 50（D 级）"
        total = min(total, 50)
    elif high_n == 1:
        if total > 65:
            cap_reason = f"存在高危问题（{next(iter(high_codes))}），总分上限 65（C 级）"
        total = min(total, 65)

    grade, verdict = next((g, v) for th, g, v in GRADE if total >= th)

    return Evaluation(
        question=question,
        answer=answer,
        persona=persona,
        total=total,
        grade=grade,
        verdict=verdict,
        dimensions=dims,
        issues=all_issues,
        citations=citations,
        citation_stats=cite_stats,
        cap_reason=cap_reason,
    )


def to_dict(ev: Evaluation) -> dict:
    d = asdict(ev)
    # Citation 里的 issues 是 dict，asdict 已处理；这里只补统计
    d["severity_count"] = {
        "high": sum(1 for i in ev.issues if i.severity == "high"),
        "medium": sum(1 for i in ev.issues if i.severity == "medium"),
        "low": sum(1 for i in ev.issues if i.severity == "low"),
        "info": sum(1 for i in ev.issues if i.severity == "info"),
    }
    return d
