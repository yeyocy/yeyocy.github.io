"""法条解析：把 Markdown 全文拆成「条」级结构化数据。

数据来源：LawRefBook/Laws（1894 星，10955 个文件，持续更新）
不做任何改写，只做切分与编号归一 —— 法条原文一个字都不能动，
否则下游的引用校验和要件分析全部失真。
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

RAW = Path(__file__).resolve().parent.parent / "data" / "raw"
OUT = Path(__file__).resolve().parent.parent / "data" / "laws_full.json"

# 章标题：## 第一章 总则
_RE_CHAPTER = re.compile(r"^##\s*(第[一二三四五六七八九十百千零〇\d]+章)\s*(.*)$")
# 条标题：第四十七条 经济补偿按……
_RE_ARTICLE = re.compile(r"^(第[一二三四五六七八九十百千零〇\d]+条)\s*(.*)$")
# 编标题（民法典）
_RE_PART = re.compile(r"^##\s*(第[一二三四五六七八九十]+编)\s*(.*)$")

_CN = {"零": 0, "〇": 0, "一": 1, "二": 2, "三": 3, "四": 4,
       "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
_UNIT = {"十": 10, "百": 100, "千": 1000}


def cn2int(s: str) -> int | None:
    s = s.strip()
    if not s:
        return None
    if s.isdigit():
        return int(s)
    total = section = number = 0
    for ch in s:
        if ch in _CN:
            number = _CN[ch]
        elif ch in _UNIT:
            unit = _UNIT[ch]
            if number == 0:
                number = 1
            section += number * unit
            number = 0
        else:
            return None
    return total + section + number


def parse(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()

    full_name = ""
    chapter = ""
    articles: list[dict] = []
    cur: dict | None = None

    for raw_line in lines:
        line = raw_line.rstrip()
        stripped = line.strip()

        if not full_name and stripped.startswith("# "):
            full_name = stripped[2:].strip()
            continue

        if stripped.startswith("<!--") or stripped.startswith(">"):
            continue

        m_part = _RE_PART.match(stripped)
        if m_part:
            chapter = f"{m_part.group(1)} {m_part.group(2)}".strip()
            continue

        m_chap = _RE_CHAPTER.match(stripped)
        if m_chap:
            chapter = f"{m_chap.group(1)} {m_chap.group(2)}".strip()
            continue

        m_art = _RE_ARTICLE.match(stripped)
        if m_art:
            if cur:
                articles.append(cur)
            num = cn2int(m_art.group(1)[1:-1])
            cur = {
                "num": num,
                "label": m_art.group(1),
                "chapter": chapter,
                "text": m_art.group(2).strip(),
            }
            continue

        # 条文续行（多款）
        if cur is not None and stripped:
            cur["text"] += "\n" + stripped

    if cur:
        articles.append(cur)

    return {
        "law": path.stem,
        "full_name": full_name or path.stem,
        "source": "LawRefBook/Laws",
        "chapter_count": len({a["chapter"] for a in articles if a["chapter"]}),
        "article_count": len(articles),
        "articles": articles,
    }


def main() -> int:
    if not RAW.exists():
        print(f"[错误] 原始目录不存在：{RAW}", file=sys.stderr)
        return 1

    laws = []
    for p in sorted(RAW.glob("*.md")):
        law = parse(p)
        laws.append(law)
        print(f"{law['full_name']:<28} 章 {law['chapter_count']:>2}　条 {law['article_count']:>4}")

    OUT.write_text(
        json.dumps({"laws": laws}, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    total = sum(l["article_count"] for l in laws)
    print(f"\n合计 {len(laws)} 部法律 / {total} 条 → {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
