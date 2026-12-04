"""涵摄引擎：事实 → 要件 → 请求权 → 金额。

三态传播规则：
    任一要件「不成立」        → 请求权不成立
    否则任一要件「证据不足」  → 请求权待定（可主张，但需补证）
    全部「成立」              → 请求权成立，进入计算

择一规则：
    违法解除赔偿金 2N 与经济补偿 N 不能并得。若 2N 成立，N 标记为「被吸收」。
    这条如果写错，用户会以为自己能拿 3N —— 这是实务中最常见的误解之一。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .elements import CLAIMS, CLAIM_BY_ID, NO, UNKNOWN, YES, Claim


@dataclass
class ElementResult:
    id: str
    name: str
    question: str
    status: str
    reason: str
    burden: str
    evidence: list[str]
    statutes: list[str]


@dataclass
class ClaimResult:
    id: str
    name: str
    short: str
    status: str                       # 成立 / 不成立 / 待补证 / 被吸收
    elements: list[ElementResult]
    amount: float = 0.0
    calc: dict = field(default_factory=dict)
    note: str = ""


@dataclass
class Gap:
    """举证缺口：谁要补什么。"""
    claim: str
    element: str
    burden: str
    evidence: list[str]
    reason: str


@dataclass
class Analysis:
    facts: dict
    claims: list[ClaimResult]
    total: float
    potential: float
    gaps: list[Gap]
    notes: list[str]


def _eval_claim(claim: Claim, facts: dict, perspective: str = "劳动者") -> ClaimResult:
    """逐要件评估。

    perspective 决定「谁在主张」。举证责任在对方且对方举证不能时，
    后果由对方承担 —— 对主张方而言应视为成立，而不是「待补证」。
    这条规则如果写反，用户会白白放弃一笔本可以拿到的钱。
    """
    opposing = "用人单位" if perspective == "劳动者" else "劳动者"

    results: list[ElementResult] = []
    for e in claim.elements:
        status, reason = e.check(facts)

        if status == UNKNOWN and e.burden == opposing:
            status = YES
            reason = (
                reason
                + f"\n【举证责任在{opposing}】{opposing}举证不能的，应承担不利后果，"
                f"对{perspective}而言该要件可先行认定成立；庭审中{opposing}提出反证的除外。"
            )

        results.append(ElementResult(
            id=e.id, name=e.name, question=e.question, status=status,
            reason=reason, burden=e.burden, evidence=e.evidence, statutes=e.statutes,
        ))

    statuses = [r.status for r in results]
    if NO in statuses:
        claim_status = "不成立"
    elif UNKNOWN in statuses:
        claim_status = "待补证"
    else:
        claim_status = "成立"

    amount = 0.0
    calc_detail: dict = {}
    if claim_status == "成立" and claim.calc_fn:
        calc_detail = claim.calc_fn(facts) or {}
        if calc_detail.get("ok"):
            amount = float(calc_detail.get("amount") or 0)
        else:
            # 要件齐了但算不出来（通常是缺工资/日期）。
            # 不能报「成立 0 元」—— 那会让用户以为这项拿不到钱。
            # 正确语义是：法律关系成立，但金额待补充信息后确定。
            claim_status = "待补证"
            results.append(ElementResult(
                id="E0", name="金额可计算", question="计算所需的基数是否齐备？",
                status="证据不足", reason=calc_detail.get("reason", "缺少计算所需数据"),
                burden="劳动者", evidence=["工资流水", "入职与离职日期"], statutes=[],
            ))

    return ClaimResult(
        id=claim.id, name=claim.name, short=claim.short, status=claim_status,
        elements=results, amount=round(amount, 2), calc=calc_detail, note=claim.note,
    )


def analyze(facts: dict, perspective: str = "劳动者") -> Analysis:
    results = [_eval_claim(c, facts, perspective) for c in CLAIMS]
    by_id = {r.id: r for r in results}

    # 择一：2N 成立则 N 被吸收
    notes: list[str] = []
    ill = by_id.get("illegal_termination")
    sev = by_id.get("severance")
    if ill and sev and ill.status == "成立":
        if sev.status in ("成立", "待补证"):
            sev.status = "被吸收"
            sev.amount = 0.0
            notes.append(
                "违法解除赔偿金（2N）与经济补偿（N）不能并得，本案 2N 成立，N 已被吸收。"
                "若最终认定解除合法，则改按 N 主张。"
            )

    total = round(sum(r.amount for r in results if r.status == "成立"), 2)

    # 待补证请求权的「潜在金额」：假设全部要件成立时的金额
    potential = 0.0
    for r in results:
        if r.status != "待补证":
            continue
        claim = CLAIM_BY_ID[r.id]
        if claim.calc_fn:
            d = claim.calc_fn(facts) or {}
            if d.get("ok"):
                potential += float(d.get("amount") or 0)
    potential = round(potential, 2)

    gaps: list[Gap] = []
    for r in results:
        if r.status not in ("待补证", "不成立"):
            continue
        if r.status == "不成立":
            continue
        for e in r.elements:
            if e.status == UNKNOWN:
                gaps.append(Gap(
                    claim=r.name, element=e.name, burden=e.burden,
                    evidence=e.evidence, reason=e.reason,
                ))

    notes.append(
        "仲裁时效：劳动争议申请仲裁的时效期间为一年，自当事人知道或者应当知道其权利被侵害之日起计算"
        "（《劳动争议调解仲裁法》第 27 条）。劳动报酬争议在劳动关系存续期间不受一年限制，"
        "但劳动关系终止的，应当自终止之日起一年内提出。"
    )

    return Analysis(
        facts=facts, claims=results, total=total, potential=potential,
        gaps=gaps, notes=notes,
    )
