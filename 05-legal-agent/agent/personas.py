"""两种人格的 Planner。

当事人：一段口语描述 → 追问 → 判断 → 算钱 → 给行动建议
律师：  一堆材料 → 分类 → 时间轴 → 找矛盾 → 要件分析 → 案卷

共用同一套工具（要件引擎、金额计算、法条检索），差别在**流程和产出形态**。
这才是「一个 Agent 两种用法」，不是两个产品。
"""

from __future__ import annotations

from .memory import CaseMemory
from .planner import Action, Planner


class LawyerPlanner:
    """律师模式：材料 → 案卷。

    判断顺序不是写死的流水线，而是读状态：
        有材料吗 → 没有就读取
        有分类吗 → 没有就分类（ingest 同时做）
        有时间轴吗 → 没有就建
        查过矛盾吗 → 没有就查
        分析过请求权吗 → 没有就分析
        核过金额吗 → 没有就核
        出案卷了吗 → 没有就出
    """

    name = "lawyer"

    def next(self, memory: CaseMemory) -> Action:
        cf = memory.casefile

        # ① 还没读材料
        if cf is None:
            return Action(
                thought="先把这堆材料读进来，逐份识别是什么。律师第一步永远是分材料。",
                tool="ingest_materials", args={},
            )

        # ② 材料分类完了，还没时间轴
        if not cf.timeline:
            return Action(
                thought=f"{len(cf.materials)} 份材料已分类。现在抽事实、按时间排——"
                        f"谁先违约、催告了没有，全看这条轴。",
                tool="build_timeline", args={},
            )

        # ③ 有轴了，还没查矛盾
        if not cf.contradictions and not memory.asked:
            memory.asked.append("__cross_checked__")
            return Action(
                thought=f"时间轴 {len(cf.timeline)} 个节点。下一步最关键："
                        f"同一件事在不同材料里说法一致吗？",
                tool="cross_check", args={},
            )

        # ④ 没做要件分析
        if not memory.claim_results:
            tail = (f"（发现 {len(cf.contradictions)} 处矛盾，分析时要带着看）"
                    if cf.contradictions else "")
            return Action(
                thought=f"事实已汇总{tail}。逐要件分析六类请求权。",
                tool="analyze_claims", args={},
            )

        # ⑤ 成立的请求权，金额没核
        for cid in memory.established_claims():
            if cid not in memory.calc_checked:
                name = memory.claim_results[cid]["name"]
                return Action(
                    thought=f"「{name}」要件成立，复核金额。",
                    tool="calc_claim", args={"claim_id": cid},
                )

        # ⑥ 出案卷
        if not memory.report:
            return Action(
                thought="分析完了。出一份案卷：材料目录 + 时间轴 + 矛盾 + 结论 + 待办。",
                tool="write_casefile", args={"body": build_casefile_text(memory)},
            )

        return Action(thought="案卷已生成。", tool="done", done=True)


def build_casefile_text(m: CaseMemory) -> str:
    cf = m.casefile
    L: list[str] = []

    L.append("一、材料目录")
    by_kind: dict[str, list] = {}
    for mat in cf.materials:
        by_kind.setdefault(mat.kind, []).append(mat)
    for kind, items in by_kind.items():
        L.append(f"　【{kind}】{len(items)} 份")
        for it in items:
            L.append(f"　　· {it.name}（{it.chars} 字）")
    L.append("")

    if cf.timeline:
        L.append("二、事实时间轴")
        for e in cf.timeline:
            L.append(f"　{e.date}　{e.desc}")
            L.append(f"　　　　　　（来源：{e.source}）")
        L.append("")

    if cf.contradictions:
        L.append("三、材料矛盾（重点）")
        for c in cf.contradictions:
            L.append(f"　【{c.field}】")
            for v, s in c.entries:
                L.append(f"　　{v}　←　{s}")
            L.append(f"　　→ {c.note}")
            L.append("")

    est = m.established_claims()
    pend = m.pending_claims()
    if est or pend:
        L.append("四、请求权分析")
        for cid, r in m.claim_results.items():
            if r["status"] == "不成立":
                continue
            mark = "✓" if r["status"] == "成立" else "?"
            L.append(f"　{mark} {r['name']}　【{r['status']}】")
            if r.get("amount"):
                L.append(f"　　　金额 {r['amount']:,.2f} 元")
            for e in r["elements"]:
                if e["status"] != "成立":
                    L.append(f"　　　· {e['name']}：{e['status']}（举证：{e['burden']}）")
        L.append("")
        if est:
            L.append(f"　可主张合计　{m.total_amount():,.2f} 元")
            L.append("")

    L.append("五、待办")
    for cid in pend:
        r = m.claim_results[cid]
        L.append(f"　· 补齐「{r['name']}」的证据")
    for c in (cf.contradictions or []):
        L.append(f"　· 就「{c.field}」的矛盾向当事人核实，或要求对方举证")
    L.append("　· 核对仲裁时效（一年，自知道权利被侵害之日起）")
    L.append("")
    L.append("本报告依据材料与法条生成，仅供参考，需经办律师复核。")
    return "\n".join(L)


def get_planner_for(persona: str, prefer: str = "auto") -> Planner:
    """按人格选 Planner。律师模式固定用脚本策略（材料处理是确定性流程）。"""
    from .planner import get_planner

    if persona == "律师":
        return LawyerPlanner()
    return get_planner(prefer)
