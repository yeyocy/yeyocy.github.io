"""比对：模型说的 vs 确定性引擎算的。

判断原则（这是整个工具的核心立场）：
    金额上有分歧 → 以确定性引擎为准，因为公式是法条写死的
    定性上有分歧 → 不判谁对，标为「需人工判断」并说明两种口径
    模型漏了某项   → 标出来，这是模型最容易犯的错
    模型多算了某项 → 也标出来，可能是它没做时效/要件审查
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT / "04-labor-calc", ROOT / "02-legal-eval"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from lc.engine import analyze                       # noqa: E402
from lev.citation import (                          # noqa: E402
    load_laws, load_statutes, validate_citations,
)

from .extract import CLAIM_CN, AuditExtract         # noqa: E402

D02 = ROOT / "02-legal-eval" / "data"
_LAWS = load_laws(D02 / "laws.json")
_STATUTES = load_statutes(D02 / "statutes.json")

TOL = 1.0          # 金额容差（元）


@dataclass
class ItemDiff:
    claim_id: str
    label: str
    model_amount: float | None
    engine_amount: float
    engine_status: str
    verdict: str          # 一致 / 差异 / 模型漏项 / 模型多计 / 定性分歧
    severity: str         # high / medium / low
    note: str = ""


@dataclass
class AuditResult:
    items: list[ItemDiff]
    model_total: float
    engine_total: float
    gap: float
    citation_issues: list
    disputes: list[str] = field(default_factory=list)


def _fmt(x: float | None) -> str:
    return "—" if x is None else f"{x:,.2f}"


def compare(facts: dict, ext: AuditExtract, answer: str = "") -> AuditResult:
    a = analyze(facts)
    engine = {c.id: c for c in a.claims}
    model = {m.claim_id: m for m in ext.money}

    items: list[ItemDiff] = []
    disputes: list[str] = []

    for cid, c in engine.items():
        label = CLAIM_CN.get(cid, c.name)
        m = model.get(cid)
        m_amt = m.amount if m else None
        e_amt = round(c.amount, 2) if c.status == "成立" else 0.0

        if c.status == "成立":
            if m is None:
                items.append(ItemDiff(
                    cid, label, None, e_amt, c.status, "模型漏项", "high",
                    f"确定性引擎判定该项成立，可主张 {_fmt(e_amt)} 元，"
                    f"但模型的回答里没有提到这一项。"))
            elif m.negated:
                items.append(ItemDiff(
                    cid, label, m_amt, e_amt, c.status, "定性分歧", "high",
                    f"模型主张 {_fmt(m_amt)} 元，但同时认为存在时效或要件障碍不予计入；"
                    f"引擎按现有事实判定成立。**这是需要人工判断的分歧**，"
                    f"取决于当地裁判口径与仲裁申请时间。"))
                disputes.append(
                    f"{label}：模型认为「{m.segment[:40]}…」，引擎判成立。"
                    f"差 {_fmt(abs(e_amt - m_amt))} 元。")
            elif abs(m_amt - e_amt) <= TOL:
                items.append(ItemDiff(
                    cid, label, m_amt, e_amt, c.status, "一致", "low",
                    "模型金额与确定性计算一致。"))
            else:
                items.append(ItemDiff(
                    cid, label, m_amt, e_amt, c.status, "差异", "high",
                    f"模型主张 {_fmt(m_amt)} 元，确定性重算为 {_fmt(e_amt)} 元，"
                    f"差 {_fmt(abs(e_amt - m_amt))} 元。金额以确定性计算为准 —— "
                    f"公式在法条里写死，没有裁量空间。"))
        elif c.status == "待补证":
            if m is not None and not m.negated:
                items.append(ItemDiff(
                    cid, label, m_amt, 0.0, c.status, "模型多计", "high",
                    f"模型主张 {_fmt(m_amt)} 元，但引擎判定该项要件不齐"
                    f"（待补证），在补齐证据前不应计入可主张金额。"))
                disputes.append(f"{label}：模型计入 {_fmt(m_amt)} 元，引擎判待补证。")
            elif m is not None and m.negated:
                items.append(ItemDiff(
                    cid, label, m_amt, 0.0, c.status, "一致", "low",
                    "模型未计入该项，与引擎判定一致（均认为存在障碍）。"))
        else:  # 不成立
            if m is not None and not m.negated:
                items.append(ItemDiff(
                    cid, label, m_amt, 0.0, c.status, "模型多计", "high",
                    f"模型主张 {_fmt(m_amt)} 元，但引擎判定该项不成立。"))

    model_total = ext.total_stated if ext.total_stated else sum(
        m.amount for m in ext.money if not m.negated)
    engine_total = round(a.total, 2)

    return AuditResult(
        items=items,
        model_total=round(model_total, 2),
        engine_total=engine_total,
        gap=round(abs(model_total - engine_total), 2),
        citation_issues=check_citations_of(answer) if answer else [],
        disputes=disputes,
    )


def check_citations_of(answer: str) -> list[dict]:
    out = []
    for c in validate_citations(answer, _LAWS, _STATUTES):
        for i in c.issues:
            if i["severity"] in ("high", "medium"):
                out.append({
                    "raw": c.raw,
                    "code": i["code"],
                    "severity": i["severity"],
                    "title": i["title"],
                    "detail": i["detail"],
                })
    return out
