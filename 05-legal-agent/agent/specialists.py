"""专业专员：把办案流程拆成八个岗位。

为什么不是一个通用 Agent：
    通用 Agent 什么都能干一点，但每件事都干不深。真实律所是按岗位分工的——
    接待的负责追问和初筛，材料的负责分类和比对，分析的负责要件，
    文书的负责出稿。每个岗位有自己的输入、产出和判断标准。

    拆开之后有三个好处：
    1. 每个专员的职责边界清晰，出问题能定位到具体岗位
    2. 每个专员可以单独评测（这一步做得对不对）
    3. 用户可以只叫其中一个，不必跑全流程

专员之间通过 CaseMemory 共享上下文，不需要互相"对话"——
那是多 Agent 系统最常见的过度设计。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from .memory import CaseMemory
from .planner import Action


@dataclass
class Specialist:
    id: str
    name: str
    role: str                       # 一句话职责
    planner: object                 # 有 next(memory) -> Action
    deliverable: Callable[[CaseMemory], str]
    tools: list[str] = field(default_factory=list)


# ---------------------------------------------------------------- 各专员 Planner


class IntakePlanner:
    """接待专员：把口语描述变成结构化事实，缺什么问什么，判断能否成案。"""

    name = "intake"
    max_ask = 3

    def next(self, m: CaseMemory) -> Action:
        if not m.facts:
            return Action("先把你说的转成结构化事实，才能判断这事能不能办。",
                          "extract_facts", {})
        todo = [f for f in m.missing_core() if f not in m.asked_fields]
        if todo and len(m.asked_fields) < self.max_ask:
            f = todo[0]
            q = {
                "存在劳动关系": "你和这家单位之间是否存在劳动关系？有没有劳动合同、工资流水、工牌、考勤记录中的任意一项？",
                "入职日": "你是什么时候入职的？给个具体日期，比如 2023-03-01。",
                "离职日": "你是什么时候离职的？",
                "月工资": "离职前 12 个月的平均月工资是多少？税前、含奖金补贴。",
                "解除方式": "是哪种情况：公司单方辞退 / 协商解除 / 被迫离职 / 主动辞职 / 合同到期？",
            }.get(f, f"请补充：{f}")
            return Action(f"缺「{f}」，缺它算出来的数是错的——先问清楚。",
                          "ask_user", {"question": q, "field": f})
        return Action("事实收齐了，可以交给后面的专员。", "done", done=True)


class EvidencePlanner:
    """材料专员：分类、建时间轴、交叉比对找矛盾。"""

    name = "evidence"

    def next(self, m: CaseMemory) -> Action:
        cf = m.casefile
        if cf is None:
            return Action("先把材料读进来，逐份识别是什么。", "ingest_materials", {})
        if not cf.timeline:
            return Action(f"{len(cf.materials)} 份材料已分类，现在抽事实排时间轴。",
                          "build_timeline", {})
        if not cf.contradictions:
            return Action("时间轴有了。下一步最关键：同一件事在不同材料里说法一致吗？",
                          "cross_check", {})
        return Action("材料整理完毕。", "done", done=True)


class ResearchPlanner:
    """检索专员：给已成立的请求权找法条依据。"""

    name = "research"

    def next(self, m: CaseMemory) -> Action:
        if m.statute_refs:
            return Action("法条已检索。", "done", done=True)
        names = [r["name"] for r in m.claim_results.values()
                 if r["status"] in ("成立", "待补证")]
        q = " ".join(names) or "经济补偿 违法解除"
        return Action("结论必须能溯源到条文，先检索，不能凭记忆写法条号。",
                      "search_statute", {"query": q, "top_k": 5})


class AnalysisPlanner:
    """分析专员：逐要件涵摄。"""

    name = "analysis"

    def next(self, m: CaseMemory) -> Action:
        if m.claim_results:
            return Action("要件分析已完成。", "done", done=True)
        return Action("事实齐了，逐要件分析六类请求权。", "analyze_claims", {})


class CalcPlanner:
    """计算专员：复核每一项成立的请求权金额。"""

    name = "calc"

    def next(self, m: CaseMemory) -> Action:
        for cid in m.established_claims():
            if cid not in m.calc_checked:
                return Action(f"「{m.claim_results[cid]['name']}」要件成立，复核金额公式。",
                              "calc_claim", {"claim_id": cid})
        return Action("金额已全部复核。", "done", done=True)


class DocketPlanner:
    """期限专员：推算本案的法定期间。"""

    name = "docket"

    def next(self, m: CaseMemory) -> Action:
        if m.asked and "__docket__" in m.asked:
            return Action("期限已推算。", "done", done=True)
        m.asked.append("__docket__")
        proc = "劳动仲裁" if "劳动" in str(m.facts.get("解除方式", "")) or \
                              m.facts.get("存在劳动关系") else "民一"
        return Action("算一下这套程序里的答辩期、举证期、上诉期，别让当事人错过。",
                      "docket", {"procedure": proc})


class DraftPlanner:
    """文书专员：出稿。"""

    name = "draft"

    def next(self, m: CaseMemory) -> Action:
        done = [t.action for t in m.turns]
        if "draft" not in done:
            return Action("结论有了，直接出仲裁申请书——不用律师再填一遍表。",
                          "draft", {"kind": "仲裁申请书"})
        if done.count("draft") < 2:
            return Action("再配一份证据清单。", "draft", {"kind": "证据清单"})
        return Action("文书出齐。", "done", done=True)


class ReviewPlanner:
    """审查专员：交付前自查引用与越权。"""

    name = "review"

    def next(self, m: CaseMemory) -> Action:
        if m.citation_issues or (m.asked and "__reviewed__" in m.asked):
            return Action("引用已校验。", "done", done=True)
        m.asked.append("__reviewed__")
        # 优先校验文书正文（那是要交出去的东西），其次才是报告
        text = (m.drafts.get("仲裁申请书") or m.report or "")
        if not text:
            return Action("没有可校验的文本，跳过。", "done", done=True)
        return Action("交付前必须自查：引的法条是否真实存在、条文号有没有写错。",
                      "check_citations", {"text": text})


# ---------------------------------------------------------------- 专员清单


def _count(seq) -> int:
    return len(seq or [])


_BAD = ("critical", "high", "medium")


def _cite_summary(m: CaseMemory) -> str:
    """引用校验的产出摘要。

    区分「错误」和「提示」：像「第三十九条、第四十条」这种没重复写法律名的，
    检查器会按上下文推断并记一条 info —— 那是正确行为，不该报成问题。
    """
    issues = m.citation_issues or []
    if not issues:
        return "引用校验通过"
    bad = [i for i in issues if i.get("severity") in _BAD]
    info = len(issues) - len(bad)
    if bad:
        return f"高危 {len(bad)} 处，需修正"
    return f"引用均可核实（{info} 处推断提示）" if info else "引用校验通过"


def _docket_summary(m: CaseMemory) -> str:
    for t in reversed(m.turns):
        if t.action == "docket" and t.observation.ok:
            d = t.observation.data or {}
            sim = "（按今日立案推演）" if d.get("simulated") else ""
            return f"推算 {d.get('count', 0)} 项期限{sim}"
    return "未推算"


SPECIALISTS: list[Specialist] = [
    Specialist(
        "intake", "接待专员", "把口语描述转成结构化事实，缺什么问什么",
        IntakePlanner(),
        lambda m: f"事实 {_count(m.facts)} 项" +
                  (f"，缺 {'、'.join(m.missing_core())}" if m.missing_core() else "，已齐"),
        ["extract_facts", "ask_user"],
    ),
    Specialist(
        "evidence", "材料专员", "材料分类、建时间轴、交叉比对找矛盾",
        EvidencePlanner(),
        lambda m: (f"{_count(getattr(m.casefile, 'materials', []))} 份材料 · "
                   f"{_count(getattr(m.casefile, 'timeline', []))} 个节点 · "
                   f"{_count(getattr(m.casefile, 'contradictions', []))} 处矛盾")
        if m.casefile else "未读取材料",
        ["ingest_materials", "build_timeline", "cross_check"],
    ),
    Specialist(
        "analysis", "分析专员", "逐要件涵摄六类请求权",
        AnalysisPlanner(),
        lambda m: (f"成立 {len(m.established_claims())} 项 · "
                   f"待补证 {len(m.pending_claims())} 项") if m.claim_results else "未分析",
        ["analyze_claims"],
    ),
    Specialist(
        "research", "检索专员", "为请求权找法条依据",
        ResearchPlanner(),
        lambda m: f"命中 {_count(m.statute_refs)} 条法条",
        ["search_statute"],
    ),
    Specialist(
        "calc", "计算专员", "复核金额与计算式",
        CalcPlanner(),
        lambda m: f"可主张 {m.total_amount():,.2f} 元",
        ["calc_claim"],
    ),
    Specialist(
        "docket", "期限专员", "推算答辩期、举证期、上诉期、审限",
        DocketPlanner(),
        _docket_summary,
        ["docket"],
    ),    Specialist(
        "draft", "文书专员", "生成仲裁申请书与证据清单",
        DraftPlanner(),
        lambda m: f"已出 {[t.action for t in m.turns].count('draft')} 份文书",
        ["draft"],
    ),
    Specialist(
        "review", "审查专员", "交付前自查引用真实性",
        ReviewPlanner(),
        _cite_summary,
        ["check_citations"],
    ),
]

SPEC_MAP = {s.id: s for s in SPECIALISTS}
