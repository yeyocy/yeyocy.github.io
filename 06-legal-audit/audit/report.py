"""审计报告渲染。"""

from __future__ import annotations

from .compare import AuditResult

W = 78
LINE = "─" * W
THICK = "═" * W

MARK = {"一致": "✓", "差异": "✗", "模型漏项": "＋", "模型多计": "－", "定性分歧": "⚖"}
SEV = {"high": "高危", "medium": "中危", "low": "提示"}


def _w(s: str) -> int:
    return sum(2 if "\u4e00" <= ch <= "\u9fff" else 1 for ch in s)


def _pad(s: str, n: int) -> str:
    s = str(s)
    return s + " " * max(0, n - _w(s))


def _money(x: float | None) -> str:
    return "—" if x is None else f"{x:,.2f}"


def render(res: AuditResult, model_name: str = "", answer_len: int = 0) -> str:
    out: list[str] = [THICK, " 大模型法律回答审计报告", THICK]
    if model_name:
        out.append(f" 被审模型　{model_name}　（{answer_len} 字）")

    diffs = [i for i in res.items if i.verdict != "一致"]
    same = [i for i in res.items if i.verdict == "一致"]
    out.append(f" 比对结果　一致 {len(same)} 项　有问题 {len(diffs)} 项")
    out.append("")

    out.append(" ── 金额比对 " + "─" * (W - 12))
    out.append(f" {_pad('款项', 20)}{_pad('模型主张', 14)}{_pad('确定性重算', 14)}判断")
    out.append(" " + "─" * (W - 2))
    for i in res.items:
        out.append(
            f" {_pad(i.label, 20)}{_pad(_money(i.model_amount), 14)}"
            f"{_pad(_money(i.engine_amount) if i.engine_status == '成立' else '0.00（' + i.engine_status + '）', 14)}"
            f"{MARK.get(i.verdict, '·')} {i.verdict}"
        )
    out.append(" " + "─" * (W - 2))
    out.append(f" 模型合计 {_money(res.model_total)}　"
               f"引擎合计 {_money(res.engine_total)}　"
               f"差额 {_money(res.gap)}")

    if diffs:
        out += ["", " ── 分歧详情 " + "─" * (W - 12)]
        for i in diffs:
            out.append("")
            out.append(f" [{SEV[i.severity]}] {MARK.get(i.verdict,'·')} "
                       f"{i.label}　{i.verdict}")
            import textwrap
            out += textwrap.wrap(i.note, width=W - 6,
                                 initial_indent="      ", subsequent_indent="      ")

    if res.citation_issues:
        out += ["", " ── 引用核验 " + "─" * (W - 12)]
        for c in res.citation_issues:
            out.append(f" [{SEV.get(c['severity'],'提示')}] {c['raw']}　{c['title']}")
            import textwrap
            out += textwrap.wrap(c["detail"], width=W - 6,
                                 initial_indent="      ", subsequent_indent="      ")
    else:
        out += ["", " ── 引用核验 " + "─" * (W - 12),
                " 未发现失效、越界或未收录的引用。",]

    out += ["", THICK]
    if diffs:
        out.append(" 结论：金额上的差异以确定性重算为准（公式在法条里写死，无裁量空间）；")
        out.append("       定性上的分歧（如时效抗辩）不判谁对，需结合当地裁判口径人工确认。")
    else:
        out.append(" 结论：模型主张与确定性重算完全一致，未发现漏项或多计。")
    out.append(" 本工具不替代律师，只负责把「可核验的部分」核验掉。")
    out.append(THICK)
    return "\n".join(out)
