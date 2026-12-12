"""案件数据模型。

字段设计的原则：**只存不能算出来的东西。**
    能算的（答辩期、上诉期、审限届满日）一律不存，用立案日 + 规则现算。
    一旦存下来就会过期，而过期的期限表比没有更危险。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date


# 程序类型决定整套期限规则
PROCEDURES = {
    "劳动仲裁": "劳动争议仲裁",
    "民一": "民事诉讼一审",
    "民二": "民事诉讼二审",
    "刑事": "刑事公诉一审",
}

STAGES = ["咨询", "已接案", "立案", "举证", "开庭", "判决", "上诉", "执行", "结案"]

SOURCES = ["老客户", "转介绍", "线上咨询", "律所分配", "公开渠道", "其他"]


@dataclass
class Party:
    name: str
    role: str = "原告"          # 原告 / 被告 / 申请人 / 被申请人 / 委托人
    phone: str = ""
    id_no: str = ""
    note: str = ""


@dataclass
class Case:
    id: str
    title: str                       # 案由，如「违法解除劳动合同赔偿金纠纷」
    procedure: str = "劳动仲裁"      # 见 PROCEDURES
    stage: str = "已接案"
    court: str = ""                  # 受理机关
    case_no: str = ""                # 案号

    client: Party | None = None      # 委托人
    opposing: Party | None = None    # 对方

    # 关键日期（只存「事实发生日」，不存推算出来的期限）
    consult_date: str = ""           # 咨询日
    accept_date: str = ""            # 接案日
    file_date: str = ""              # 立案 / 受理日
    hearing_date: str = ""           # 开庭日（手工填）
    judgment_date: str = ""          # 判决 / 裁决日
    service_date: str = ""           # 送达日

    amount: float = 0.0              # 标的额
    fee: float = 0.0                 # 收费
    fee_mode: str = "固定收费"       # 固定收费 / 风险代理 / 计时
    source: str = "线上咨询"         # 案源
    note: str = ""
    archived: bool = False

    created_at: str = field(default_factory=lambda: date.today().isoformat())

    # ---- 便捷 ----

    def d(self, name: str) -> date | None:
        v = getattr(self, name, "")
        if not v:
            return None
        try:
            y, m, dd = (int(x) for x in v.split("-"))
            return date(y, m, dd)
        except (ValueError, AttributeError):
            return None

    def label(self) -> str:
        return f"{self.id}｜{self.title}"
