"""轻量 token 计量：把每次模型调用的 usage 累计下来。

用途：成本模型与回归对比。不依赖任何第三方库，进程内累计，
需要持久化时调用 save()。
"""
from __future__ import annotations

import json
import threading
from pathlib import Path

_lock = threading.Lock()
_TOTAL = {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
_CACHE_HIT = {"prompt_cache_hit_tokens": 0}


def record(usage: dict | None, model: str = "") -> None:
    """记录一次调用的 usage（兼容 OpenAI / DeepSeek 两种字段命名）。"""
    if not isinstance(usage, dict):
        return
    with _lock:
        _TOTAL["calls"] += 1
        _TOTAL["prompt_tokens"] += int(usage.get("prompt_tokens") or 0)
        _TOTAL["completion_tokens"] += int(usage.get("completion_tokens") or 0)
        _TOTAL["total_tokens"] += int(usage.get("total_tokens") or 0)
        _CACHE_HIT["prompt_cache_hit_tokens"] += int(
            usage.get("prompt_cache_hit_tokens") or 0)


def snapshot() -> dict:
    with _lock:
        return {**_TOTAL, **_CACHE_HIT}


def reset() -> None:
    with _lock:
        for k in _TOTAL:
            _TOTAL[k] = 0
        for k in _CACHE_HIT:
            _CACHE_HIT[k] = 0


def save(path: str | Path) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(snapshot(), ensure_ascii=False, indent=2), encoding="utf-8")
    return p
