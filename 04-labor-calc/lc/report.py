"""报告渲染。"""

from __future__ import annotations

from . import calc
from .engine import Analysis, ClaimResult

W = 76
LINE = "─" * W
THICK = "═" * W
IND = " " * 7

MARK = {"成立": "✓", "不成立": "✗", "证据不足": "?", "待补证": "?", "被吸收": "–"}


def _bar(x: float) -> str:
    return f"{x:,.2f}"


def _wrap(text: str, width: int = W - 8, indent: str = IND) -> list[str]:
    import textwrap

    if not text:
        return []
    return textwrap.wrap(text, width=width, initial_indent=indent, subsequent_indent=indent)


def _claim_block(c: ClaimResult) -> list[str]:
    out = [LINE, f" {MARK.get(c.status, '·')} {c.name}　【{c.status}】", LINE]
    for e in c.elements:
        out.append(f" {e.id} {e.name:<10} {MARK.get(e.status, '·')} {e.status:<4} 举证：{e.burden}")
        if e.status in ("证据不足", "不成立"):
            out += _wrap(e.reason, indent="     ")
    if c.status == "成立" and c.calc.get("ok"):
        out.append("")
        out.append(f" 金额  {_bar(c.amount)} 元")
        items = c.calc.get("items")
        if items:
            for it in items:
                out.append(f"       · {it['type']} {it['hours']}h × {it['rate']} = {_bar(float(it['amount']))} 元")
        elif c.calc.get("formula"):
            out.append(f" 公式  {c.calc['formula']}")
        if c.calc.get("statute"):
            out.append(f" 依据  {c.calc['statute']}")
        if c.calc.get("note"):
            out += _wrap(c.calc["note"], indent=" 注意  ")
    elif c.status == "待补证":
        out.append("")
        out.append(" 结论  要件尚缺证据，补齐后可主张；未补齐前不建议以此单独提起仲裁。")
    elif c.status == "被吸收":
        out += _wrap(c.note or "与已成立的请求权择一适用。", indent=" 说明  ")
    return out


def render_text(a: Analysis) -> str:
    f = a.facts
    out: list[str] = [THICK, " 劳动争议请求权分析", THICK]

    months = calc.service_months(f.get("入职日"), f.get("离职日"))
    out.append(f" 入职  {f.get('入职日', '—')}　离职 {f.get('离职日', '—')}"
               f"　工作 {months if months is not None else '—'} 个月")
    out.append(f" 月工资 {f.get('月工资', '—')} 元"
               f"　当地社平 {f.get('社平工资', '—')} 元"
               f"　解除方式 {f.get('解除方式', '—')}")
    if f.get("解除理由"):
        out.append(f" 解除理由 {f['解除理由']}")

    established = [c for c in a.claims if c.status == "成立"]
    pending = [c for c in a.claims if c.status == "待补证"]
    out.append("")
    out.append(f" 成立 {len(established)} 项　待补证 {len(pending)} 项　"
               f"不成立 {sum(1 for c in a.claims if c.status == '不成立')} 项")

    for c in a.claims:
        if c.status == "不成立":
            continue
        out += [""] + _claim_block(c)

    out += ["", THICK, " 金额汇总", THICK]
    out.append(f" 现可主张　{_bar(a.total)} 元")
    if a.potential:
        out.append(f" 补证后可达 {_bar(a.potential)} 元（另有待补证请求权）")

    if a.gaps:
        out += ["", " ── 举证缺口 " + "─" * (W - 12)]
        by_burden: dict[str, list] = {}
        for g in a.gaps:
            by_burden.setdefault(g.burden, []).append(g)
        for burden, items in by_burden.items():
            who = "你（劳动者）需补" if burden == "劳动者" else "对方（用人单位）需举证"
            out.append(f"\n {who}")
            for g in items:
                out.append(f"   · {g.claim} / {g.element}")
                out.append(f"     需：{'、'.join(g.evidence)}")

    if a.notes:
        out += ["", " ── 提示 " + "─" * (W - 10)]
        for n in a.notes:
            out += _wrap(n, indent=" · ")

    out += ["", THICK,
            " 本报告依据法条与要件模型生成，仅供参考，不构成法律意见。",
            " 个案事实差异可能影响结论，重大权益请咨询执业律师。",
            THICK]
    return "\n".join(out)
