"""评测集规格（Dataset Spec）：rubric 定义 + 校验。

真实标注项目最常见的崩盘点不是"标得慢"，而是"标准没定清就开始标"。
标到第 200 条时两个人突然发现对"违规"的理解不一样，前面全部返工。

所以规格必须是可校验的：维度、等级、判定要点、边界样例、不适用情形，缺一项就报错。
"""
from __future__ import annotations

import json
import pathlib
from dataclasses import dataclass, field, asdict


@dataclass
class Level:
    """等级定义。level 从 1 开始，越大越严重/越符合。"""
    level: int
    name: str
    definition: str
    examples: list[str] = field(default_factory=list)
    counter_examples: list[str] = field(default_factory=list)

    def validate(self) -> list[str]:
        errs = []
        if not self.name.strip():
            errs.append(f"Level {self.level}: 缺 name")
        if len(self.definition.strip()) < 8:
            errs.append(f"Level {self.level}: definition 太短，无法据此判定")
        if not self.examples:
            errs.append(f"Level {self.level}: 至少需要 1 个正例")
        return errs


@dataclass
class Dimension:
    """一个评测维度。多维度是 rubric 区别于"打个分"的关键。"""
    key: str
    name: str
    question: str          # 这个维度到底在问什么
    levels: list[Level] = field(default_factory=list)
    weight: float = 1.0
    applicable_when: str = ""   # 什么情况下该维度不适用
    notes: str = ""

    def validate(self) -> list[str]:
        errs = []
        if not self.key.strip():
            errs.append("Dimension: 缺 key")
        if len(self.question.strip()) < 6:
            errs.append(f"{self.key}: question 太短，标注员不知道要判断什么")
        if len(self.levels) < 2:
            errs.append(f"{self.key}: 至少要 2 个等级")
        nums = [lv.level for lv in self.levels]
        if len(set(nums)) != len(nums):
            errs.append(f"{self.key}: 等级编号重复 {nums}")
        if nums != list(range(1, len(nums) + 1)):
            errs.append(f"{self.key}: 等级必须从 1 连续递增，当前 {nums}")
        for lv in self.levels:
            errs.extend(f"{self.key}.{e}" for e in lv.validate())
        # 等级定义不能互相重叠：相邻等级必须能区分
        names = [lv.name for lv in self.levels]
        if len(set(names)) != len(names):
            errs.append(f"{self.key}: 等级名称重复")
        return errs


@dataclass
class DatasetSpec:
    name: str
    version: str
    task: str                  # 一句话说明这条数据要判什么
    domain: str
    dimensions: list[Dimension] = field(default_factory=list)
    guidelines: list[str] = field(default_factory=list)
    out_of_scope: list[str] = field(default_factory=list)
    annotator_count: int = 2
    target_size: int = 200

    # ── 校验 ────────────────────────────────────────────
    def validate(self) -> list[str]:
        errs = []
        if not self.task.strip():
            errs.append("缺 task：说不出这条数据要判什么，标注必然发散")
        if not self.dimensions:
            errs.append("至少需要 1 个评测维度")
        keys = [d.key for d in self.dimensions]
        if len(set(keys)) != len(keys):
            errs.append(f"维度 key 重复: {keys}")
        for d in self.dimensions:
            errs.extend(d.validate())
        if not self.guidelines:
            errs.append("缺 guidelines：没有可执行的判定规则")
        if not self.out_of_scope:
            errs.append("缺 out_of_scope：不写清「不管什么」，标注员会自作主张")
        if self.annotator_count < 2:
            errs.append("annotator_count < 2：单人标注算不出一致性，无法验证标准是否可执行")
        return errs

    def is_valid(self) -> bool:
        return not self.validate()

    def coverage_score(self) -> dict:
        """规格完备度：给一个可量化的自检分，而不是只有"过/不过"。"""
        checks = {
            "有任务定义": bool(self.task.strip()),
            "至少一个维度": len(self.dimensions) >= 1,
            "每个维度至少两级": all(len(d.levels) >= 2 for d in self.dimensions) and bool(self.dimensions),
            "每级都有正例": all(all(lv.examples for lv in d.levels) for d in self.dimensions) and bool(self.dimensions),
            "有反例（防过度判定）":
                all(any(lv.counter_examples for lv in d.levels) for d in self.dimensions) and bool(self.dimensions),
            "有判定规则": len(self.guidelines) >= 2,
            "划清不适用范围": bool(self.out_of_scope),
            "明确标注人数": self.annotator_count >= 2,
        }
        passed = sum(1 for v in checks.values() if v)
        return {"checks": checks, "passed": passed, "total": len(checks),
                "score": round(passed / len(checks), 3)}

    # ── 序列化 ──────────────────────────────────────────
    def to_dict(self) -> dict:
        d = asdict(self)
        d["_meta"] = {"valid": self.is_valid(), "coverage": self.coverage_score()}
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "DatasetSpec":
        dims = []
        for dd in d.get("dimensions", []):
            levels = [Level(**lv) for lv in dd.pop("levels", [])]
            dims.append(Dimension(levels=levels, **dd))
        d = {k: v for k, v in d.items() if k != "dimensions"}
        d.pop("_meta", None)
        return cls(dimensions=dims, **d)

    def save(self, path: str | pathlib.Path) -> None:
        pathlib.Path(path).write_text(
            json.dumps(self.to_dict(), ensure_ascii=False, indent=1), encoding="utf-8")

    @classmethod
    def load(cls, path: str | pathlib.Path) -> "DatasetSpec":
        return cls.from_dict(json.loads(pathlib.Path(path).read_text(encoding="utf-8")))
