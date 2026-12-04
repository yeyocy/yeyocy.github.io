"""报告渲染：终端可读文本 + JSON。

刻意不做表格对齐：中文是双宽字符，终端里用 len() 算宽度一定会错位。
所有标签统一为 2 个汉字（占 4 列），前缀固定 7 列，续行缩进 7 空格，任何终端都不会乱。
"""

from __future__ import annotations

import textwrap

from .review import SEVERITY_LABEL, Report

WIDTH = 74
INDENT = " " * 7
LINE = "─" * WIDTH
THICK = "═" * WIDTH


def _block(label: str, text: str) -> list[str]:
    """2 字标签 + 自动换行的正文块。"""
    if not text:
        return []
    wrapped = textwrap.wrap(text, width=WIDTH - 8) or [""]
    lines = [f" {label}  {wrapped[0]}"]
    lines.extend(f"{INDENT}{w}" for w in wrapped[1:])
    return lines


def _statute_line(s: dict) -> str:
    return f"{s['law']} {s['article']}《{s['title']}》"


def render_text(report: Report) -> str:
    out: list[str] = []
    st = report.stats

    out += [THICK, " 合同风险审查报告", THICK]
    out.append(f" 来源  {report.source}")
    out.append(f" 条款  {report.clause_count} 条")
    out.append(
        f" 命中  {st['total']} 处（高危 {st['high']} / 中危 {st['medium']}"
        f" / 提示 {st['low']}）"
    )
    out.append(f" 模型  {report.llm_name}")
    if st["by_category"]:
        out.append(" 分布  " + " · ".join(f"{k} {v}" for k, v in st["by_category"].items()))

    if report.summary:
        out.append("")
        out.append(" ── 摘要 " + "─" * (WIDTH - 8))
        out += _block("摘要", report.summary)

    if not report.findings:
        out.append("")
        out.append(" 未命中任何已知风险规则。")
        out.append(" 注意：这不等于合同没有风险，规则库只覆盖已编码的情形。")
        out.append(THICK)
        return "\n".join(out)

    for f in report.findings:
        label = SEVERITY_LABEL.get(f.severity, f.severity)
        out += ["", LINE, f" {label}  {f.rule_id}  {f.title}", LINE]
        out += _block("位置", f.locator)
        out += _block("证据", f.evidence)
        out += _block("立场", f.role)
        if f.value is not None:
            out += _block("数值", f"{f.value:g}")
        out += _block("说明", f.explain)
        out += _block("建议", f.suggestion)
        out += _block("谈判", f.note)

        if f.statutes:
            out.append(f" 依据  {_statute_line(f.statutes[0])}")
            out.extend(f"{INDENT}{_statute_line(x)}" for x in f.statutes[1:])
            out += _block("", f.statutes[0]["text"])

        for r in f.related:
            out.append(f" 参考  {_statute_line(r)}（检索分 {r.get('_score', 0)}）")

    out += [
        "",
        THICK,
        " 提示：本工具输出仅供参考，不构成法律意见。规则库覆盖范围有限，",
        "       重要合同请交执业律师复核。",
        THICK,
    ]
    return "\n".join(out)
