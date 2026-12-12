"""语料加载与索引：法律名称归一、条号索引、废止法识别。"""
from __future__ import annotations

import json
import pathlib
import re
import unicodedata

CORPUS_PATH = pathlib.Path(__file__).parent.parent / "corpus" / "laws.json"

# 中文数字 → 阿拉伯数字（用于「第五百六十三条」这类写法）
_CN_DIGITS = {"零": 0, "一": 1, "二": 2, "三": 3, "四": 4, "五": 5,
              "六": 6, "七": 7, "八": 8, "九": 9}
_CN_UNITS = {"十": 10, "百": 100, "千": 1000}


def cn2int(s: str) -> int | None:
    """把「五百六十三」「一百二十二」「九万九千」转成 int。失败返回 None。"""
    s = s.strip()
    if not s:
        return None
    if s.isdigit():
        return int(s)
    total, section, num = 0, 0, 0
    for ch in s:
        if ch in _CN_DIGITS:
            num = _CN_DIGITS[ch]
        elif ch in _CN_UNITS:
            unit = _CN_UNITS[ch]
            if num == 0:
                num = 1
            section += num * unit
            num = 0
        elif ch == "万":
            # 「九万九千」：万之前的 section 进位到万位
            if num:
                section += num
                num = 0
            total += (section or 1) * 10000
            section = 0
        else:
            return None
    return total + section + num


def norm(s: str) -> str:
    """归一化：全半角、去空白、去书名号。"""
    s = unicodedata.normalize("NFKC", s)
    s = re.sub(r"[\s\u3000]+", "", s)
    return s.replace("《", "").replace("》", "")


class Corpus:
    def __init__(self, path: pathlib.Path = CORPUS_PATH):
        raw = json.loads(path.read_text(encoding="utf-8"))
        self.meta = raw["_meta"]
        self.articles: dict[str, dict[int, dict]] = {}
        self.aliases: dict[str, str] = {}
        self.repealed: dict[str, dict] = {}
        self.known_laws: set[str] = {norm(x) for x in raw.get("known_laws", [])}
        self.totals: dict[str, dict] = {
            norm(k): v for k, v in (raw.get("totals") or {}).items()}
        for law in raw["laws"]:
            name = law["law"]
            self.articles[name] = {a["article"]: a for a in law["articles"]}
            self.aliases[norm(name)] = name
            for al in law.get("aliases", []):
                self.aliases[norm(al)] = name

        for law in raw.get("repealed", []):
            # 只收真正废止的（repealed_on 不是 —）
            if law.get("repealed_on", "—") == "—":
                continue
            self.repealed[norm(law["law"])] = law
            for al in law.get("aliases", []):
                self.repealed[norm(al)] = law

    def resolve_law(self, name: str) -> tuple[str | None, str]:
        """返回 (标准名, 状态)。状态：valid / repealed / unknown。"""
        n = norm(name)
        if n in self.repealed:
            return self.repealed[n]["law"], "repealed"
        if n in self.aliases:
            return self.aliases[n], "valid"
        # 容错：去掉「中华人民共和国」前缀再试
        n2 = n.replace("中华人民共和国", "")
        if n2 in self.aliases:
            return self.aliases[n2], "valid"
        if n2 in self.repealed:
            return self.repealed[n2]["law"], "repealed"
        return None, "unknown"

    def article(self, law: str, no: int) -> dict | None:
        return self.articles.get(law, {}).get(no)

    def all_article_nos(self, law: str) -> list[int]:
        return sorted(self.articles.get(law, {}).keys())

    def max_article(self, law: str) -> int:
        nos = self.all_article_nos(law)
        return max(nos) if nos else 0

    def total_articles(self, law: str) -> int | None:
        """该法律共有多少条（现行版本）。未知返回 None。

        用途：区分「条号超出实际范围=不存在」与「在范围内但本地未收录=无法核验」。
        """
        t = self.totals.get(norm(law))
        return t.get("total") if t else None

    def term_coverage(self, law: str, no: int, answer: str) -> float:
        """答案文本覆盖了多少该条的关键要旨词——用于判断「条号对但内容跑偏」。"""
        art = self.article(law, no)
        if not art:
            return 0.0
        terms = art.get("key_terms") or []
        if not terms:
            return 0.0
        a = norm(answer)
        hit = sum(1 for t in terms if norm(t) in a)
        return hit / len(terms)

    def law_status(self, name: str) -> tuple[str | None, str]:
        """三态：repealed / indexed（有全文可核条号）/ listed（真法但无语料）/ unknown。"""
        law, status = self.resolve_law(name)
        if status == "repealed":
            return law, "repealed"
        if status == "valid":
            return law, "indexed"
        n = norm(name)
        if n in self.known_laws or n.replace("中华人民共和国", "") in self.known_laws:
            return name, "listed"
        return name, "unknown"


_CORPUS: Corpus | None = None


def get_corpus() -> Corpus:
    global _CORPUS
    if _CORPUS is None:
        _CORPUS = Corpus()
    return _CORPUS
