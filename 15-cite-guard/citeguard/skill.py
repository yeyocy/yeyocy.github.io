"""cite-guard skill：可挂进任意 Agent 的引证校验步骤。

用法（Python）：
    from citeguard.skill import guard_answer
    result = guard_answer(model_output, threshold="warn")
    if not result["pass"]:
        hint = result["rewrite_hint"]   # 回灌给模型重写，或转人工
"""
from __future__ import annotations

import json
from typing import Any

from .checker import check, gate

SKILL_SPEC = {
    "name": "cite-guard",
    "version": "1.0.0",
    "description": "校验 AI 回答中的法条引证：法名是否存在、是否已废止、条号是否存在、条文与内容是否对应。",
    "input": {"answer": "string，待校验的模型回答"},
    "output": {
        "pass": "boolean，是否放行",
        "risk": "pass|review|warn|block",
        "risk_score": "0-100",
        "issues": "问题列表，含 code/detail/fix",
        "rewrite_hint": "string，可直接回灌给模型的重写提示",
    },
    "when_to_use": [
        "模型回答涉及法律条文引用时",
        "输出要直接呈现给用户、不能出错时",
        "对模型做评测，想统计幻觉率时",
    ],
}


def _build_rewrite_hint(rep) -> str:
    if not rep.issues:
        return ""
    lines = ["你的回答里有几处法条引证需要修正："]
    for i, issue in enumerate(rep.issues, 1):
        lines.append(f"{i}. {issue.citation.raw or '(无法律名的条号)'} —— {issue.detail}。建议：{issue.fix}")
    lines.append("请只输出修正后的答案，不要解释修改过程。")
    return "\n".join(lines)


def guard_answer(answer: str, question: str = "", threshold: str = "warn") -> dict[str, Any]:
    """校验单个回答。question 为空时只核法名与条号，不做相关性判断。"""
    passed, rep = gate(answer, question, threshold=threshold)
    d = rep.as_dict()
    d["pass"] = passed
    d["rewrite_hint"] = _build_rewrite_hint(rep)
    return d


def _summarize(results: list[dict]) -> dict[str, Any]:
    total = len(results)
    with_cite = sum(1 for r in results if r["checked"] > 0)
    blocked = sum(1 for r in results if not r["pass"])
    total_cites = sum(r["checked"] for r in results)
    bad_cites = sum(len(r["issues"]) for r in results)
    return {
        "total": total,
        "with_citation": with_cite,
        "blocked": blocked,
        "block_rate": round(blocked / total, 4) if total else 0.0,
        "citations": total_cites,
        "issues": bad_cites,
        "issue_rate": round(bad_cites / total_cites, 4) if total_cites else 0.0,
        "results": results,
    }


def batch_guard(answers: list[str], threshold: str = "warn") -> dict[str, Any]:
    """批量校验，不判相关性（无 question）。"""
    return _summarize([guard_answer(a, threshold=threshold) for a in answers])


def batch_guard_pairs(pairs: list[tuple[str, str]], threshold: str = "warn") -> dict[str, Any]:
    """pairs = [(question, answer), ...]；需要判相关性与领域错配时用这个。"""
    return _summarize([guard_answer(a, q, threshold=threshold) for q, a in pairs])


if __name__ == "__main__":
    demo = (
        "根据《合同法》第一百一十四条，可以主张违约金。"
        "另外依据《民法典》第五百六十三条，对方迟延履行主要债务、经催告后在合理期限内仍未履行的，可以解除合同。"
        "还可参考《民法典》第九万九千条。"
    )
    print(json.dumps(guard_answer(demo), ensure_ascii=False, indent=2))
