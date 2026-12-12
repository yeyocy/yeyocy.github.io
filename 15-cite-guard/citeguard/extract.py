"""从模型回答里抽取法条引证。

支持四种写法：
  《民法典》第五百六十三条
  民法典第563条
  《民法典》第563条第2款第1项
  根据《劳动合同法》第八十二条

设计要点：优先匹配带书名号的，避免惰性量词把「依据民法典」整体吞进法名。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .corpus import cn2int

_CN = "零一二三四五六七八九十百千万0-9"

# ① 带书名号：书名号内即法名
_BRACKET_RE = re.compile(
    rf"《(?P<law>[^《》]{{2,40}})》\s*第\s*(?P<no>[{_CN}]+)\s*条"
    rf"(?:\s*第\s*(?P<para>[{_CN}]+)\s*款)?"
    rf"(?:\s*第\s*(?P<item>[{_CN}]+)\s*项)?"
)

# ② 不带书名号：法名必须以「法/法典/条例/规定/解释/细则/办法/通则」结尾
# 但中文里法名前面常跟着上下文（「人民法院应当以民法典第五百八十四条」），
# 所以要在白名单式限定：只取以这些后缀结尾、且长度合理的最长后缀片段。
_BARE_RE = re.compile(
    rf"(?P<law>[\u4e00-\u9fa5]{{2,20}}?(?:法典|法|条例|规定|解释|细则|办法|通则))"
    rf"\s*第\s*(?P<no>[{_CN}]+)\s*条"
    rf"(?:\s*第\s*(?P<para>[{_CN}]+)\s*款)?"
    rf"(?:\s*第\s*(?P<item>[{_CN}]+)\s*项)?"
)

# 括号或标点前的内容不是法名（避免把整句话吞进去）
_LAW_STOP = re.compile(r"[，。；：、（）()【】「」“”\s]")

# 裸法名最短长度：不能一刀切。
#   「民法典」3 字是合法法名；但「实施条例」「暂行规定」这类 4 字的
#   几乎必然是上下文被截断，需要更长的限定。
_SHORT_OK = ("民法典", "刑法", "劳动法", "广告法", "消法", "民诉法")
_MIN_BARE_LAW_LEN = 3

_VERB = re.compile(r"^(依据|根据|依照|按照|违反|适用|参照|参见|见|关于|对|在|可|应|需|并|或|及|则|即|以|人民法院|法院|应当|可以)+")

# 中文里法名前面常跟着动词短语（「人民法院应当以民法典」），需要从前缀里剥出来
_PREFIX_STRIP = re.compile(
    r"^(?:(?:人民法院|人民检察院|当事人|行为人|经营者|用人单位|劳动者)"
    r"(?:应当|可以|有权|必须|不得|需要)*(?:依据|根据|依照|按照|适用|参照|以|对|在|向|由)*)+"
)


@dataclass
class Citation:
    raw: str
    law_text: str
    article_no: int | None
    para: int | None = None
    item: int | None = None
    start: int = 0
    end: int = 0
    source: str = "bracket"   # bracket / bare

    def as_dict(self) -> dict:
        return {"raw": self.raw, "law": self.law_text, "article": self.article_no,
                "para": self.para, "item": self.item,
                "start": self.start, "end": self.end, "source": self.source}


@dataclass
class ExtractResult:
    citations: list[Citation] = field(default_factory=list)
    has_any_citation: bool = False
    has_bare_article: bool = False   # 只写「第563条」但没写法名
    dropped: list[str] = field(default_factory=list)


def _clean_law(raw: str) -> str:
    law = raw.strip()
    law = _PREFIX_STRIP.sub("", law) or law
    law = _VERB.sub("", law)
    return law.strip("《》 　")


def extract(answer: str) -> ExtractResult:
    res = ExtractResult()
    spans: list[tuple[int, int]] = []

    for m in _BRACKET_RE.finditer(answer):
        law = _clean_law(m.group("law"))
        if not law:
            continue
        res.citations.append(Citation(
            raw=m.group(0).strip(), law_text=law,
            article_no=cn2int(m.group("no")),
            para=cn2int(m.group("para")) if m.group("para") else None,
            item=cn2int(m.group("item")) if m.group("item") else None,
            start=m.start(), end=m.end(), source="bracket",
        ))
        spans.append((m.start(), m.end()))

    for m in _BARE_RE.finditer(answer):
        if any(s <= m.start() < e for s, e in spans):
            continue
        raw_law = m.group("law")
        # 在标点/括号处切开，只取最后一段
        parts = [p for p in _LAW_STOP.split(raw_law) if p]
        law = _clean_law(parts[-1]) if parts else ""
        if not law or len(law) < _MIN_BARE_LAW_LEN:
            res.dropped.append(m.group(0))
            continue
        # 后缀式的笼统名（实施条例/暂行办法）单独出现无法确定是哪部法
        if law not in _SHORT_OK and law.endswith(("条例", "规定", "办法", "细则")) and len(law) <= 5:
            res.dropped.append(m.group(0))
            continue
        res.citations.append(Citation(
            raw=m.group(0).strip(), law_text=law,
            article_no=cn2int(m.group("no")),
            para=cn2int(m.group("para")) if m.group("para") else None,
            item=cn2int(m.group("item")) if m.group("item") else None,
            start=m.start(), end=m.end(), source="bare",
        ))
        spans.append((m.start(), m.end()))

    res.citations.sort(key=lambda c: c.start)
    res.has_any_citation = bool(res.citations)

    for m in re.finditer(rf"第\s*[{_CN}]+\s*条", answer):
        if any(s <= m.start() < e for s, e in spans):
            continue
        res.has_bare_article = True
        break
    return res


def nearby_text(answer: str, cite: Citation, window: int = 60) -> str:
    """取引证前后各 window 字的上下文，用于判断内容是否对应。"""
    return answer[max(0, cite.start - window): min(len(answer), cite.end + window)]
