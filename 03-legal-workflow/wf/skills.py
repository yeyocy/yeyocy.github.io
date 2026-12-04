"""Skill 实现：把项目 1、2 的核心能力封装成契约化的单元。

这里刻意**不复制**代码，而是从 01/02 导入 —— 因为真实的工程里，
这些能力应该是一个共享包。三个项目放在同一个仓库根下，通过 sys.path 引用。

面试时这点值得讲：能力层（Skill）和应用层（工作流）分开，
新场景只要重新编排，不用重写能力。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

# 把兄弟项目加入 import 路径（真实工程里应做成 pip 包）
ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT / "01-contract-risk", ROOT / "02-legal-eval"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from crr.bm25 import BM25                      # noqa: E402
from crr.review import DOC_TYPE_LABEL, detect_doc_type  # noqa: E402
from crr.rules import apply_rules, load_rules  # noqa: E402
from crr.split import clause_locator, split_clauses as _split_clauses  # noqa: E402
from lev.checks import check_overreach, score_overreach  # noqa: E402
from lev.citation import load_laws, load_statutes, validate_citations  # noqa: E402
from lev.score import evaluate, to_dict        # noqa: E402

D01 = ROOT / "01-contract-risk" / "data"
D02 = ROOT / "02-legal-eval" / "data"

# 只加载一次（真实工程里应做成带缓存的 provider）
_RULES = load_rules(D01 / "rules.json")
_STATUTES = load_statutes(D02 / "statutes.json")
_LAWS = load_laws(D02 / "laws.json")
_INDEX = BM25([f"{s['title']} {' '.join(s['tags'])} {s['text']}" for s in _STATUTES])
_BY_ID = {s["id"]: s for s in _STATUTES}


# ---------------------------------------------------------------- 合同侧


def split_clauses(args: dict) -> dict:
    clauses = _split_clauses(args["text"])
    return {"clauses": clauses, "clause_count": len(clauses)}


def detect_type(args: dict) -> dict:
    return {"doc_type": detect_doc_type(args["text"])}


def match_rules(args: dict) -> dict:
    doc_type = args["doc_type"]
    rules = [r for r in _RULES if r.get("doc_type", "any") in ("any", doc_type)]
    findings: list[dict] = []
    for clause in args["clauses"]:
        for rule, hit in apply_rules(clause["text"], rules):
            findings.append({
                "rule_id": rule["id"],
                "title": rule["title"],
                "severity": rule["severity"],
                "category": rule["category"],
                "locator": clause_locator(clause),
                "evidence": hit["evidence"],
                "statute_ids": rule.get("statutes", []),
            })
    return {"findings": findings}


def retrieve_statutes(args: dict) -> dict:
    refs: list[dict] = []
    for f in args["findings"]:
        query = f"{f['title']} {f['evidence']}"
        hits = []
        for i, score in _INDEX.search(query, top_k=3):
            s = _STATUTES[i]
            hits.append({
                "id": s["id"],
                "label": f"{s['law']} {s['article']}《{s['title']}》",
                "score": round(score, 2),
            })
        refs.append({"rule_id": f["rule_id"], "hits": hits})
    return {"statute_refs": refs}


def summarize_contract(args: dict) -> dict:
    findings = args["findings"]
    high = sum(1 for f in findings if f["severity"] == "high")
    medium = sum(1 for f in findings if f["severity"] == "medium")
    label = DOC_TYPE_LABEL.get(args["doc_type"], args["doc_type"])
    sev_cn = {"high": "高危", "medium": "中危", "low": "提示"}
    lines = [
        f"合同类型：{label}，共 {args['clause_count']} 条",
        f"命中风险 {len(findings)} 处（高危 {high} / 中危 {medium}）",
    ]
    for f in findings[:5]:
        lines.append(
            f"  · [{sev_cn.get(f['severity'], f['severity'])}] "
            f"{f['locator']} {f['title']}（{f['evidence']}）"
        )
    if len(findings) > 5:
        lines.append(f"  · 另有 {len(findings) - 5} 处…")
    return {"summary": "\n".join(lines)}


def llm_enhance(args: dict) -> dict:
    """演示 optional 步骤：没配 API key 时抛错，引擎会跳过而不是中断。"""
    import os

    if not os.environ.get("DEEPSEEK_API_KEY"):
        raise RuntimeError("未配置 DEEPSEEK_API_KEY，跳过模型增强")
    return {"enhanced": True}


# ---------------------------------------------------------------- 回答侧


def validate_answer_citations(args: dict) -> dict:
    cits = validate_citations(args["answer"], _LAWS, _STATUTES)
    out = []
    for c in cits:
        out.append({
            "raw": c.raw,
            "law": c.law_raw,
            "article": c.article_num,
            "status": c.law_status,
            "in_corpus": c.in_corpus,
            "issues": c.issues,
        })
    high = sum(1 for c in cits if any(i["severity"] == "high" for i in c.issues))
    return {
        "citations": out,
        "citation_summary": {"total": len(cits), "high_issues": high},
    }


def detect_overreach(args: dict) -> dict:
    issues = check_overreach(args["answer"])
    return {
        "overreach": [
            {"code": i.code, "severity": i.severity, "title": i.title,
             "evidence": i.evidence}
            for i in issues
        ],
        "overreach_score": score_overreach(issues),
    }


def score_answer(args: dict) -> dict:
    ev = evaluate(args.get("question", ""), args["answer"], args.get("persona", "当事人"))
    return {"evaluation": to_dict(ev)}


def summarize_audit(args: dict) -> dict:
    ev = args["evaluation"]
    dims = " · ".join(f"{d['label']} {d['score']}" for d in ev["dimensions"])
    lines = [
        f"总分 {ev['total']}/100（{ev['grade']} 级 · {ev['verdict']}）",
        f"维度：{dims}",
    ]
    if ev.get("cap_reason"):
        lines.append(f"⚠ {ev['cap_reason']}")
    for i in ev["issues"][:5]:
        lines.append(f"  · [{i['severity']}] {i['title']}")
    return {"summary": "\n".join(lines)}


def dump(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2)
