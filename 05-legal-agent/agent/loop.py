"""Agent 主循环：想 → 做 → 看 → 再想。

支持两种用法：
    AgentRunner   批量跑完（CLI、评测），遇到追问用阻塞式 answerer
    AgentSession  可暂停/恢复（Web），Agent 追问时挂起，用户回答后从原处继续

为什么要可暂停：
    Agent 的价值有一半在「知道自己缺什么并主动问」。如果追问不能真交互，
    这个能力就退化成一句提示语，用户看到的仍然是一个黑箱。
"""

from __future__ import annotations

import inspect
import time
from dataclasses import dataclass

from .memory import CaseMemory, Observation, Turn
from .planner import Planner
from .tools import TOOL_MAP, ToolContext, ToolSpec


def _coerce_args(spec: ToolSpec, args: dict) -> dict:
    """把 function calling 模式下模型传进来的字符串参数，按函数签名转回正确类型。

    模型通过 tools schema 传参时，所有值都是字符串（如 top_k="3"），
    直接 **args 会触发 TypeError（字符串当切片索引）。这里用 inspect 拿真实签名，
    把 int/float/bool 参数强制转回正确类型，其余（含签名里没有的）原样透传。

    注意：模块开了 `from __future__ import annotations`，注解是字符串（如 "int"），
    不能直接 `hint is int`，要按字符串比较。
    """
    sig = inspect.signature(spec.fn)
    out: dict = {}
    for key, val in args.items():
        if key in sig.parameters:
            hint = sig.parameters[key].annotation
            # future annotations 下 hint 是字符串 "int" / "float" / "bool"
            hint_name = hint if isinstance(hint, str) else getattr(hint, "__name__", "")
            if hint_name in ("int",) and isinstance(val, str):
                try:
                    out[key] = int(val)
                    continue
                except (TypeError, ValueError):
                    pass
            elif hint_name in ("float",) and isinstance(val, str):
                try:
                    out[key] = float(val)
                    continue
                except (TypeError, ValueError):
                    pass
            elif hint_name in ("bool",) and isinstance(val, str):
                out[key] = val.strip().lower() in ("true", "1", "yes", "是")
                continue
        out[key] = val
    return out


class NeedAnswer(Exception):
    """Agent 需要用户回答一个问题才能继续。"""

    def __init__(self, question: str, field: str = ""):
        super().__init__(question)
        self.question = question
        self.field = field


@dataclass
class RunResult:
    memory: CaseMemory
    status: str                 # ok / max_steps / loop_detected / error
    steps: int
    ms: float
    error: str = ""


