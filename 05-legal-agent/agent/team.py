"""专员团队：调度多个专业 Agent 协同办一个案子。

和「一个通用 Agent」的差别：
    通用 Agent 什么都能干一点，但每件事都干不深。
    团队模式下每个专员只做一件事，职责边界清晰，出问题能定位到岗位。

专员之间**不互相对话**——它们共享 CaseMemory，前一个的产出就是后一个的输入。
多 Agent 系统最常见的过度设计，就是让 Agent 之间聊天。
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

from .loop import NeedAnswer, _coerce_args
from .memory import CaseMemory, Observation, Turn
from .specialists import SPECIALISTS, SPEC_MAP, Specialist
from .tools import TOOL_MAP, ToolContext

# 默认办案流水线：接待 → 分析 → 检索 → 计算 → 期限 → 文书 → 审查
DEFAULT_CHAIN = ["intake", "analysis", "research", "calc", "docket", "draft", "review"]

# 律师模式流水线：材料 → 分析 → 检索 → 计算 → 期限 → 文书 → 审查
LAWYER_CHAIN = ["evidence", "analysis", "research", "calc", "docket", "draft", "review"]


@dataclass
class Handoff:
    sid: str
    name: str
    role: str
    steps: int
    ms: float
    deliverable: str
    ok: bool


@dataclass
class TeamResult:
    memory: CaseMemory
    handoffs: list[Handoff]
    status: str                 # ok / paused / error
    ms: float
    question: str = ""


class TeamSession:
    """可暂停的团队会话。"""

    def __init__(self, query: str, chain: list[str] | None = None,
                 answerer=None, max_steps_per: int = 8):
        self.memory = CaseMemory(query=query)
        self.memory.persona = "团队"
        self.ctx = ToolContext(memory=self.memory, answerer=self._ask)
        self.chain: list[Specialist] = [
            SPEC_MAP[s] for s in (chain or DEFAULT_CHAIN) if s in SPEC_MAP
        ]
        self.max_steps_per = max_steps_per
        self._answers: list[str] = []
        self._external = answerer
        self._si = 0
        self._steps_in_spec = 0
        self._spec_t0 = time.perf_counter()
        self._last_key: tuple[str, str] | None = None
        self.handoffs: list[Handoff] = []
        self.status = "ready"
        self.question = ""
        self._t0 = time.perf_counter()

    # ---- 回答器 ----

    def _ask(self, question: str) -> str | None:
        if self._external is not None:
            return self._external(question)
        if not self._answers:
            raise NeedAnswer(question)
        return self._answers.pop(0)

    def provide(self, answer: str) -> None:
        self._answers.append(answer)
        self.question = ""
        self.status = "ready"

    # ---- 推进 ----

    def _close_spec(self, spec: Specialist, ok: bool = True) -> None:
        try:
            deliverable = spec.deliverable(self.memory)
        except Exception as e:                                # noqa: BLE001
            deliverable = f"（产出统计失败：{e}）"
        self.handoffs.append(Handoff(
            sid=spec.id, name=spec.name, role=spec.role,
            steps=self._steps_in_spec,
            ms=(time.perf_counter() - self._spec_t0) * 1000,
            deliverable=deliverable, ok=ok,
        ))
        self._si += 1
        self._steps_in_spec = 0
        self._spec_t0 = time.perf_counter()
        self._last_key = None

    def advance(self) -> str:
        while self._si < len(self.chain):
            spec = self.chain[self._si]
            try:
                action = spec.planner.next(self.memory)
            except Exception as e:                            # noqa: BLE001
                self.status = "error"
                self._close_spec(spec, ok=False)
                return f"error: {spec.name} 异常 {type(e).__name__}: {e}"

            if action.done or action.tool == "done":
                self._close_spec(spec)
                continue

            tool = TOOL_MAP.get(action.tool)
            if tool is None:
                self.memory.record(Turn(
                    n=len(self.memory.turns) + 1, thought=action.thought,
                    action=action.tool, args=action.args,
                    observation=Observation(tool=action.tool, ok=False,
                                            error=f"未知工具 {action.tool}"),
                    by=spec.name,
                ))
                self._steps_in_spec += 1
                continue

            t1 = time.perf_counter()
            try:
                data = tool.fn(self.ctx, **_coerce_args(tool, action.args)) or {}
                obs = Observation(tool=action.tool, ok=True, data=data,
                                  ms=(time.perf_counter() - t1) * 1000)
            except NeedAnswer as na:
                self.question = na.question
                self.status = "paused"
                return "paused"
            except Exception as e:                            # noqa: BLE001
                obs = Observation(tool=action.tool, ok=False,
                                  error=f"{type(e).__name__}: {e}",
                                  ms=(time.perf_counter() - t1) * 1000)

            key = (action.tool, repr(sorted(action.args.items())))
            if key == self._last_key:
                self.memory.record(Turn(
                    n=len(self.memory.turns) + 1, thought="检测到重复动作，跳过本专员。",
                    action=action.tool, args=action.args, observation=obs,
                    state="重复动作", by=spec.name,
                ))
                self._close_spec(spec, ok=False)
                continue
            self._last_key = key

            s = self.memory.summary()
            state = (f"事实 {s['facts']}｜请求权 {s['claims']}"
                     f"（成立 {s['established']}/待补 {s['pending']}）"
                     f"｜合计 {s['total']:,.2f} 元")
            self.memory.record(Turn(
                n=len(self.memory.turns) + 1, thought=action.thought,
                action=action.tool, args=action.args, observation=obs,
                state=state, by=spec.name,
            ))
            self._steps_in_spec += 1

            if self._steps_in_spec >= self.max_steps_per:
                self._close_spec(spec, ok=False)

        # 收尾：把文书正文当报告
        if not self.memory.report:
            self.memory.report = (self.memory.drafts.get("仲裁申请书")
                                  or self.memory.drafts.get("案件摘要")
                                  or "")
        self.status = "ok"
        return "ok"

    def result(self) -> TeamResult:
        return TeamResult(
            memory=self.memory, handoffs=self.handoffs,
            status=self.status, ms=(time.perf_counter() - self._t0) * 1000,
            question=self.question,
        )
