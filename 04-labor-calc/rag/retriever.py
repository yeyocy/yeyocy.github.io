"""检索器：把 829 条法条变成可检索的索引。

语料来源与 04 原有数据一致（data/laws_full.json），不引入新数据源——
否则「检索效果」和「原引擎结论」会基于不同版本的条文，对不上。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .bm25 import BM25

DATA = Path(__file__).resolve().parent.parent / "data"
LAWS = DATA / "laws_full.json"


@dataclass
class Article:
    law: str
    short: str
    num: int
    label: str
    chapter: str
    text: str

    @property
    def key(self) -> str:
        """形如「劳动合同法:87」，与 gold 标注的格式一致。"""
        return f"{self.short}:{self.num}"

    def cite(self) -> str:
        return f"《{self.short}》{self.label}"

    def brief(self, n: int = 60) -> str:
        t = self.text.replace("\n", "")
        return t[:n] + ("…" if len(t) > n else "")


def load_articles(path: Path | None = None) -> list[Article]:
    data = json.loads((path or LAWS).read_text(encoding="utf-8"))
    out: list[Article] = []
    for law in data["laws"]:
        short = law["full_name"].replace("中华人民共和国", "")
        for a in law["articles"]:
            out.append(Article(
                law=law["full_name"], short=short, num=a["num"],
                label=a["label"], chapter=a["chapter"], text=a["text"],
            ))
    return out


class Retriever:
    """法条检索器。

    expand=True 时先做「实务术语 → 法条用词」映射再检索。
    默认开启，因为实测显示：不做映射时，纯法律术语表述的 Recall@5 只有 65%，
    主要原因是「代通知金」「员工手册」这类实务词在法条原文里根本不存在。
    """

    def __init__(self, articles: list[Article] | None = None, expand: bool = True):
        self.articles = articles if articles is not None else load_articles()
        self.expand = expand
        # 检索单元 = 法律名 + 条号 + 章节 + 正文
        self._index = BM25([
            f"{a.short} {a.label} {a.chapter} {a.text}" for a in self.articles
        ])

    def search(self, query: str, top_k: int = 5) -> list[tuple[Article, float]]:
        from .synonyms import expand as _expand

        q = _expand(query) if self.expand else query
        return [(self.articles[i], s) for i, s in self._index.search(q, top_k)]

    def get(self, law_hint: str, num: int) -> Article | None:
        hint = law_hint.replace("中华人民共和国", "")
        for a in self.articles:
            if a.num == num and (hint in a.short or a.short in hint):
                return a
        return None

    def __len__(self) -> int:
        return len(self.articles)
