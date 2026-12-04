"""Skill 契约与工作流定义。

核心设计：**Skill 必须声明自己的输入和输出。**

这不是形式主义。法律 AI 最常见的事故是「上游给的数据下游用不了」——
比如检索环节返回的是法条 id，渲染环节以为拿到的是法条全文，于是报告里出现
一串 id。有了契约，引擎可以在**执行之前**就把这类问题拦下来。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass(frozen=True)
class SkillSpec:
    """一个可复用的法律能力单元。"""

    name: str                       # 唯一标识，如 split_clauses
    title: str                      # 中文名，用于展示
    description: str                # 做什么、边界在哪
    inputs: tuple[str, ...]         # 必需的输入键
    outputs: tuple[str, ...]        # 产出的输出键
    fn: Callable[[dict], dict]      # 实际执行函数：入参 dict → 出参 dict


class Registry:
    """Skill 注册表。"""

    def __init__(self) -> None:
        self._skills: dict[str, SkillSpec] = {}

    def register(self, spec: SkillSpec) -> None:
        if spec.name in self._skills:
            raise ValueError(f"Skill 重复注册：{spec.name}")
        self._skills[spec.name] = spec

    def get(self, name: str) -> SkillSpec | None:
        return self._skills.get(name)

    def all(self) -> list[SkillSpec]:
        return list(self._skills.values())


@dataclass
class Step:
    """工作流中的一个节点。"""

    id: str
    skill: str
    needs: tuple[str, ...] = ()         # 显式依赖（决定执行顺序）
    params: dict = field(default_factory=dict)   # 额外固定参数
    optional: bool = False              # 失败是否可跳过


@dataclass
class Workflow:
    """一条工作流：若干 Step + 初始输入声明。"""

    id: str
    title: str
    description: str
    seed: tuple[str, ...]               # 调用方必须提供的输入键
    steps: list[Step]
    note: str = ""


@dataclass
class StepRun:
    """单步执行记录。"""

    id: str
    skill: str
    title: str
    status: str                         # ok / failed / skipped
    ms: float
    outputs: dict = field(default_factory=dict)
    error: str = ""
    note: str = ""


@dataclass
class Execution:
    workflow: str
    title: str
    status: str                         # ok / failed
    ms: float
    steps: list[StepRun]
    context: dict
    error: str = ""
