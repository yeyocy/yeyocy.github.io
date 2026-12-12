"""案情抽取：自然语言 → 结构化事实。

两级设计：

    规则抽取器（RuleExtractor）  零依赖、离线、今天就能跑。覆盖常见表述。
    模型抽取器（LLMExtractor）    OpenAI 兼容协议，配了 key 自动启用。

为什么要两级而不是直接用模型：
    1. 模型会漏、会编。规则抽取的结果是可复现的，能拿来做基线。
    2. 模型抽取的准确率必须有个参照 —— 「比规则版高多少」才是可讲的结论。
    3. 没 key 的环境（比如现在这台机器）项目仍然可用。

抽取结果带 sources：每个字段是从哪句话抽出来的。抽错了能追溯，
这比「模型给了个 JSON」有用得多。
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

# ---------------------------------------------------------------- 结果结构


@dataclass
class Extraction:
    facts: dict = field(default_factory=dict)
    sources: dict[str, str] = field(default_factory=dict)   # 字段 → 依据片段
    missing: list[str] = field(default_factory=list)
    extractor: str = "rule"

    def note(self, key: str, value, span: str) -> None:
        self.facts[key] = value
        self.sources[key] = span


# ---------------------------------------------------------------- 日期工具

_CN_NUM = {"零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4,
           "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
_CN_UNIT = {"十": 10, "百": 100, "千": 1000}


def _cn2int(s: str) -> int | None:
    s = (s or "").strip()
    if not s:
        return None
    if s.isdigit():
        return int(s)
    # 口语金额：「一万二」= 12000，「一万五」= 15000，「两万」= 20000
    if "万" in s:
        hi_s, _, lo_s = s.partition("万")
        hi = _cn2int(hi_s) if hi_s else 1
        if hi is None:
            return None
        if not lo_s:
            return hi * 10000
        lo = _cn2int(lo_s)
        if lo is None:
            return hi * 10000
        # 「一万二」的「二」是千位；「一万二千」的「二千」已自带单位
        return hi * 10000 + (lo * 1000 if lo < 10 else lo)
    total = section = number = 0
    for ch in s:
        if ch in _CN_NUM:
            number = _CN_NUM[ch]
        elif ch in _CN_UNIT:
            unit = _CN_UNIT[ch]
            if number == 0:
                number = 1
            section += number * unit
            number = 0
        else:
            return None
    return total + section + number


def sub_months(d: date, n: int) -> date:
    y, m = d.year, d.month - n
    while m <= 0:
        m += 12
        y -= 1
    day = min(d.day, [31, 29 if y % 4 == 0 else 28, 31, 30, 31, 30,
                      31, 31, 30, 31, 30, 31][m - 1])
    return date(y, m, day)


# ---------------------------------------------------------------- 规则抽取

_RE_FULL_DATE = re.compile(r"(\d{4})\s*[年\-/.]\s*(\d{1,2})\s*[月\-/.]\s*(\d{1,2})\s*日?")
_RE_YM = re.compile(r"(\d{4})\s*年\s*(\d{1,2})\s*月(?!\s*\d)")
# 工作年限：前面不能紧挨数字（否则「2023年」里的「3年」会被误认为年限）
_RE_DURATION = re.compile(
    r"(?<![\d])(?:干了?|工作了?|在职|做了?|待了?|上班)?\s*"
    r"(?<![\d])(\d{1,2}|[一二三四五六七八九十]{1,3})\s*年"
    r"(?:\s*(零|[一二三四五六七八九十]{1,2}|\d{1,2})\s*个?月)?"
)
_RE_WAGE = [
    re.compile(r"月薪\s*(\d+(?:\.\d+)?)\s*(万|k|K|元)?"),
    re.compile(r"月工资\s*(\d+(?:\.\d+)?)\s*(万|k|K|元)?"),
    re.compile(r"工资\s*(?:是|为)?\s*(\d+(?:\.\d+)?)\s*(万|k|K|元)?"),
    re.compile(r"(\d+(?:\.\d+)?)\s*(万|k|K)\s*(?:一个月|/月|每月)"),
]
# 中文数字金额：月薪八千 / 月工资一万二
_RE_WAGE_CN = re.compile(r"(?:月薪|月工资|工资)\s*([一二两三四五六七八九十百千万零]{1,6})\s*(?:块|元)?")
_RE_HOURS = [
    re.compile(r"加班\s*(?:大约|约|差不多|近|有)?\s*(\d+(?:\.\d+)?)\s*(?:个)?小时"),
    re.compile(r"(\d+(?:\.\d+)?)\s*(?:个)?小时\s*(?:的)?加班"),
]
_RE_RESTDAY = re.compile(r"(?:周末|休息日|双休日)\s*加班\s*(\d+)\s*天")
_RE_HOLIDAY = re.compile(r"(?:法定节假日|节假日|国庆|春节)\s*加班\s*(\d+)\s*天")
_RE_ANNUAL = re.compile(r"年休假?\s*(?:应休|有)\s*(\d+)\s*天")

_TERMINATION = [
    (r"协商(?:一致)?解除|双方协商|协商一致", "协商解除"),
    (r"(?:我|本人)?(?:主动)?辞职|自己(?:主动)?(?:辞职|离职)|个人原因(?:离职|辞职)", "劳动者主动辞职"),
    (r"被迫(?:离职|解除)|因[^，。；]{0,8}(?:未缴|没交|拖欠|不发|克扣)", "劳动者被迫解除"),
    (r"(?:劳动)?合同[^，。；]{0,18}(?:期满|到期)|不续签|合同终止", "合同期满终止"),
    (r"把(?:我|他|她)?(?:给)?(?:辞退|开除|解雇|炒)|把我辞了|"
     r"被[^，。；]{0,10}(?:辞退|开除|解雇|辞了|炒了|炒鱿鱼)|"
     r"(?:公司|单位|老板)[^，。；]{0,10}(?:辞退|开除|解雇)|"
     r"单方(?:解除|辞退)", "用人单位单方解除"),
]

_REASONS = [
    (r"严重(?:违反|违纪)", "严重违反规章制度"),
    (r"不能胜任", "不能胜任工作"),
    (r"经济性裁员|裁员", "经济性裁员"),
    (r"未(?:依法)?[^，。；]{0,4}(?:缴|交)(?:纳)?(?:社会)?(?:保险|社保)|"
     r"没[^，。；]{0,8}(?:缴|交)(?:纳)?(?:社保|社会保险)", "未依法缴纳社会保险费"),
    (r"医疗期", "医疗期满不能从事原工作"),
    (r"客观情况(?:发生)?重大变化", "客观情况发生重大变化"),
    (r"不符合录用条件", "试用期不符合录用条件"),
]

# 日期归属用的上下文关键词
_CTX_IN = ["入职", "进公司", "进的", "进入", "上岗", "报到", "开始上班", "第一天上班"]
_CTX_OUT = ["离职", "辞退", "开除", "解雇", "解除", "期满", "到期", "辞职",
            "辞了", "走的", "不续签", "被迫"]


def _to_yuan(num: str, unit: str | None) -> float:
    v = float(num)
    if unit in ("万",):
        v *= 10000
    elif unit in ("k", "K"):
        v *= 1000
    return v


class RuleExtractor:
    name = "rule"

    def extract(self, text: str) -> Extraction:
        ex = Extraction(extractor=self.name)
        t = text.replace("，", ",").replace("。", "。")

        # 日期：按上下文判断入职 / 离职
        # 关键观察：中文里「2023年3月1日入职」「2026年11月30日解除」——
        # 归属词几乎总在日期**之后**。所以先看后文（15 字），再看前文（10 字）。
        # 只看前后固定窗口会把相邻日期的归属词串进来，导致判反。
        found = []
        for m in _RE_FULL_DATE.finditer(t):
            d = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            after = t[m.end(): m.end() + 15]
            before = t[max(0, m.start() - 10): m.start()]
            if any(k in after for k in _CTX_IN):
                kind = "in"
            elif any(k in after for k in _CTX_OUT):
                kind = "out"
            elif any(k in before for k in _CTX_IN):
                kind = "in"
            elif any(k in before for k in _CTX_OUT):
                kind = "out"
            else:
                kind = "?"
            found.append((d, m.group(0), kind))

        in_d = next(((d, s) for d, s, k in found if k == "in"), None)
        out_d = next(((d, s) for d, s, k in found if k == "out"), None)

        # 未标注的日期按时间先后补齐
        unlabeled = sorted([(d, s) for d, s, k in found if k == "?"])
        if in_d is None and unlabeled:
            in_d = unlabeled.pop(0)
        if out_d is None and unlabeled:
            out_d = unlabeled.pop()

        if in_d:
            ex.note("入职日", in_d[0].isoformat(), in_d[1])
        if out_d:
            ex.note("离职日", out_d[0].isoformat(), out_d[1])

        # 工作年限
        m = _RE_DURATION.search(t)
        years = months = None
        if m:
            years = _cn2int(m.group(1))
            months = _cn2int(m.group(2)) if m.group(2) else 0
            if years is not None and years > 50:      # 显然不是年限，放弃
                years = months = None
        if years is not None and "入职日" not in ex.facts:
            end = ex.facts.get("离职日")
            end_d = date.fromisoformat(end) if end else date.today()
            total = min(years * 12 + (months or 0), 600)
            ex.note("入职日", sub_months(end_d, total).isoformat(), m.group(0))
            if "离职日" not in ex.facts:
                ex.note("离职日", end_d.isoformat(), "（按今日推算）")

        # 工资
        for pat in _RE_WAGE:
            mm = pat.search(t)
            if mm:
                ex.note("月工资", _to_yuan(mm.group(1), mm.group(2)), mm.group(0))
                break
        else:
            mm = _RE_WAGE_CN.search(t)
            if mm:
                v = _cn2int(mm.group(1))
                if v:
                    ex.note("月工资", v, mm.group(0))

        # 解除方式
        for pat, label in _TERMINATION:
            if re.search(pat, t):
                ex.note("解除方式", label, re.search(pat, t).group(0))
                break

        # 解除理由
        for pat, label in _REASONS:
            mm = re.search(pat, t)
            if mm:
                ex.note("解除理由", label, mm.group(0))
                break

        # 书面合同（允许「没给我签」「未与本人签订」这类插入成分）
        if re.search(r"(?:没|未|没有)[^，。；]{0,8}签(?:订)?(?:书面)?(?:劳动)?合同", t):
            ex.note("签书面合同", False, "未签合同")
        elif re.search(r"(?:签了|签订了|已签|签过|合同是签)", t):
            ex.note("签书面合同", True, "已签合同")

        # 社保
        if re.search(r"(?:没|未|没有)[^，。；]{0,8}(?:缴|交)(?:纳)?(?:社会)?(?:保险|社保)", t):
            ex.note("缴纳社保", False, "未缴社保")

        # 加班
        rest = _RE_RESTDAY.search(t)
        if rest:
            ex.note("加班_休息日小时", int(rest.group(1)) * 8, rest.group(0))
        hol = _RE_HOLIDAY.search(t)
        if hol:
            ex.note("加班_法定节假日小时", int(hol.group(1)) * 8, hol.group(0))
        for pat in _RE_HOURS:
            mm = pat.search(t)
            if mm:
                ex.note("加班_工作日小时", float(mm.group(1)), mm.group(0))
                break

        # 年休假
        ann = _RE_ANNUAL.search(t)
        if ann:
            ex.note("年休假_应休", int(ann.group(1)), ann.group(0))

        # 劳动关系（有工资或日期即推定）
        if "月工资" in ex.facts or "入职日" in ex.facts:
            ex.note("存在劳动关系", True, "（由工资/任职信息推定）")

        required = ["存在劳动关系", "入职日", "离职日", "月工资", "解除方式"]
        ex.missing = [k for k in required if k not in ex.facts]
        return ex


# ---------------------------------------------------------------- 模型抽取

SYSTEM = """你是劳动争议案情抽取器。从用户描述中抽取结构化事实，只输出 JSON。

