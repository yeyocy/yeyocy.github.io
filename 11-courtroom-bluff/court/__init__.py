"""破绽法庭（Courtroom Bluff）——零后端可运行的庭审博弈产品 + Agent 一致性评测工程。

模块：
    court.engine     庭审状态机（事实图谱 / 矛盾检测 / 心理防线 / 心证 / 证据触发）
    court.evaluator  Agent 多轮一致性评测器（4 维指标）
    court.llm_adapter OpenAI 兼容 LLM 接入 + JSON 约束 + 状态机兜底
"""

from .engine import (  # noqa: F401
    TrialEngine,
    load_cases,
    get_case,
    extract_slots,
    mark_spans,
    emotion_for,
    slots_conflict,
)

__all__ = [
    "TrialEngine",
    "load_cases",
    "get_case",
    "extract_slots",
    "mark_spans",
    "emotion_for",
    "slots_conflict",
]
__version__ = "1.0.0"
