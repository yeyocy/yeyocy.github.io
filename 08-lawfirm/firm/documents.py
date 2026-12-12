"""文书生成：从案件数据直接出稿。

和「模板」的差别：
    模板要你把当事人、请求、金额一项项填进去；
    这里这些数据本来就在案件记录和要件引擎里，直接渲染。

能自动化的部分尽量自动化，剩下的留空让人填 —— 空白处比编造处安全。
"""

from __future__ import annotations

from datetime import date

from .models import Case

BLANK = "＿＿＿＿"


def _party_block(p, prefix: str) -> list[str]:
    """当事人信息块：主体一行，住所一行。"""
    if p is None:
        return [f"{prefix}：{BLANK}", f"　　　　住所：{BLANK}"]
    line = f"{prefix}：{p.name}"
    extras = []
    if p.id_no:
        extras.append(f"身份证号 {p.id_no}")
    if p.phone:
        extras.append(f"电话 {p.phone}")
    if extras:
        line += "，" + "，".join(extras)
    return [line, f"　　　　住所：{p.note or BLANK}"]


def _court_line(case: Case) -> str:
    """受理机关全称。已经带「委员会 / 法院」的不再重复追加。"""
    c = (case.court or "").strip()
    if not c:
        return f"{BLANK}劳动人事争议仲裁委员会"
    if any(k in c for k in ("委员会", "法院", "仲裁院")):
        return c
    return f"{c}劳动人事争议仲裁委员会"


def arbitration_application(case: Case, claims: list[dict] | None = None) -> str:
    """劳动仲裁申请书。claims 来自 04 的要件引擎（可选）。"""
    L: list[str] = []
    L.append("劳动人事争议仲裁申请书")
    L.append("")

    L += _party_block(case.client, "申请人")
    L.append("")
    L += _party_block(case.opposing, "被申请人")
    L.append(f"　　　　法定代表人：{BLANK}　职务：{BLANK}")
    L.append("")

    # 请求
    L.append("仲裁请求：")
    items: list[str] = []
    total = 0.0
    if claims:
        idx = 1
        for c in claims:
            if c.get("status") != "成立" or not c.get("amount"):
                continue
            amt = float(c["amount"])
            total += amt
            items.append(f"{'一二三四五六七八九十'[idx-1]}、请求裁决被申请人支付"
                         f"{c['name']} {amt:,.2f} 元；")
            idx += 1
    if not items:
        # 没有要件分析结果时，用案由兜底，金额取标的额
        items.append(f"一、请求裁决被申请人支付{case.title.replace('纠纷','')} "
                     f"{case.amount:,.2f} 元；")
        total = case.amount

    L += ["　" + s for s in items]
    L.append(f"　以上合计 {total:,.2f} 元。")
    L.append("")

    # 事实与理由
    L.append("事实与理由：")
    L.append(f"　申请人于{BLANK}年{BLANK}月入职被申请人处，任{BLANK}岗位，"
             f"双方约定月工资{BLANK}元。")
    L.append(f"　{BLANK}年{BLANK}月{BLANK}日，被申请人以{BLANK}为由解除与申请人的劳动合同。"
             f"申请人认为该解除行为不符合《劳动合同法》第三十九条、第四十条、第四十一条"
             f"规定的情形，构成违法解除。")
    L.append("　依据《劳动合同法》第四十八条、第八十七条，被申请人应当按经济补偿标准的二倍"
             "支付赔偿金。")
    L.append(f"　{BLANK}（补充事实经过、证据情况、协商过程等）")
    L.append("")
    L.append("　综上，申请人的仲裁请求具有事实和法律依据，恳请贵委依法支持。")
    L.append("")

    L.append("此致")
    L.append(_court_line(case))
    L.append("")
    L.append("")
    who = case.client.name if case.client else BLANK
    L.append(f"　　　　　　　　　　　　　　　　　　申请人：{who}")
    L.append(f"　　　　　　　　　　　　　　　　　　{date.today().year} 年 　 月 　 日")
    L.append("")
    L.append("附：1. 本申请书副本　份；2. 证据清单及证据材料　份；3. 申请人身份证明复印件。")
    return "\n".join(L)


def evidence_list(case: Case, items: list[dict] | None = None) -> str:
    """证据清单。items = [{name, purpose, source}]"""
    L = [f"证据清单", "", f"案件：{case.title}（{case.id}）", ""]
    L.append("序号｜证据名称｜证明目的｜来源｜页数")
    L.append("────┼──────────┼──────────────┼────────┼────")

    rows = items or []
    if not rows:
        rows = [
            {"name": "劳动合同", "purpose": "证明劳动关系成立及约定工资", "source": "申请人提供"},
            {"name": "工资条/银行流水", "purpose": "证明实际月工资标准", "source": "申请人提供"},
            {"name": "解除劳动合同通知书", "purpose": "证明解除事实及解除理由", "source": "被申请人出具"},
            {"name": "考勤记录", "purpose": "证明加班事实", "source": "申请人提供"},
            {"name": "微信聊天记录", "purpose": "证明协商过程与解除真实原因", "source": "申请人提供"},
        ]

    for i, r in enumerate(rows, 1):
        L.append(f" {i:>2} ｜{r.get('name','')}｜{r.get('purpose','')}｜{r.get('source','')}｜　　")
    L.append("")
    L.append(f"提交人：{case.client.name if case.client else BLANK}")
    L.append(f"提交日期：{date.today().isoformat()}")
    return "\n".join(L)


def case_summary(case: Case, analysis: dict | None = None) -> str:
    """一页纸的案件摘要，给律师自己看。"""
    L = [f"案件摘要　{case.id}", "─" * 46]
    L.append(f"案由　　{case.title}")
    L.append(f"程序　　{case.procedure}　阶段　{case.stage}")
    L.append(f"受理机关 {case.court or '—'}　案号 {case.case_no or '—'}")
    if case.client:
        L.append(f"委托人　{case.client.name}（{case.client.role}）")
    if case.opposing:
        L.append(f"对方　　{case.opposing.name}")
    L.append(f"标的额　{case.amount:,.2f} 元　收费 {case.fee:,.2f} 元（{case.fee_mode}）")
    L.append(f"案源　　{case.source}")

    if analysis:
        L.append("")
        L.append("请求权分析")
        for c in analysis.get("claims", []):
            if c.get("status") == "不成立":
                continue
            mark = "✓" if c["status"] == "成立" else "?"
            amt = f"　{c['amount']:,.2f} 元" if c.get("amount") else ""
            L.append(f"　{mark} {c['name']}【{c['status']}】{amt}")
        if analysis.get("total"):
            L.append(f"　可主张合计　{analysis['total']:,.2f} 元")

    if case.note:
        L.append("")
        L.append(f"备注　{case.note}")
    return "\n".join(L)


DOC_TYPES = {
    "仲裁申请书": arbitration_application,
    "证据清单": evidence_list,
    "案件摘要": case_summary,
}


def generate(kind: str, case: Case, **kw) -> str:
    fn = DOC_TYPES.get(kind)
    if not fn:
        raise ValueError(f"未知文书类型：{kind}，可选 {list(DOC_TYPES)}")
    return fn(case, **kw)
