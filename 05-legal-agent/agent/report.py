"""报告生成：把 Agent 累积的记忆变成一份可交付的案件研判报告。

报告里的每个结论都必须能溯源：
    金额 ← 计算式 ← 条文号
    要件 ← 事实 ← 证据
写不出依据的结论，一律不写进报告。
"""

from __future__ import annotations

from .memory import CaseMemory

SEV_MARK = {"成立": "✓", "不成立": "✗", "待补证": "?", "被吸收": "–"}


def _money(x: float) -> str:
    return f"{x:,.2f}"


def build_draft(m: CaseMemory) -> str:
    f = m.facts
    lines: list[str] = []

    if m.insufficient:
        lines.append("⚠ 信息不完整提示")
        lines.append(
            f"　本案仍缺关键事实：{'、'.join(m.missing_core())}。"
            f"以下结论是在信息残缺的情况下作出的，仅供参考，补齐后才能确定金额。"
        )
        lines.append("")

    lines.append("一、案情摘要")
    lines.append(
        f"　入职 {f.get('入职日', '—')}，离职 {f.get('离职日', '—')}；"
        f"月工资 {f.get('月工资', '—')} 元；解除方式：{f.get('解除方式', '—')}"
        + (f"；解除理由：{f['解除理由']}" if f.get("解除理由") else "")
    )
    lines.append("")

    lines.append("二、请求权分析")
    for cid, r in m.claim_results.items():
        if r["status"] == "不成立":
            continue
        lines.append(f"　{SEV_MARK.get(r['status'], '·')} {r['name']}　【{r['status']}】")
        for e in r["elements"]:
            lines.append(
                f"　　　{e['id']} {e['name']}：{e['status']}（举证：{e['burden']}）"
            )
        if r.get("amount"):
            lines.append(f"　　　金额 {_money(r['amount'])} 元")
    lines.append("")

    est = m.established_claims()
    if est:
        lines.append("三、金额汇总")
        for cid in est:
            r = m.claim_results[cid]
            lines.append(f"　{r['name']}：{_money(r.get('amount', 0))} 元")
        lines.append(f"　合计：{_money(m.total_amount())} 元")
        lines.append("")

    pend = m.pending_claims()
    if pend:
        lines.append("四、待补证事项")
        for cid in pend:
            r = m.claim_results[cid]
            lines.append(f"　{r['name']}：要件尚未齐备，补齐证据后可主张")
            for e in r["elements"]:
                if e["status"] == "证据不足":
                    lines.append(f"　　　· {e['name']}（举证责任：{e['burden']}）")
        lines.append("")

    if m.statute_refs:
        lines.append("五、主要法律依据")
        for s in m.statute_refs[:5]:
            lines.append(f"　《{s['law']}》{s['label']}")
        lines.append("")

    lines.append("六、提示")
    lines.append(
        "　仲裁时效一年，自知道或应当知道权利被侵害之日起算"
        "（《劳动争议调解仲裁法》第 27 条）。"
    )
    lines.append(
        "　本报告依据法条与要件模型生成，仅供参考，不构成法律意见。"
        "个案事实差异可能影响结论，重大权益请咨询执业律师。"
    )

    return "\n".join(lines)
