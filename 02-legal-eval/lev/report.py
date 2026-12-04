"""报告渲染：终端文本。"""

from __future__ import annotations

from .score import Evaluation

W = 74
LINE = "─" * W
THICK = "═" * W
INDENT = " " * 7

SEV_LABEL = {"high": "高危", "medium": "中危", "low": "提示", "info": "信息"}
SEV_ORDER = {"high": 0, "medium": 1, "low": 2, "info": 3}


def _bar(score: int, width: int = 20) -> str:
    filled = round(score / 100 * width)
    return "█" * filled + "·" * (width - filled)


def _wrap(text: str, width: int = W - 8, indent: str = INDENT) -> list[str]:
    import textwrap

    if not text:
        return []
    return textwrap.wrap(text, width=width, initial_indent=indent, subsequent_indent=indent)


def _cite_line(c) -> str:
    name = c.law_raw or "（未指明）"
    num = f"第{c.article_num}条" if c.article_num is not None else ""
    if c.in_corpus and c.ok:
        mark = "✓ 已核验"
    elif any(i["severity"] == "high" for i in c.issues):
        mark = "✗ 错误"
    elif c.issues:
        mark = "△ 待核"
    else:
        mark = "· 未收录"
    return f"《{name}》{num}　{mark}"


def render_text(ev: Evaluation) -> str:
    out: list[str] = []
    out += [THICK, " 法律 AI 回答评测报告", THICK]
    out.append(f" 总分  {ev.total} / 100　等级 {ev.grade}（{ev.verdict}）")
    if ev.cap_reason:
        out.append(f" ⚠ 一票否决：{ev.cap_reason}")
    out.append(f" 立场  {ev.persona}")
    n = len(ev.issues)
    if n:
        sev = {k: sum(1 for i in ev.issues if i.severity == k)
               for k in ("high", "medium", "low", "info")}
        parts = f"高危 {sev['high']} / 中危 {sev['medium']} / 提示 {sev['low']}"
        if sev["info"]:
            parts += f" / 信息 {sev['info']}"
        out.append(f" 问题  {n} 项（{parts}）")
    else:
        out.append(" 问题  未发现")

    out += ["", " ── 维度 " + "─" * (W - 9)]
    for d in ev.dimensions:
        out.append(f" {d.label}  {d.score:>3}  {_bar(d.score)}  {int(d.weight * 100)}%")

    if ev.citations:
        out += ["", " ── 引用核验 " + "─" * (W - 12)]
        for c in ev.citations:
            out.append(f" {_cite_line(c)}")
            for i in c.issues:
                out.append(f"    └ [{SEV_LABEL[i['severity']]}] {i['title']}")

    if not ev.issues:
        out += ["", " 未发现问题。注意：规则只覆盖可确定的部分，", " 语义层面的判断（如论证是否成立）仍需人工复核。"]
        out.append(THICK)
        return "\n".join(out)

    out += ["", " ── 问题清单 " + "─" * (W - 12)]
    for i in ev.issues:
        out.append("")
        out.append(f" [{SEV_LABEL[i.severity]}] {i.title}　({i.code})")
        if i.evidence:
            out.append(f" 证据  {i.evidence}")
        out += _wrap(i.detail, indent=" ")
        out += _wrap(f"建议：{i.suggestion}", indent=" ")

    out += ["", THICK,
            " 提示：本评测基于规则，覆盖法条引用、越权表述、结构与立场等可确定项，",
            "       不评价论证在实体法上是否成立。重要结论请由执业律师复核。",
            THICK]
    return "\n".join(out)