字段定义：
- 存在劳动关系: true/false
- 入职日 / 离职日: "YYYY-MM-DD"
- 月工资: 数字（元）
- 解除方式: 只能是 "用人单位单方解除" / "协商解除" / "劳动者被迫解除" / "劳动者主动辞职" / "合同期满终止"
- 解除理由: 简短短语，如 "严重违反规章制度"、"未依法缴纳社会保险费"
- 签书面合同: true/false
- 缴纳社保: true/false
- 劳动者要求继续履行: true/false
- 加班_工作日小时 / 加班_休息日小时 / 加班_法定节假日小时: 数字
- 年休假_应休 / 年休假_已休: 整数

规则：
1. 只抽取原文明确提到的信息，没提到就不要输出该字段，绝不猜测。
2. 日期一律转成 YYYY-MM-DD。只给年限（如"干了3年"）时，以今天为离职日倒推入职日。
3. 工资单位统一为元，"1.2万" 输出 12000。
4. 输出必须是严格 JSON，不要 markdown 代码块。"""


class LLMExtractor:
    name = "llm"

    def __init__(self, base_url: str, model: str, api_key: str | None = None,
                 key_env: str = "DEEPSEEK_API_KEY"):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key or os.environ.get(key_env, "")

    def available(self) -> bool:
        return bool(self.api_key)

    def extract(self, text: str) -> Extraction:
        payload = json.dumps({
            "model": self.model,
            "messages": [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": text},
            ],
            "temperature": 0,
            "max_tokens": 2000,
        }).encode()
        req = urllib.request.Request(
            f"{self.base_url}/chat/completions", data=payload,
            headers={"Content-Type": "application/json",
                     "Authorization": f"Bearer {self.api_key}"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=60) as r:
            d = json.loads(r.read().decode())
        raw = d["choices"][0]["message"]["content"]
        facts = self._parse_json(raw)

        ex = Extraction(extractor=self.name)
        for k, v in facts.items():
            if isinstance(v, (dict, list)):
                continue
            ex.note(k, v, "（模型抽取）")
        required = ["存在劳动关系", "入职日", "离职日", "月工资", "解除方式"]
        ex.missing = [k for k in required if k not in ex.facts]
        return ex

    @staticmethod
    def _parse_json(raw: str) -> dict:
        """容忍模型返回的脏格式：代码块、截断、尾部废话。"""
        text = raw.strip()
        text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
        text = re.sub(r"\s*```\s*$", "", text)
        start = text.find("{")
        end = text.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise ValueError("模型返回里没有 JSON 对象")
        try:
            return json.loads(text[start:end + 1])
        except json.JSONDecodeError as e:
            raise ValueError(f"模型返回的 JSON 无法解析：{e}") from e


# ---------------------------------------------------------------- 选择器


def get_extractor(prefer: str = "auto") -> RuleExtractor | LLMExtractor:
    if prefer == "rule":
        return RuleExtractor()

    cfg_path = Path(__file__).resolve().parent.parent / "llm_endpoint.json"
    if cfg_path.exists():
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        llm = LLMExtractor(cfg["base_url"], cfg["model"], key_env=cfg.get("key_name", "DEEPSEEK_API_KEY"))
        if llm.available() and prefer in ("auto", "llm"):
            return llm

    if prefer == "llm":
        raise RuntimeError("未配置可用的大模型端点")
    return RuleExtractor()
