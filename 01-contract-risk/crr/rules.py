"""规则引擎：把「风险条款」编码成可执行、可评测的规则。

为什么不是「把合同整段丢给大模型，让它找风险」：
    1. 不可评测。LLM 每次输出不一样，你没法算召回率和准确率，
       也就没法回答面试官那句「你怎么知道它找全了」。
    2. 不可解释。客户/面试官问「为什么这条是高风险」，你需要能指向具体规则和法条。
    3. 不稳定。同一份合同跑两次，漏掉的风险点不一样。
    4. 贵。每次审查都要过一遍长文本。

规则引擎负责「确定性的、已知的风险」，大模型负责「规则覆盖不到的语义判断」。
两者组合，既能评测，又能兜住长尾。这就是本项目的核心架构主张。
"""

from __future__ import annotations

import json
import re
from pathlib import Path


def load_rules(path: str | Path) -> list[dict]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    rules = data["rules"] if isinstance(data, dict) else data
    # 预编译正则，避免每条条款重复编译
    for r in rules:
        m = r.get("match", {})
        if m.get("kind") == "regex":
            m["_compiled"] = re.compile(m["pattern"])
    return rules


def _passes_check(value: float | None, check: dict | None) -> bool:
    if not check or value is None:
        return True
    op = check["type"]
    threshold = float(check["value"])
    if op == "number_gt":
        return value > threshold
    if op == "number_gte":
        return value >= threshold
    if op == "number_lt":
        return value < threshold
    if op == "number_lte":
        return value <= threshold
    return True


def match_rule(clause_text: str, rule: dict) -> dict | None:
    """在一条条款里尝试命中规则。命中返回证据，否则 None。"""
    m = rule["match"]
    kind = m["kind"]

    if kind == "regex":
        mo = m["_compiled"].search(clause_text)
        if not mo:
            return None
        value = None
        check = rule.get("check")
        if check:
            try:
                value = float(mo.group(check["field"]))
            except (IndexError, TypeError, ValueError):
                value = None
        if not _passes_check(value, check):
            return None
        return {"evidence": mo.group(0).strip(), "value": value}

    if kind == "keyword_any":
        hits = [k for k in m["keywords"] if k in clause_text]
        if not hits:
            return None
        return {"evidence": hits[0], "value": None, "matched_keywords": hits}

    if kind == "keyword_all":
        if all(k in clause_text for k in m["keywords"]):
            return {
                "evidence": " + ".join(m["keywords"]),
                "value": None,
                "matched_keywords": list(m["keywords"]),
            }
        return None

    raise ValueError(f"未知的 match.kind: {kind}")


def apply_rules(clause_text: str, rules: list[dict]) -> list[tuple[dict, dict]]:
    """返回 [(rule, hit), ...]"""
    out = []
    for rule in rules:
        hit = match_rule(clause_text, rule)
        if hit:
            out.append((rule, hit))
    return out
