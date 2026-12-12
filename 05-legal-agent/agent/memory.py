"""工作记忆：Agent 在办理一个案件过程中累积的状态。

为什么单独抽出来：
    没有记忆的 Agent 只能做单步决策。有了记忆，它才能回答
    「我现在知道什么、还缺什么、已经试过什么」——这三个问题决定了下一步动作。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class Observation:
    """一次工具调用的结果。"""

    tool: str
    ok: bool
    data: dict = field(default_factory=dict)
    error: str = ""
    ms: float = 0.0


@dataclass
class Turn:
    """一个完整的「想 → 做 → 看」单元。"""

    n: int
    thought: str
    action: str
    args: dict
    observation: Observation
    state: str = ""          # 执行后的一句话状态摘要
    by: str = ""             # 哪个专员做的（团队模式）


@dataclass
class CaseMemory:
    """一个案件的全部上下文。"""

    query: str                                   # 用户的原始描述
    facts: dict = field(default_factory=dict)    # 已确认的事实
    asked: list[str] = field(default_factory=list)   # 已追问过的问题
    asked_fields: list[str] = field(default_factory=list)  # 已追问过的字段（防止重复问）
    insufficient: bool = False                   # 追问后仍缺关键信息
    claim_results: dict = field(default_factory=dict)  # claim_id → 结果
    amounts: dict = field(default_factory=dict)  # claim_id → 金额
    calc_checked: list[str] = field(default_factory=list)   # 已复核过金额的请求权
    statute_refs: list[dict] = field(default_factory=list)  # 已检索到的法条
    draft: str = ""                                          # 报告草稿
    citation_issues: list = field(default_factory=list)
    report: str = ""
    turns: list[Turn] = field(default_factory=list)
    casefile: object = None          # 律师模式：materials.CaseFile
    persona: str = "当事人"          # 当事人 / 律师 / 团队
    drafts: dict = field(default_factory=dict)   # 文书类型 → 正文
    started_at: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))

    # ---- 事实 ----

    def update_facts(self, d: dict) -> None:
        for k, v in d.items():
            if v is not None and v != "":
                self.facts[k] = v

    def missing_core(self) -> list[str]:
        """办理案件最少需要的事实。缺了这些，任何金额计算都不可靠。"""
        need = ["存在劳动关系", "入职日", "离职日", "月工资", "解除方式"]
        return [k for k in need if k not in self.facts]

    # ---- 请求权 ----

    def pending_claims(self) -> list[str]:
        return [cid for cid, r in self.claim_results.items() if r.get("status") == "待补证"]

    def established_claims(self) -> list[str]:
        return [cid for cid, r in self.claim_results.items() if r.get("status") == "成立"]

    def total_amount(self) -> float:
        return round(sum(self.amounts.values()), 2)

    # ---- 记录 ----

    def record(self, turn: Turn) -> None:
        self.turns.append(turn)

    def summary(self) -> dict:
        return {
            "facts": len(self.facts),
            "missing": self.missing_core(),
            "claims": len(self.claim_results),
            "established": len(self.established_claims()),
            "pending": len(self.pending_claims()),
            "total": self.total_amount(),
            "steps": len(self.turns),
        }
