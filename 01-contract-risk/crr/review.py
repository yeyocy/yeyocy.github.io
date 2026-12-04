"""主流程编排：条款切分 → 规则命中 → 法条检索 → (可选) 大模型增强 → 报告对象。"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .bm25 import BM25
from .llm import BaseLLM, MockLLM
from .rules import apply_rules, load_rules
from .split import clause_locator, split_clauses

SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}
SEVERITY_LABEL = {"high": "高危", "medium": "中危", "low": "提示"}

DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent / "data"

# 领域前置分类：先判断这是哪类合同，再决定用哪些规则。
# 没有这一步，「劳动合同」的规则会命中「租赁合同」（两者都有甲方、违约金），
# 这是纯规则引擎最典型的误报来源。
DOC_TYPE_MARKERS = {
    "labor": ["劳动合同", "用人单位", "劳动者", "试用期", "竞业限制", "社会保险", "加班费", "工资"],
    "lease": ["租赁", "出租", "承租", "租金", "押金", "房屋"],
}

DOC_TYPE_LABEL = {"labor": "劳动合同", "lease": "租赁合同", "generic": "通用合同"}


def detect_doc_type(text: str) -> str:
    scores = {k: sum(text.count(m) for m in ms) for k, ms in DOC_TYPE_MARKERS.items()}
    best = max(scores, key=lambda k: scores[k])
    return best if scores[best] >= 3 else "generic"



@dataclass
class Finding:
    rule_id: str
    title: str
    category: str
    severity: str
    role: str
    clause_index: int
    locator: str
    evidence: str
    value: float | None
    explain: str
    suggestion: str
    statutes: list[dict] = field(default_factory=list)
    related: list[dict] = field(default_factory=list)
    note: str = ""


@dataclass
class Report:
    source: str
    doc_type: str
    clause_count: int
    findings: list[Finding]
    stats: dict
    summary: str = ""
    llm_name: str = "mock"


# ---------------------------------------------------------------- 数据装载


def load_statutes(data_dir: Path | str | None = None) -> list[dict]:
    data_dir = Path(data_dir or DEFAULT_DATA_DIR)
    return json.loads((data_dir / "statutes.json").read_text(encoding="utf-8"))


def build_statute_index(statutes: list[dict]) -> BM25:
    docs = [f"{s['title']} {' '.join(s['tags'])} {s['text']}" for s in statutes]
    return BM25(docs)


# ---------------------------------------------------------------- 主流程


def review_text(
    text: str,
    source: str = "<inline>",
    data_dir: Path | str | None = None,
    llm: BaseLLM | None = None,
    use_llm: bool = True,
) -> Report:
    data_dir = Path(data_dir or DEFAULT_DATA_DIR)
    statutes = load_statutes(data_dir)
    doc_type = detect_doc_type(text)
    rules = [
        r
        for r in load_rules(data_dir / "rules.json")
        if r.get("doc_type", "any") in ("any", doc_type)
    ]
    index = build_statute_index(statutes)
    by_id = {s["id"]: s for s in statutes}

    clauses = split_clauses(text)
    findings: list[Finding] = []

    for clause in clauses:
        for rule, hit in apply_rules(clause["text"], rules):
            primary = [by_id[sid] for sid in rule.get("statutes", []) if sid in by_id]
            primary_ids = {p["id"] for p in primary}

            related: list[dict] = []
            query = f"{clause['text']} {rule['title']}"
            for doc_i, score in index.search(query, top_k=3):
                cand = statutes[doc_i]
                if cand["id"] in primary_ids:
                    continue
                related.append({**cand, "_score": round(score, 2)})
                if len(related) >= 1:
                    break

            findings.append(
                Finding(
                    rule_id=rule["id"],
                    title=rule["title"],
                    category=rule["category"],
                    severity=rule["severity"],
                    role=rule.get("role", "双方"),
                    clause_index=clause["index"],
                    locator=clause_locator(clause),
                    evidence=hit["evidence"],
                    value=hit.get("value"),
                    explain=rule["explain"],
                    suggestion=rule["suggestion"],
                    statutes=primary,
                    related=related,
                )
            )

    findings.sort(key=lambda f: (SEVERITY_ORDER.get(f.severity, 9), f.clause_index))

    stats = {
        "total": len(findings),
        "high": sum(1 for f in findings if f.severity == "high"),
        "medium": sum(1 for f in findings if f.severity == "medium"),
        "low": sum(1 for f in findings if f.severity == "low"),
        "by_category": {},
    }
    for f in findings:
        stats["by_category"][f.category] = stats["by_category"].get(f.category, 0) + 1

    report = Report(
        source=source,
        doc_type=doc_type,
        clause_count=sum(1 for c in clauses if c["index"] > 0) or len(clauses),
        findings=findings,
        stats=stats,
        llm_name=(llm.name if llm else "mock"),
    )

    if use_llm and llm and not isinstance(llm, MockLLM) and llm.available() and findings:
        _enrich_with_llm(report, llm)

    return report


# ---------------------------------------------------------------- 大模型增强


_SYSTEM = (
    "你是一名合同审查律师助理。你只能依据【给出的风险点】和【条款原文】作答，"
    "不得虚构法条、事实或风险。你的输出必须是严格 JSON，不要加 markdown 代码块。"
)

_USER_TMPL = """合同来源：{source}

【已由规则引擎命中的风险点】
{findings_block}

请完成两件事，并输出如下 JSON：
{{
  "summary": "用不超过 3 句话概括这份合同最需要警惕的问题，面向签约方的立场",
  "items": [
    {{"rule_id": "R01", "note": "给签约方的一句谈判话术，不超过 40 字"}}
  ]
}}

要求：
1. items 必须覆盖上面列出的每一个 rule_id，一个不能漏。
2. note 要具体、可执行，不要写「建议仔细审查」这类空话。
3. 如果某个风险点你判断是误报，note 写「可能误报：<理由>」。
"""


def _findings_block(findings: list[Finding]) -> str:
    lines = []
    for f in findings:
        lines.append(
            f"- {f.rule_id}｜{SEVERITY_LABEL.get(f.severity, f.severity)}｜"
            f"{f.title}｜位置：{f.locator}｜证据：{f.evidence}"
        )
    return "\n".join(lines)


def _parse_json(raw: str) -> dict:
    raw = (raw or "").strip()
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.MULTILINE).strip()
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", raw, flags=re.DOTALL)
        if not m:
            return {}
        try:
            return json.loads(m.group(0))
        except json.JSONDecodeError:
            return {}


def _enrich_with_llm(report: Report, llm: BaseLLM) -> None:
    user = _USER_TMPL.format(
        source=report.source, findings_block=_findings_block(report.findings)
    )
    try:
        data = _parse_json(llm.complete(_SYSTEM, user))
    except Exception as exc:  # 网络/额度/解析问题都不应让主流程失败
        report.summary = f"（大模型增强失败，已降级为规则结果：{exc}）"
        return

    report.summary = (data.get("summary") or "").strip()
    notes = {
        item.get("rule_id"): (item.get("note") or "").strip()
        for item in data.get("items", [])
        if isinstance(item, dict)
    }
    for f in report.findings:
        f.note = notes.get(f.rule_id, "")


# ---------------------------------------------------------------- 序列化


def report_to_dict(report: Report) -> dict:
    return asdict(report)


def save_json(report: Report, path: Path | str) -> None:
    Path(path).write_text(
        json.dumps(report_to_dict(report), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