class AgentSession:
    """可暂停的 Agent 会话。"""

    def __init__(self, planner: Planner, query: str, max_steps: int = 12,
                 answerer=None):
        self.planner = planner
        self.max_steps = max_steps
        self.memory = CaseMemory(query=query)
        self._answers: list[str] = []
        self._external = answerer            # 阻塞式回答器（CLI 用）
        self.pending: str | None = None
        self.status = "ready"
        self.started = time.perf_counter()
        self.ctx = ToolContext(memory=self.memory, answerer=self._ask)

    # ---- 回答器 ----

    def _ask(self, question: str) -> str | None:
        if self._external is not None:
            return self._external(question)
        if not self._answers:
            raise NeedAnswer(question)
        return self._answers.pop(0)

    def provide(self, answer: str) -> None:
        """用户回答了挂起的问题。"""
        self._answers.append(answer)
        self.pending = None
        self.status = "ready"

    # ---- 推进 ----

    def advance(self) -> str:
        """一直推进到结束 / 挂起 / 超步 / 出错。返回状态字符串。"""
        seen: list[tuple[str, str]] = []
        last_tool, same_count = "", 0
        # 这些工具正常只该跑一两次，连发说明模型在原地打转
        # （calc_claim 除外：多个请求权需要连续计算，属正常用法）
        no_repeat = {"check_citations", "search_statute", "extract_facts",
                     "analyze_claims", "draft"}

        while len(self.memory.turns) < self.max_steps:
            # 防护：不该连发的工具被连续调 3 次 → 模型在原地打转，强制收尾
            if same_count >= 3 and last_tool in no_repeat:
                if self.memory.drafts:
                    self.memory.record(Turn(
                        n=len(self.memory.turns) + 1,
                        thought=f"{last_tool} 已反复执行，材料齐备，收尾。",
                        action="done", args={},
                        observation=Observation(tool="done", ok=True),
                        state="完成（同一工具连续多次，提前结束）",
                    ))
                    self.status = "ok"
                    return "ok"
                self.status = "loop_detected"
                return "loop_detected"
            try:
                if self.planner.name == "llm":
                    action = self.planner.next(self.memory, list(TOOL_MAP.values()))  # type: ignore[call-arg]
                else:
                    action = self.planner.next(self.memory)
            except Exception as e:                                    # noqa: BLE001
                self.status = "error"
                return f"error: Planner 异常 {type(e).__name__}: {e}"

            if action.done or action.tool == "done":
                self.memory.record(Turn(
                    n=len(self.memory.turns) + 1, thought=action.thought,
                    action="done", args={}, observation=Observation(tool="done", ok=True),
                    state="完成",
                ))
                self.status = "ok"
                return "ok"

            spec = TOOL_MAP.get(action.tool)
            if spec is None:
                obs = Observation(tool=action.tool, ok=False,
                                  error=f"未知工具 {action.tool}")
            else:
                t1 = time.perf_counter()
                try:
                    data = spec.fn(self.ctx, **_coerce_args(spec, action.args)) or {}
                    obs = Observation(tool=action.tool, ok=True, data=data,
                                      ms=(time.perf_counter() - t1) * 1000)
                except NeedAnswer as na:
                    # 挂起：不记录这一步，用户回答后同一动作会重放
                    self.pending = na.question
                    self.status = "paused"
                    return "paused"
                except TypeError as e:
                    obs = Observation(tool=action.tool, ok=False, error=f"参数错误：{e}",
                                      ms=(time.perf_counter() - t1) * 1000)
                except Exception as e:                                # noqa: BLE001
                    obs = Observation(tool=action.tool, ok=False,
                                      error=f"{type(e).__name__}: {e}",
                                      ms=(time.perf_counter() - t1) * 1000)

            key = (action.tool, repr(sorted(action.args.items(), key=lambda x: x[0])))
            if key in seen:
                # 重复同一动作（不只是相邻重复）：若已有文书/结论则优雅收尾，否则判循环
                if self.memory.drafts:
                    self.memory.record(Turn(
                        n=len(self.memory.turns) + 1, thought="所需材料已齐备，提前收尾。",
                        action="done", args={}, observation=Observation(tool="done", ok=True),
                        state="完成（检测到重复动作，提前结束）",
                    ))
                    self.status = "ok"
                    return "ok"
                self.status = "loop_detected"
                return "loop_detected"
            seen.append(key)
            same_count = same_count + 1 if action.tool == last_tool else 1
            last_tool = action.tool

            s = self.memory.summary()
            state = (f"事实 {s['facts']}｜请求权 {s['claims']}"
                     f"（成立 {s['established']}/待补 {s['pending']}）"
                     f"｜合计 {s['total']:,.2f} 元")
            self.memory.record(Turn(
                n=len(self.memory.turns) + 1, thought=action.thought,
                action=action.tool, args=action.args, observation=obs, state=state,
            ))

        self.status = "max_steps"
        return "max_steps"

    def result(self) -> RunResult:
        return RunResult(
            memory=self.memory, status=self.status,
            steps=len(self.memory.turns),
            ms=(time.perf_counter() - self.started) * 1000,
        )


class AgentRunner:
    """批量执行器：一次跑完，追问用阻塞式回答器。"""

    def __init__(self, planner: Planner, tools: list[ToolSpec] | None = None,
                 max_steps: int = 12):
        self.planner = planner
        self.max_steps = max_steps

    def run(self, query: str, answerer) -> RunResult:
        session = AgentSession(self.planner, query, self.max_steps, answerer=answerer)
        session.advance()
        return session.result()


# ---------------------------------------------------------------- 用户替身

class SimulatedUser:
    """评测用：从标注事实里回答问题，模拟真实用户。"""

    def __init__(self, answers: dict):
        self.answers = answers
        self.log: list[tuple[str, str | None]] = []

    def __call__(self, question: str) -> str | None:
        for field, val in self.answers.items():
            if field in question:
                self.log.append((question, str(val)))
                return str(val)
        self.log.append((question, None))
        return None


class InteractiveUser:
    """命令行用：真的问用户。"""

    def __init__(self, silent: bool = False):
        self.silent = silent
        self.log: list[tuple[str, str | None]] = []

    def __call__(self, question: str) -> str | None:
        print(f"\n  🤔 Agent 追问：{question}")
        if self.silent:
            self.log.append((question, None))
            return None
        try:
            ans = input("  你的回答（直接回车跳过）> ").strip()
        except EOFError:
            ans = ""
        self.log.append((question, ans or None))
        return ans or None
