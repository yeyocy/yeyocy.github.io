"""要件模型：把请求权拆成构成要件，逐要件判断，并分配举证责任。

这是整个项目的核心，也是它区别于「RAG 问答」的地方。

RAG 的做法：检索到相关法条 → 让模型回答。
本项目的做法：请求权 → 构成要件 → 逐要件判断（成立/不成立/证据不足）→ 举证责任归属 → 才能谈金额。

为什么要三态而不是二值：
    法律实务里最常见的状态不是「成立」也不是「不成立」，而是「证据不足」。
    比如用人单位说「严重违纪解除」，法律上并不因此就合法 —— 举证责任在单位，
    单位拿不出规章制度和违纪证据，就是违法解除。二值判断会把这种情况判错。

为什么举证责任这么重要：
    它决定了「谁去补证」。同一个要件，责任在劳动者还是用人单位，
    当事人的行动完全不同。这是法律意见里最有价值的部分之一。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from . import calc

# 三种状态
YES, NO, UNKNOWN = "成立", "不成立", "证据不足"


@dataclass
class Element:
    id: str
    name: str
    question: str
    burden: str                 # 举证责任方
    statutes: list[str]
    evidence: list[str]         # 需要哪些证据
    check: Callable[[dict], tuple[str, str]]
    note: str = ""


@dataclass
class Claim:
    id: str
    name: str
    short: str
    statutes: list[str]
    elements: list[Element]
    calc_fn: Callable[[dict], dict] | None = None
    exclusive_with: list[str] = field(default_factory=list)
    note: str = ""


# ---------------------------------------------------------------- 合法解除理由

ART39 = ["试用期不符合录用条件", "不符合录用条件", "严重违反", "严重违纪",
         "严重失职", "营私舞弊", "双重劳动关系", "欺诈", "胁迫", "刑事责任", "被追究刑事责任"]
ART40 = ["医疗期满", "不能从事原工作", "不能胜任工作", "客观情况发生重大变化",
         "客观情况发生重大变化"]
ART41 = ["经济性裁员", "裁员"]


def _tri(facts: dict, key: str, yes: str, no: str, unknown: str) -> tuple[str, str]:
    v = facts.get(key)
    if v is True:
        return YES, yes
    if v is False:
        return NO, no
    return UNKNOWN, unknown


# ---------------------------------------------------------------- 各要件


def e_labor_relation(f: dict) -> tuple[str, str]:
    return _tri(
        f, "存在劳动关系",
        "双方存在劳动关系，这是全部劳动法请求权的前提。",
        "不存在劳动关系，应走劳务/承揽等民事路径，不适用劳动合同法。",
        "案情未明确是否存在劳动关系。需先证明：劳动合同、工资流水、工牌、考勤记录、工作群聊天记录、社保缴纳记录，任一组即可。",
    )


def e_employer_terminated(f: dict) -> tuple[str, str]:
    mode = f.get("解除方式") or ""
    if "用人单位" in mode:
        return YES, f"解除由用人单位作出（{mode}）。"
    if mode:
        return NO, f"解除并非由用人单位单方作出（{mode}），不构成违法解除赔偿金的前提。"
    return UNKNOWN, "案情未说明解除由谁作出。需提供解除通知书、辞退邮件、谈话录音等。"


def e_termination_illegal(f: dict) -> tuple[str, str]:
    reason = (f.get("解除理由") or "").strip()
    if not reason:
        return YES, "案情未载明解除理由。用人单位无法说明合法依据的，推定构成违法解除。"
    if any(k in reason for k in ART39):
        return UNKNOWN, (
            f"「{reason}」属于第 39 条过失性辞退情形，但**举证责任在用人单位**："
            "需证明规章制度经民主程序制定并已公示、违纪事实成立、且解除前已通知工会。"
            "单位举证不能的，仍构成违法解除。"
        )
    if any(k in reason for k in ART40):
        return UNKNOWN, (
            f"「{reason}」属于第 40 条无过失性辞退，需证明法定情形确实成立，"
            "且应提前 30 日书面通知或额外支付一个月工资。"
        )
    if any(k in reason for k in ART41):
        return UNKNOWN, (
            f"「{reason}」属于第 41 条经济性裁员，需证明达到法定人数比例、"
            "已提前 30 日向工会或全体职工说明并听取意见、且向劳动行政部门报告。"
        )
    return YES, f"「{reason}」不属于第 39/40/41 条列举的合法解除情形，构成违法解除。"


def e_no_continue(f: dict) -> tuple[str, str]:
    v = f.get("劳动者要求继续履行")
    if v is True:
        return NO, "劳动者要求继续履行且合同尚能履行的，用人单位应当继续履行，此时不适用赔偿金。"
    return YES, "劳动者未要求继续履行（或合同已不能继续履行），可主张赔偿金。"


def e_severance_trigger(f: dict) -> tuple[str, str]:
    mode = f.get("解除方式") or ""
    reason = f.get("解除理由") or ""
    if "协商" in mode:
        return YES, "协商一致解除，属于第 46 条第 2 项，用人单位应支付经济补偿。"
    if "劳动者" in mode and ("被迫" in mode or "38" in mode):
        return YES, "劳动者依第 38 条被迫解除，属于第 46 条第 1 项。"
    if "期满" in mode or "终止" in mode:
        return YES, "劳动合同期满终止，属于第 46 条第 5 项（劳动者不同意续订的除外）。"
    if any(k in reason for k in ART40 + ART41):
        return YES, "属于第 40 条或第 41 条情形，用人单位应支付经济补偿。"
    if any(k in reason for k in ART39):
        return NO, "属于第 39 条过失性辞退，用人单位无需支付经济补偿。"
    if "辞职" in mode:
        return NO, "劳动者主动辞职，一般无权主张经济补偿（第 38 条被迫解除除外）。"
    return UNKNOWN, "案情未说明解除方式与理由，无法判断是否属于第 46 条列举的补偿情形。"


def e_service_period(f: dict) -> tuple[str, str]:
    m = calc.service_months(f.get("入职日"), f.get("离职日"))
    if m is None:
        return UNKNOWN, "缺少入职日或离职日，无法计算工作年限。"
    return YES, f"工作年限 {m} 个月（{m // 12} 年 {m % 12} 个月）。"


def e_wage_known(f: dict) -> tuple[str, str]:
    w = f.get("月工资")
    if w in (None, "", 0):
        return UNKNOWN, "缺少月工资。第 47 条要求按解除前 12 个月平均工资计算，需提供工资流水或工资条。"
    return YES, f"月工资 {w} 元，可据以计算。"


def e_written_contract_missing(f: dict) -> tuple[str, str]:
    signed = f.get("签书面合同")
    if signed is True:
        return NO, "已订立书面劳动合同，不适用第 82 条二倍工资。"
    if signed is False:
        return YES, "未订立书面劳动合同。"
    return UNKNOWN, "案情未说明是否签订书面劳动合同。"


def e_over_one_month(f: dict) -> tuple[str, str]:
    m = calc.service_months(f.get("入职日"), f.get("离职日"))
    if m is None:
        return UNKNOWN, "缺少入职日，无法判断是否超过一个月。"
    if m < 1:
        return NO, "用工不满一个月，尚在法定订立期限内。"
    return YES, f"用工已满 {m} 个月，超过第 10 条规定的「自用工之日起一个月内」期限。"


def e_not_employee_fault(f: dict) -> tuple[str, str]:
    if f.get("劳动者拒签") is True:
        return NO, "劳动者拒绝签订书面合同，用人单位可免责（需有书面通知与终止记录）。"
    return YES, "未签合同的原因可归责于用人单位（用人单位主张劳动者拒签的，需举证）。"


def e_overtime_exists(f: dict) -> tuple[str, str]:
    total = sum(int(f.get(k) or 0) for k in ("加班_工作日小时", "加班_休息日小时", "加班_法定节假日小时"))
    if total > 0:
        return YES, f"存在加班事实，合计 {total} 小时。"
    if total == 0 and any(k in f for k in ("加班_工作日小时", "加班_休息日小时", "加班_法定节假日小时")):
        return NO, "案情载明无加班，不产生加班费。"
    return UNKNOWN, "未提供加班时长。需考勤记录、打卡记录、排班表、工作群消息等。"


def e_overtime_arranged(f: dict) -> tuple[str, str]:
    if f.get("加班由单位安排") is False:
        return NO, "劳动者自愿留下且单位未安排、未默许的，一般不认定为加班。"
    return YES, (
        "加班由用人单位安排或知情未反对。举证规则：劳动者先就加班事实举证，"
        "但用人单位掌握考勤资料的，应由用人单位提供（司法解释一第 42 条）。"
    )


def e_overtime_unpaid(f: dict) -> tuple[str, str]:
    if f.get("已支付加班费") is True:
        return NO, "已支付加班费，仅可就差额部分主张。"
    return YES, "未见加班费支付记录，可主张全额。"


def e_annual_leave_eligible(f: dict) -> tuple[str, str]:
    m = calc.service_months(f.get("入职日"), f.get("离职日"))
    if m is None:
        return UNKNOWN, "缺少入职日，无法判断累计工作年限。"
    if m < 12:
        return NO, "累计工作不满 12 个月，不享受带薪年休假。"
    return YES, "累计工作满 12 个月，享受带薪年休假。"


def e_annual_leave_unused(f: dict) -> tuple[str, str]:
    owed = int(f.get("年休假_应休") or 0)
    taken = int(f.get("年休假_已休") or 0)
    if owed <= 0:
        return UNKNOWN, "未提供应休年休假天数，需按累计工作年限折算（1-10 年 5 天，10-20 年 10 天，20 年以上 15 天）。"
    if taken >= owed:
        return NO, f"应休 {owed} 天、已休 {taken} 天，无未休年假。"
    return YES, f"应休 {owed} 天、已休 {taken} 天，尚有 {owed - taken} 天未休。"


def e_annual_leave_not_waived(f: dict) -> tuple[str, str]:
    if f.get("书面放弃年假") is True:
        return NO, "劳动者书面提出不休年假的，用人单位只需支付正常工作期间工资。"
    return YES, "无劳动者书面放弃年休假的记录。"


def e_double_wage_limit(f: dict) -> tuple[str, str]:
    """二倍工资的仲裁时效。

    这是个**有争议**的问题，各地口径不同：
      · 北京、上海多数按「按月分别起算」，即只能主张申请仲裁前一年内的部分
      · 部分法院按「自应当订立书面合同之日起算」，满一年后整体过时效
    所以这里不硬判成立或不成立，而是标为需人工判断的争议点 ——
    硬判任何一种口径都会误导当事人。
    """
    end = f.get("离职日") or f.get("仲裁申请日")
    start = f.get("入职日")
    if not start:
        return UNKNOWN, "缺少入职日，无法判断二倍工资是否超过仲裁时效。"

    total = calc.service_months(start, end)
    if total is None:
        return UNKNOWN, "缺少日期，无法判断时效。"

    # 二倍工资的支付义务在「用工满一年之日」终止（第 82 条上限 11 个月）
    if total <= 12:
        return YES, f"用工 {total} 个月，二倍工资请求尚在支付期内，时效风险低。"

    start_d = calc.parse_date(start)
    end_d = calc.parse_date(end)
    if not start_d or not end_d:
        return UNKNOWN, "日期格式无法解析。"

    obligation_end = calc.add_months(start_d, 12)
    gap = calc.service_months(obligation_end, end_d)
    if gap is None:
        return UNKNOWN, "无法计算间隔。"

    if gap <= 12:
        return YES, (
            f"用工满一年（{obligation_end.isoformat()}）至主张之日仅 {gap} 个月，"
            f"未超过一年仲裁时效，二倍工资可主张。"
        )

    return UNKNOWN, (
        f"用工满一年为 {obligation_end.isoformat()}，距主张之日已 {gap} 个月，超过一年。"
        "**这是本案最大的争议点**：北京、上海多数按「按月分别起算」，只能主张申请仲裁前"
        "一年内的部分；部分法院按「自应订立书面合同之日起算」，满一年后整体过时效。"
        "两种口径下金额差异巨大，必须结合当地裁判口径判断，不能直接按 11 个月全额计入。"
    )


def e_notice_trigger(f: dict) -> tuple[str, str]:
    mode = f.get("解除方式") or ""
    reason = f.get("解除理由") or ""
    if "协商" in mode:
        return NO, "协商一致解除不适用第 40 条，不产生代通知金。"
    if "辞职" in mode or "劳动者" in mode:
        return NO, "劳动者一方解除不适用第 40 条，不产生代通知金。"
    if any(k in reason for k in ART40):
        return YES, f"「{reason}」属于第 40 条情形，适用代通知金规则。"
    if any(k in reason for k in ART39 + ART41):
        return NO, "不属于第 40 条情形，不产生代通知金。"
    return UNKNOWN, "解除理由不明，无法判断是否适用第 40 条。"


def e_no_notice(f: dict) -> tuple[str, str]:
    v = f.get("提前30日通知")
    if v is True:
        return NO, "已提前 30 日书面通知，无需支付代通知金。"
    return YES, "未提前 30 日书面通知，应额外支付一个月工资。"


# ---------------------------------------------------------------- 请求权定义


CLAIMS: list[Claim] = [
    Claim(
        id="illegal_termination",
        name="违法解除劳动合同赔偿金",
        short="赔偿金 2N",
        statutes=["《劳动合同法》第 48 条", "《劳动合同法》第 87 条", "《劳动合同法》第 47 条"],
        exclusive_with=["severance"],
        note="与经济补偿 N 不能并得，二者择一。",
        elements=[
            Element("E1", "劳动关系存在", "双方之间是否存在劳动关系？", "劳动者",
                    ["《劳动合同法》第 7 条"], ["劳动合同", "工资流水", "工牌", "考勤记录"],
                    e_labor_relation),
            Element("E2", "用人单位作出解除", "解除行为是否由用人单位作出？", "劳动者",
                    ["《劳动合同法》第 39-41 条"], ["解除通知书", "辞退邮件", "谈话录音"],
                    e_employer_terminated),
            Element("E3", "解除行为违法", "解除是否符合法定情形与程序？", "用人单位",
                    ["《劳动合同法》第 39 条", "第 40 条", "第 41 条", "第 43 条"],
                    ["规章制度及民主程序记录", "违纪事实证据", "工会通知记录", "考核记录"],
                    e_termination_illegal),
            Element("E4", "未要求继续履行", "劳动者是否要求继续履行合同？", "劳动者",
                    ["《劳动合同法》第 48 条"], ["书面意思表示"],
                    e_no_continue),
        ],
        calc_fn=lambda f: calc.illegal_termination_damages(
            f.get("月工资"), f.get("入职日"), f.get("离职日"), f.get("社平工资")),
    ),
    Claim(
        id="severance",
        name="解除劳动合同经济补偿",
        short="经济补偿 N",
        statutes=["《劳动合同法》第 46 条", "《劳动合同法》第 47 条"],
        elements=[
            Element("E1", "属于补偿情形", "是否属于第 46 条列举的应支付补偿情形？", "劳动者",
                    ["《劳动合同法》第 46 条"], ["解除通知", "协商协议"],
                    e_severance_trigger),
            Element("E2", "工作年限可确定", "在本单位工作多久？", "劳动者",
                    ["《劳动合同法》第 47 条"], ["入职登记表", "社保记录", "工资流水"],
                    e_service_period),
            Element("E3", "月工资可确定", "解除前 12 个月平均工资是多少？", "劳动者",
                    ["《劳动合同法》第 47 条第 3 款"], ["工资条", "银行流水"],
                    e_wage_known),
        ],
        calc_fn=lambda f: calc.severance(
            f.get("月工资"), f.get("入职日"), f.get("离职日"), f.get("社平工资")),
    ),
    Claim(
        id="double_wage",
        name="未订立书面劳动合同二倍工资",
        short="二倍工资",
        statutes=["《劳动合同法》第 10 条", "《劳动合同法》第 82 条"],
        elements=[
            Element("E1", "劳动关系存在", "是否已建立劳动关系？", "劳动者",
                    ["《劳动合同法》第 7 条"], ["工资流水", "工牌"], e_labor_relation),
            Element("E2", "未签书面合同", "是否订立了书面劳动合同？", "劳动者",
                    ["《劳动合同法》第 10 条"], ["劳动合同原件"], e_written_contract_missing),
            Element("E3", "超过一个月", "用工是否已超过一个月？", "劳动者",
                    ["《劳动合同法》第 10 条"], ["入职登记表"], e_over_one_month),
            Element("E4", "不可归责于劳动者", "未签合同是否因劳动者拒签？", "用人单位",
                    ["《劳动合同法实施条例》第 5 条", "第 6 条"],
                    ["书面签约通知", "劳动者拒签记录"], e_not_employee_fault),
            Element("E5", "未过仲裁时效", "二倍工资请求是否在时效内？", "劳动者",
                    ["《劳动争议调解仲裁法》第 27 条", "《劳动合同法》第 82 条"],
                    ["仲裁申请日期", "当地裁判口径"], e_double_wage_limit),
        ],
        calc_fn=lambda f: calc.double_wage_unsigned(
            f.get("月工资"),
            calc.service_months(f.get("入职日"), f.get("离职日")) or 0),
    ),
    Claim(
        id="overtime",
        name="加班费",
        short="加班费",
        statutes=["《劳动合同法》第 44 条", "《劳动法》第 44 条"],
        elements=[
            Element("E1", "存在加班事实", "是否有加班？", "劳动者",
                    ["《劳动法》第 41 条"], ["考勤记录", "打卡记录", "排班表"], e_overtime_exists),
            Element("E2", "由单位安排", "加班是否为用人单位安排或知情？", "劳动者",
                    ["《最高人民法院关于审理劳动争议案件适用法律问题的解释（一）》第 42 条"],
                    ["排班表", "加班审批单", "工作群消息"], e_overtime_arranged),
            Element("E3", "未支付加班费", "是否已支付加班费？", "用人单位",
                    ["《劳动法》第 44 条"], ["工资条中的加班费科目", "支付记录"],
                    e_overtime_unpaid),
        ],
        calc_fn=lambda f: calc.overtime(
            f.get("月工资"),
            f.get("加班_工作日小时") or 0,
            f.get("加班_休息日小时") or 0,
            f.get("加班_法定节假日小时") or 0),
    ),
    Claim(
        id="annual_leave",
        name="未休年休假工资",
        short="未休年假",
        statutes=["《职工带薪年休假条例》第 3 条", "第 5 条"],
        elements=[
            Element("E1", "累计工作满一年", "累计工作是否满 12 个月？", "劳动者",
                    ["《职工带薪年休假条例》第 3 条"], ["社保记录", "历年劳动合同"],
                    e_annual_leave_eligible),
            Element("E2", "存在未休天数", "应休多少天、实际休了多少天？", "劳动者",
                    ["《职工带薪年休假条例》第 3 条"], ["年休假申请记录", "考勤"],
                    e_annual_leave_unused),
            Element("E3", "非劳动者放弃", "劳动者是否书面提出不休？", "用人单位",
                    ["《企业职工带薪年休假实施办法》第 10 条"], ["书面放弃声明"],
                    e_annual_leave_not_waived),
        ],
        calc_fn=lambda f: calc.unused_annual_leave(
            f.get("月工资"), int(f.get("年休假_应休") or 0), int(f.get("年休假_已休") or 0)),
    ),
    Claim(
        id="notice_pay",
        name="代通知金",
        short="代通知金",
        statutes=["《劳动合同法》第 40 条"],
        elements=[
            Element("E1", "属于第 40 条情形", "解除是否属于第 40 条三种情形？", "用人单位",
                    ["《劳动合同法》第 40 条"], ["医疗期证明", "考核记录", "客观情况变化证据"],
                    e_notice_trigger),
            Element("E2", "未提前通知", "是否提前 30 日书面通知？", "用人单位",
                    ["《劳动合同法》第 40 条"], ["书面通知及送达记录"], e_no_notice),
        ],
        calc_fn=lambda f: calc.notice_pay(f.get("月工资")),
    ),
]

CLAIM_BY_ID = {c.id: c for c in CLAIMS}
