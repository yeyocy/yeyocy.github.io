"""材料处理：律师模式的核心。

普通人给一段话，律师给一堆材料。两者的差别不在「多少」，在**结构**：
    一段话 → 直接抽事实
    一堆材料 → 先分类，再逐份抽事件，再建时间轴，再交叉比对找矛盾

最后一步「找矛盾」是律师最值钱的活，也是单次大模型调用做不好的——
它必须把多份材料放在一起比。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

# ---------------------------------------------------------------- 材料类型

KIND_RULES: list[tuple[str, list[str], int]] = [
    ("解除通知", ["解除劳动合同", "辞退", "解除通知", "终止劳动合同", "离职证明"], 3),
    ("劳动合同", ["劳动合同", "甲方", "乙方", "用人单位", "本合同"], 2),
    ("工资条", ["工资", "应发", "实发", "代扣", "社保", "个税", "考勤扣款"], 3),
    ("考勤记录", ["考勤", "打卡", "出勤", "加班时长", "排班"], 3),
    ("聊天记录", ["微信", "聊天", "对方", "发送", "群消息", "钉钉"], 2),
    ("仲裁裁决", ["仲裁", "裁决", "申请人", "被申请人", "本委认为"], 3),
    ("规章制度", ["员工手册", "规章制度", "第.*条", "处罚", "警告"], 2),
    ("银行流水", ["转账", "流水", "入账", "摘要", "余额"], 2),
]

KIND_ORDER = [k for k, _, _ in KIND_RULES]


@dataclass
class Material:
    name: str
    text: str
    kind: str = "其他"
    score: int = 0

    @property
    def chars(self) -> int:
        return len(self.text)


@dataclass
class Event:
    date: str | None
    desc: str
    source: str

    def key(self) -> str:
        return f"{self.date or '????'}｜{self.desc[:24]}"


@dataclass
class Contradiction:
    field: str
    entries: list[tuple[str, str]]     # (值, 来源材料)
    note: str = ""


@dataclass
class CaseFile:
    materials: list[Material] = field(default_factory=list)
    timeline: list[Event] = field(default_factory=list)
    contradictions: list[Contradiction] = field(default_factory=list)
    facts: dict = field(default_factory=dict)

    def by_kind(self) -> dict[str, list[Material]]:
        out: dict[str, list[Material]] = {}
        for m in self.materials:
            out.setdefault(m.kind, []).append(m)
        return out


# ---------------------------------------------------------------- 分类

_RE_DATE = re.compile(r"(20\d{2})\s*[年\-/.]\s*(\d{1,2})\s*[月\-/.]\s*(\d{1,2})\s*日?")


def classify(text: str, name: str = "") -> tuple[str, int]:
    """按关键词命中次数打分，取最高。"""
    blob = (name + "\n" + text)[:4000]
    best, best_score = "其他", 0
    for kind, kws, weight in KIND_RULES:
        s = sum(weight for kw in kws if re.search(kw, blob))
        if s > best_score:
            best, best_score = kind, s
    return best, best_score


def load_materials(folder: Path | str) -> list[Material]:
    """读一个目录下的文本材料，逐份分类。"""
    folder = Path(folder)
    out: list[Material] = []
    for p in sorted(folder.glob("*.txt")):
        text = p.read_text(encoding="utf-8", errors="ignore")
        kind, score = classify(text, p.name)
        out.append(Material(name=p.name, text=text, kind=kind, score=score))
    return out


# ---------------------------------------------------------------- 事件抽取

_ACTION_WORDS = [
    "入职", "签订", "签合同", "解除", "辞退", "离职", "辞职", "开除",
    "通知", "警告", "停发", "拖欠", "欠发", "发放", "转账", "加班",
    "申请仲裁", "调解", "协商", "续签", "到期", "终止", "调岗", "降薪",
]


def extract_events(material: Material) -> list[Event]:
    """从材料里抽「日期 + 事件」。按句切，句里有日期且有关键动作才收。"""
    out: list[Event] = []
    for sent in re.split(r"[。；\n]+", material.text):
        sent = sent.strip()
        if not sent or len(sent) < 6:
            continue
        m = _RE_DATE.search(sent)
        if not m:
            continue
        d = f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
        if not any(w in sent for w in _ACTION_WORDS):
            continue
        desc = sent[:52] + ("…" if len(sent) > 52 else "")
        out.append(Event(date=d, desc=desc, source=material.name))
    return out


def build_timeline(materials: list[Material]) -> list[Event]:
    events: list[Event] = []
    seen: set[str] = set()
    for m in materials:
        for e in extract_events(m):
            k = e.key()
            if k in seen:
                continue
            seen.add(k)
            events.append(e)
    events.sort(key=lambda e: (e.date or "9999", e.source))
    return events


# ---------------------------------------------------------------- 矛盾检测

# 要交叉核对的字段：字段名 → 从文本里抓取的模式
_FIELD_PATTERNS: dict[str, str] = {
    "入职日期": r"(20\d{2})\s*[年\-/.]\s*(\d{1,2})\s*[月\-/.]\s*(\d{1,2})\s*日?\s*(?:入职|入职到岗|到岗)",
    "解除日期": r"(20\d{2})\s*[年\-/.]\s*(\d{1,2})\s*[月\-/.]\s*(\d{1,2})\s*日?\s*起?\s*(?:解除|辞退|离职|终止)",
    "月工资": r"(?:月工资|月薪|应发工资)\s*(?:为|是|：|:)?\s*(\d[\d,]*)\s*元",
    "解除理由": r"(?:解除理由|辞退理由|原因是|理由是)\s*[：:]\s*([^\n。；]{2,20})",
    # 解除性质：不同材料可能给出完全不同的定性（违纪 vs 协商），这是最要命的矛盾
    "解除性质": r"(协商解除|协商一致|严重违反[^\n。；]{0,6}规章制度|严重违纪|不能胜任|经济性裁员)",
}


def _norm(v: str) -> str:
    return re.sub(r"[\s,，]", "", v)


def find_contradictions(materials: list[Material]) -> list[Contradiction]:
    """同一字段在多份材料里取值不一致 → 矛盾。"""
    out: list[Contradiction] = []
    for field, pat in _FIELD_PATTERNS.items():
        found: list[tuple[str, str]] = []
        for m in materials:
            mm = re.search(pat, m.text)
            if not mm:
                continue
            if mm.lastindex and mm.lastindex >= 3:
                v = f"{mm.group(1)}-{int(mm.group(2)):02d}-{int(mm.group(3)):02d}"
            else:
                v = mm.group(1).strip()
            found.append((v, m.name))

        vals = {_norm(v) for v, _ in found}
        if len(vals) > 1:
            out.append(Contradiction(
                field=field, entries=found,
                note=f"「{field}」在不同材料中出现 {len(vals)} 种说法，需向当事人核实或要求对方举证。",
            ))
    return out


# ---------------------------------------------------------------- 事实汇总

def merge_facts(materials: list[Material], base: dict | None = None) -> dict:
    """从材料里汇总关键事实，供 04 的要件引擎使用。"""
    facts = dict(base or {})
    blob = "\n".join(m.text for m in materials)

    # 入职 / 离职
    m = re.search(r"(20\d{2})\s*[年\-/.]\s*(\d{1,2})\s*[月\-/.]\s*(\d{1,2})\s*日?\s*(?:入职|到岗)", blob)
    if m:
        facts.setdefault("入职日", f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}")
    m = re.search(r"(20\d{2})\s*[年\-/.]\s*(\d{1,2})\s*[月\-/.]\s*(\d{1,2})\s*日?\s*起?\s*(?:解除|辞退|离职|终止)", blob)
    if m:
        facts.setdefault("离职日", f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}")

    # 工资：优先用工资条上的「应发工资」，它比合同约定的数额更接近实际
    m = re.search(r"应发工资\s*[：:]?\s*(\d[\d,]*)\s*元", blob)
    if m:
        facts["月工资"] = float(m.group(1).replace(",", ""))
    else:
        m = re.search(r"(?:月工资|月薪)\s*(?:为|是|：|:)?\s*(\d[\d,]*)\s*元", blob)
        if m:
            facts.setdefault("月工资", float(m.group(1).replace(",", "")))

    # 解除方式与理由
    if re.search(r"解除劳动合同|辞退|开除", blob):
        facts.setdefault("解除方式", "用人单位单方解除")
    m = re.search(r"(?:解除理由|辞退理由|原因是|理由是)\s*[：:]\s*([^\n。；]{2,20})", blob)
    if m:
        facts.setdefault("解除理由", m.group(1).strip())

    # 书面合同 / 社保
    if re.search(r"(?:未|没|没有)\s*签(?:订)?(?:书面)?(?:劳动)?合同", blob):
        facts.setdefault("签书面合同", False)
    elif re.search(r"劳动合同书|签订了劳动合同", blob):
        facts.setdefault("签书面合同", True)
    if re.search(r"(?:未|没|没有)\s*(?:依法)?(?:缴|交)(?:纳)?(?:社保|社会保险)", blob):
        facts.setdefault("缴纳社保", False)

    # 加班：优先取「合计」那一行，避免只拿到某一个月的数字
    for line in blob.splitlines():
        if "合计" in line and "加班" in line:
            mm = re.search(r"工作日[^\n，,]{0,8}加班\s*(\d+)\s*小时", line)
            if mm:
                facts.setdefault("加班_工作日小时", int(mm.group(1)))
            mm = re.search(r"休息日加班\s*(\d+)\s*天", line)
            if mm:
                facts.setdefault("加班_休息日小时", int(mm.group(1)) * 8)
            mm = re.search(r"法定节假日加班\s*(\d+)\s*天", line)
            if mm:
                facts.setdefault("加班_法定节假日小时", int(mm.group(1)) * 8)
            break

    facts.setdefault("存在劳动关系", True)
    return facts


def build_casefile(folder: Path | str) -> CaseFile:
    mats = load_materials(folder)
    cf = CaseFile(materials=mats)
    cf.timeline = build_timeline(mats)
    cf.contradictions = find_contradictions(mats)
    cf.facts = merge_facts(mats)
    return cf
