"""从大模型的回答里抽出「它主张了什么」。

要抽三样东西：
    1. 金额主张：哪个款项、多少钱
    2. 法条引用：引了哪些条
    3. 定性判断：有没有对时效、举证责任这类问题下结论

难点在于金额：
    「12000×3.5×2＝84000元」这句话里有两个数字，要取的是 84000。
    「二倍工资差额 132000 元，但通常已过时效」—— 它主张了金额，但自己又否定了。
    这两种情况必须区分，否则比对结果会误导人。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# 款项关键词 → 请求权 id（顺序重要：更具体的放前面）
PAYMENT_MAP: list[tuple[str, str]] = [
    (r"违法解除(?:劳动合同)?赔偿金|解除赔偿金|解除赔偿|违法解除.{0,6}赔偿|2N|二倍赔偿", "illegal_termination"),
    (r"二倍工资|双倍工资|二倍工资差额", "double_wage"),
    (r"加班费|加班工资", "overtime"),
    (r"未休年休假|年休假工资|年假工资|未休年假", "annual_leave"),
    (r"代通知金", "notice_pay"),
    (r"经济补偿(?:金)?", "severance"),
]

CLAIM_CN = {
    "illegal_termination": "违法解除赔偿金",
    "severance": "经济补偿",
    "double_wage": "未签合同二倍工资",
    "overtime": "加班费",
    "annual_leave": "未休年休假",
    "notice_pay": "代通知金",
}

# 表示「不主张 / 已过时效 / 不予计入」的措辞
# 注意：不包含「不另加」「不再另加」—— 那是在说另一个款项不要重复加，
# 不是在否定当前这笔金额
NEGATION = [
    "已过", "超过时效", "时效已过", "不计入", "一般不予支持", "难以获得支持",
    "不予计算", "不支持", "可能无法", "通常已过", "难以主张",
    "存在时效抗辩", "不建议主张",
]

_RE_AMOUNT = re.compile(r"([\d,]+(?:\.\d+)?)\s*(万)?\s*元")
_RE_TOTAL = re.compile(r"合计|总计|共计")
# 金额前出现这些词，说明它是「基数/单价」而不是「主张金额」
_BASE_MARK = ["基数", "标准为", "按", "÷", "×"]


@dataclass
class MoneyClaim:
    claim_id: str
    label: str
    amount: float
    raw: str
    segment: str
    negated: bool = False      # 模型自己说了「已过时效/不计入」
    note: str = ""


@dataclass
class AuditExtract:
    money: list[MoneyClaim] = field(default_factory=list)
    citations: list[str] = field(default_factory=list)
    has_time_limit_discussion: bool = False
    total_stated: float | None = None
    raw_segments: list[str] = field(default_factory=list)


def _to_amount(num: str, wan: str | None) -> float:
    v = float(num.replace(",", ""))
    return v * 10000 if wan else v


def _nearest_payment(text: str, pos: int, window: int = 130) -> tuple[str, int] | None:
    """在金额前面 window 字内找最近的款项关键词。

    为什么不用分段：模型常写成「解除赔偿：……；否则可主张违法解除赔偿；
    依第47条……＝84000元」。按「；」切分会把关键词和金额拆到两段里，
    抽取就失效。用滑动窗口才能把跨句的归属找回来。
    """
    lo = max(0, pos - window)
    seg = text[lo:pos]
    best: tuple[str, int] | None = None
    for pat, cid in PAYMENT_MAP:
        for m in re.finditer(pat, seg):
            d = len(seg) - m.end()          # 距金额的距离
            if best is None or d < best[1]:
                best = (cid, d)
    return best


def _is_base_amount(text: str, pos: int) -> bool:
    """判断这个金额是不是「基数/上限」而非主张金额。"""
    back = text[max(0, pos - 20):pos]
    return any(k in back for k in ("基数", "标准为", "上限", "封顶"))


def _is_operand(text: str, end: int) -> bool:
    """判断这个金额是不是算式里的中间量。

    两种形态都要处理：
        「12000×3.5」      —— 金额后面直接跟运算符
        「35,283元 × 12」  —— 金额带「元」但后面还接着运算
    中间量不是主张金额，必须排除，否则会把基数当成结论。
    """
    nxt = text[end:end + 6].lstrip()
    if nxt[:1] in _OPERAND_AFTER:
        return True
    # 跳过「元」再看
    if nxt.startswith("元"):
        rest = nxt[1:].lstrip()
        if rest[:1] in _OPERAND_AFTER:
            return True
    return False


def _negation_scope(text: str, pos: int) -> str:
    """否定词的作用域：从金额往前 100 字，往后到**下一个款项关键词**为止。

    为什么要有上界：模型常写成「加班费＝20689.66元。**未签合同二倍工资**：…
    但通常已过时效」。如果窗口固定取后 150 字，「已过时效」会被算到加班费头上，
    导致一个金额完全一致的项目被误判成「定性分歧」。
    """
    lo = max(0, pos - 100)
    fwd_end = min(len(text), pos + 220)
    for pat, _ in PAYMENT_MAP:
        m = re.search(pat, text[pos + 5: pos + 400])
        if m:
            fwd_end = min(fwd_end, pos + 5 + m.start())
    return text[lo:fwd_end]


_OPERAND_AFTER = "×÷＋－+-＝="   # 中文算式里的运算符；不要放 * 和 /，markdown 加粗是 **


def extract(answer: str) -> AuditExtract:
    out = AuditExtract()
    out.raw_segments = [s.strip() for s in re.split(r"[。\n]+", answer) if s.strip()]

    per_claim: dict[str, MoneyClaim] = {}

    for m in _RE_AMOUNT.finditer(answer):
        v = _to_amount(m.group(1), m.group(2))
        if v < 1000:
            continue
        pos = m.start()

        # 算式里的操作数（12000×3.5 里的 12000）不是主张金额，跳过
        if _is_operand(answer, m.end()):
            continue

        # 「基数/标准为」后面的是计算基数，不是主张金额
        if _is_base_amount(answer, pos):
            continue

        # 合计句 → 总数
        head = answer[max(0, pos - 12):pos]
        if _RE_TOTAL.search(head):
            if out.total_stated is None:
                out.total_stated = v
            continue

        hit = _nearest_payment(answer, pos)
        if not hit:
            continue
        cid, _dist = hit
        if cid in per_claim:          # 保留第一次出现（主结论）
            continue

        ctx = _negation_scope(answer, pos)
        per_claim[cid] = MoneyClaim(
            claim_id=cid, label=CLAIM_CN[cid], amount=v,
            raw=m.group(0),
            segment=answer[max(0, pos - 55): pos + 55].replace("\n", " "),
            negated=any(n in ctx for n in NEGATION),
        )

    out.money = list(per_claim.values())

    # 法条引用
    for m in re.finditer(r"《([^》]{2,20})》\s*第\s*([一二三四五六七八九十百千零〇\d]+)\s*条", answer):
        out.citations.append(f"《{m.group(1)}》第{m.group(2)}条")

    if re.search(r"时效|仲裁期间", answer):
        out.has_time_limit_discussion = True

    return out
