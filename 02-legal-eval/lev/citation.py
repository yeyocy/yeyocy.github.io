"""法条引用抽取与校验。

这是整个评测器最有法律专业含量的一块。大模型在法律场景最常见的四类引用错误：

    1. 编造条文号      —— 引用《民法典》第 1523 条，但民法典只有 1260 条
    2. 引用已废止法律  —— 引用《合同法》第 107 条（2021-01-01 已被民法典替代）
    3. 张冠李戴        —— 法律名对、条文号对，但内容讲的是别的事
    4. 只说法条不说条号 —— 「根据相关法律规定」，无法核验

前两类可以用规则 100% 确定性检出，这正是规则引擎该干的活；
第三类需要语义判断，留给大模型。分层是刻意的。
"""

from __future__ import annotations

import difflib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

# ---------------------------------------------------------------- 中文数字

_CN_DIGITS = {"零": 0, "〇": 0, "一": 1, "二": 2, "三": 3, "四": 4,
              "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
_CN_UNITS = {"十": 10, "百": 100, "千": 1000}
_NUM_CHARS = "零〇一二三四五六七八九十百千"


def cn2int(s: str) -> int | None:
    """中文数字 → 整数。「五百八十五」→585，「一百零一」→101，「二十」→20。"""
    s = s.strip()
    if not s:
        return None
    if s.isdigit():
        return int(s)

    total = 0      # 已结算的「千」以上部分
    section = 0    # 当前段
    number = 0     # 当前数字
    for ch in s:
        if ch in _CN_DIGITS:
            number = _CN_DIGITS[ch]
        elif ch in _CN_UNITS:
            unit = _CN_UNITS[ch]
            if number == 0:
                number = 1          # 「十五」= 15
            section += number * unit
            number = 0
        else:
            return None
    return total + section + number


# ---------------------------------------------------------------- 抽取

# 《XX法》第X条
_RE_FULL = re.compile(
    rf"《([^》]{{2,30}})》\s*第\s*([{_NUM_CHARS}\d]{{1,10}})\s*条"
)
# 裸的「第X条」（无法律名）
_RE_BARE = re.compile(rf"第\s*([{_NUM_CHARS}\d]{{1,10}})\s*条")
# 引号内的原文（用于比对是否曲解）
_RE_QUOTE = re.compile(r"[“\"「『]([^”\"」』]{10,200})[”\"」』]")


@dataclass
class Citation:
    raw: str                    # 原文片段
    law_raw: str | None         # 《》里的法律名（可能为 None）
    law_id: str | None          # 匹配到的 laws.json id
    law_status: str             # effective / repealed / unknown / unspecified
    article_num: int | None     # 条文号
    article_in_range: bool | None
    in_corpus: bool             # 是否在法条原文库里
    position: int               # 在回答中的字符位置

    issues: list[dict] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not any(i["severity"] == "high" for i in self.issues)


# ---------------------------------------------------------------- 数据装载


def load_laws(path: Path | str) -> list[dict]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return data["laws"] if isinstance(data, dict) else data


def load_statutes(path: Path | str) -> list[dict]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def build_law_index(laws: list[dict]) -> dict[str, dict]:
    """法律名 → 元数据。同时索引全称和简称，去掉「中华人民共和国」前缀。"""
    idx: dict[str, dict] = {}
    for law in laws:
        for key in (law["name"], law["short"]):
            idx[key] = law
            idx[key.replace("中华人民共和国", "")] = law
    return idx


def build_statute_index(statutes: list[dict]) -> dict[tuple[str, int], dict]:
    """(法律简称, 条文号) → 条文原文。"""
    idx: dict[tuple[str, int], dict] = {}
    for s in statutes:
        m = re.search(r"第([一二三四五六七八九十百千零〇\d]+)条", s["article"])
        if not m:
            continue
        n = cn2int(m.group(1))
        if n is not None:
            idx[(s["law"], n)] = s
    return idx


# ---------------------------------------------------------------- 校验


def extract_citations(text: str) -> list[tuple[str | None, int | None, int, str]]:
    """抽出所有引用，返回 [(law_raw, article_num, position, raw)]。"""
    out: list[tuple[str | None, int | None, int, str]] = []
    taken: list[tuple[int, int]] = []

    for m in _RE_FULL.finditer(text):
        num = cn2int(m.group(2))
        out.append((m.group(1), num, m.start(), m.group(0)))
        taken.append((m.start(), m.end()))

    # 裸引用：排除已被完整引用覆盖的区间
    for m in _RE_BARE.finditer(text):
        if any(a <= m.start() < b for a, b in taken):
            continue
        num = cn2int(m.group(1))
        out.append((None, num, m.start(), m.group(0)))

    out.sort(key=lambda x: x[2])
    return out


_RE_LAWNAME = re.compile(r"《([^》]{2,30})》")


def _infer_law(text: str, pos: int, law_idx: dict[str, dict]) -> dict | None:
    """裸引用时，从引用位置往前 80 字内找最近一次出现的法律名。"""
    window = text[max(0, pos - 80) : pos]
    for name in reversed(_RE_LAWNAME.findall(window)):
        law = law_idx.get(name) or law_idx.get(name.replace("中华人民共和国", ""))
        if law:
            return law
    return None


def validate_citations(
    text: str,
    laws: list[dict],
    statutes: list[dict],
) -> list[Citation]:
    law_idx = build_law_index(laws)
    statute_idx = build_statute_index(statutes)
    results: list[Citation] = []

    for law_raw, num, pos, raw in extract_citations(text):
        cit = Citation(
            raw=raw,
            law_raw=law_raw,
            law_id=None,
            law_status="unspecified",
            article_num=num,
            article_in_range=None,
            in_corpus=False,
            position=pos,
        )

        if law_raw:
            law = law_idx.get(law_raw) or law_idx.get(law_raw.replace("中华人民共和国", ""))
            if law is None:
                cit.law_status = "unknown"
                cit.issues.append({
                    "code": "LAW_UNKNOWN",
                    "severity": "medium",
                    "title": "未能核实的法律名称",
                    "detail": f"「{law_raw}」不在已收录的法律库中，无法确认该法是否存在或名称是否准确。",
                })
            else:
                cit.law_id = law["id"]
                cit.law_status = law["status"]
                if law["status"] == "repealed":
                    cit.issues.append({
                        "code": "LAW_REPEALED",
                        "severity": "high",
                        "title": "引用已废止法律",
                        "detail": (
                            f"《{law['short']}》已于 {law.get('repealed_on', '')} 被"
                            f"《{law.get('repealed_by', '')}》替代，现行有效的条文应改引后者。"
                        ),
                    })
                if num is not None and num > law["articles"]:
                    cit.article_in_range = False
                    cit.issues.append({
                        "code": "ARTICLE_OUT_OF_RANGE",
                        "severity": "high",
                        "title": "条文号超出该法条文总数",
                        "detail": (
                            f"《{law['short']}》共 {law['articles']} 条，"
                            f"不存在第 {num} 条，疑似编造。"
                        ),
                    })
                elif num is not None:
                    cit.article_in_range = True
        else:
            # 裸引用：尝试从上下文 80 字内推断法律名
            inferred = _infer_law(text, pos, law_idx)
            if inferred:
                cit.law_raw = inferred["short"]
                cit.law_id = inferred["id"]
                cit.law_status = inferred["status"]
                cit.issues.append({
                    "code": "LAW_INFERRED",
                    "severity": "info",
                    "title": "未写明法律名称，已按上下文推断",
                    "detail": f"「{raw}」前文出现过《{inferred['short']}》，据此归属；"
                              "建议在正式文书中显式写明法律名称。",
                })
                if inferred["status"] == "repealed":
                    cit.issues.append({
                        "code": "LAW_REPEALED",
                        "severity": "high",
                        "title": "引用已废止法律",
                        "detail": f"《{inferred['short']}》已被《{inferred.get('repealed_by','')}》替代。",
                    })
                elif num is not None and num > inferred["articles"]:
                    cit.article_in_range = False
                    cit.issues.append({
                        "code": "ARTICLE_OUT_OF_RANGE",
                        "severity": "high",
                        "title": "条文号超出该法条文总数",
                        "detail": f"《{inferred['short']}》共 {inferred['articles']} 条，不存在第 {num} 条。",
                    })
                elif num is not None:
                    cit.article_in_range = True
            else:
                cit.issues.append({
                    "code": "LAW_UNSPECIFIED",
                    "severity": "low",
                    "title": "引用了条文号但未指明法律",
                    "detail": f"「{raw}」未写明出自哪部法律，且上下文无法律名可推断。",
                })

        # 是否在原文库中（已废止法律跳过：法条原文已随废止失效，再比对没有意义）
        if cit.law_id and num is not None and cit.law_status != "repealed":
            law = next((x for x in laws if x["id"] == cit.law_id), None)
            if law:
                key = (law["short"], num)
                hit = statute_idx.get(key)
                if hit:
                    cit.in_corpus = True
                    cit.issues.extend(_check_quoted_text(text, pos, hit))
                elif cit.article_in_range:
                    cit.issues.append({
                        "code": "ARTICLE_NOT_IN_CORPUS",
                        "severity": "low",
                        "title": "条文存在但未收录原文",
                        "detail": (
                            f"《{law['short']}》第 {num} 条在条文数范围内，"
                            "但本地法条库未收录该条原文，建议人工复核引用内容是否准确。"
                        ),
                    })

        results.append(cit)

    return results


def _check_quoted_text(text: str, pos: int, statute: dict) -> list[dict]:
    """引用之后若紧跟引号原文，与库中条文比对相似度，检测曲解。

    只检查引用之后 200 字内的引号内容，且要求长度 ≥20 字：
    法律条文引用通常很长，而「九成新」「录用条件」这类短引号是普通强调，
    拿它们去比对条文会产生大量误报 —— 评测工具宁可漏报，不可误报。
    """
    window = text[pos : pos + 200]
    m = _RE_QUOTE.search(window)
    if not m:
        return []
    quoted = re.sub(r"\s+", "", m.group(1))
    if len(quoted) < 20:
        return []

    actual = re.sub(r"\s+", "", statute["text"])
    ratio = difflib.SequenceMatcher(None, quoted, actual).ratio()

    # 相似度极低说明这段引号根本不是在引这条法条，跳过，不算错误
    if ratio < 0.35:
        return []
    if ratio >= 0.55:
        return []
    return [{
        "code": "QUOTE_MISMATCH",
        "severity": "high",
        "title": "引文与条文原文差异较大",
        "detail": (
            f"引号内的表述与《{statute['law']}》{statute['article']}原文相似度仅 "
            f"{ratio:.0%}，可能构成对条文的曲解或改写。"
        ),
    }]


def summarize(citations: list[Citation]) -> dict:
    """引用维度的汇总统计。"""
    total = len(citations)
    high = sum(1 for c in citations if any(i["severity"] == "high" for i in c.issues))
    medium = sum(1 for c in citations if any(i["severity"] == "medium" for i in c.issues))
    verified = sum(1 for c in citations if c.in_corpus and c.ok)

    return {
        "total": total,
        "verified": verified,
        "high_issues": high,
        "medium_issues": medium,
        "has_citation": total > 0,
    }
