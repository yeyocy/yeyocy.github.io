"""cite-guard · 法条引证校验"""
from .checker import LABEL, SEVERITY, Report, check, gate
from .corpus import Corpus, cn2int, get_corpus
from .expand import expand_query
from .extract import Citation, extract
from .topic import detect_question_topic, topic_mismatch
from .skill import SKILL_SPEC, batch_guard, batch_guard_pairs, guard_answer

__version__ = "1.0.0"
__all__ = [
    "check", "gate", "Report", "LABEL", "SEVERITY",
    "extract", "Citation", "get_corpus", "Corpus", "cn2int",
    "expand_query", "detect_question_topic", "topic_mismatch",
    "guard_answer", "batch_guard", "batch_guard_pairs", "SKILL_SPEC",
]
