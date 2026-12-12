"""案件存储：JSON 文件，够用就行。

为什么不上数据库：
    单个律师的案子量在几百件级别，JSON 完全够。
    上 SQLite 只会让「换个电脑继续用」变麻烦。
"""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from .models import Case, Party

DATA = Path(__file__).resolve().parent.parent / "data" / "cases.json"


def _to_case(d: dict) -> Case:
    c = Case(**{k: v for k, v in d.items()
                if k not in ("client", "opposing")})
    if d.get("client"):
        c.client = Party(**d["client"])
    if d.get("opposing"):
        c.opposing = Party(**d["opposing"])
    return c


def load(path: Path | None = None) -> list[Case]:
    p = path or DATA
    if not p.exists():
        return []
    data = json.loads(p.read_text(encoding="utf-8"))
    return [_to_case(d) for d in data]


def save(cases: list[Case], path: Path | None = None) -> None:
    p = path or DATA
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(
        json.dumps([asdict(c) for c in cases], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def find(cases: list[Case], key: str) -> Case | None:
    for c in cases:
        if c.id == key or c.id.lower() == key.lower():
            return c
    return None
