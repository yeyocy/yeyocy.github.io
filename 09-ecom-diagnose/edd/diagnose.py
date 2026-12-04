"""电商商品页诊断器：一次输入，三类输出（搜索 / 转化 / 合规）。

设计取舍：
1. 全部用可解释的规则，不依赖大模型 —— 运营要的是「这条改哪个字」，
   而不是一段看着像对的建议。
2. 合规部分只报有规范依据的问题，每个都带依据原文，可以直接给商家看。
3. **问题分两层**：
   - issues（high / mid）：明确该改的，会影响评分
   - suggestions（low）：锦上添花的优化项，不影响评分
   这个分层是刻意的 —— 如果所有检查项都算「问题」，输出会变成 40 条噪音，
   运营看一眼就关掉了。工具的可用性取决于它敢不敢少报。
"""

from dataclasses import dataclass, asdict
from .lexicon import (
    scan_terms, CATEGORY_KEYWORDS, CONVERSION_ELEMENTS
)

TITLE_LIMIT = {"淘宝": 30, "天猫": 30, "京东": 60, "拼多多": 60, "抖音": 30, "通用": 60}

FILLER_WORDS = ["爆款", "网红", "同款", "ins", "INS", "超值", "超划算", "hot", "热卖"]


@dataclass
class Issue:
    kind: str
    level: str
    title: str
    detail: str
    suggest: str
    evidence: str = ""

    def to_dict(self):
        return asdict(self)


def _hit_any(text: str, words: list[str]) -> list[str]:
    return [w for w in words if w in text]


# ── 搜索（SEO）────────────────────────────────────────────
def check_seo(title: str, detail: str, category: str) -> list[Issue]:
    issues: list[Issue] = []
    limit = TITLE_LIMIT.get(category, TITLE_LIMIT["通用"])
    n = len(title)

    if n < 12:
        issues.append(Issue("seo", "high", "标题过短",
                            f"当前 {n} 字，{category}类目上限约 {limit} 字。标题过短会丢掉属性词和场景词的搜索覆盖。",
                            f"补到 20-{limit} 字：类目词 + 属性词 + 场景词 + 卖点", title))
    elif n > limit:
        issues.append(Issue("seo", "mid", "标题超长",
                            f"当前 {n} 字，超过 {category} 上限 {limit} 字，后半段会被截断。",
                            "把最核心的搜索词前置，删掉重复修饰", title))

    kws = CATEGORY_KEYWORDS.get(category, CATEGORY_KEYWORDS["通用"])
    hit = _hit_any(title + detail, kws)
    if len(hit) / max(1, len(kws)) < 0.3:
        miss = [k for k in kws if k not in hit][:5]
        issues.append(Issue("seo", "mid", "类目搜索词覆盖不足",
                            f"命中 {len(hit)}/{len(kws)} 个类目高频词。用户搜「{'、'.join(miss[:3])}」时找不到你。",
                            f"在标题或详情首段自然加入：{'、'.join(miss)}",
                            f"已覆盖：{'、'.join(hit) or '无'}"))

    attr_words = ["规格", "尺寸", "材质", "颜色", "净含量", "型号", "适用", "容量", "重量", "成分"]
    attr_hit = _hit_any(title + detail, attr_words)
    if len(attr_hit) < 1:
        issues.append(Issue("seo", "mid", "缺少属性词",
                            "全文没有规格/材质/型号类属性词，长尾搜索基本覆盖不到。",
                            "补 2-3 个属性词，覆盖「XX 材质 大容量」这类长尾搜索", ""))

    words = [w for w in title.split() if w]
    dup = [w for w in set(words) if words.count(w) >= 3]
    if dup:
        issues.append(Issue("seo", "mid", "关键词堆砌",
                            f"「{'、'.join(dup)}」在标题中重复 3 次以上，会被判低质。",
                            "同一词最多出现 1-2 次，用同义词替换", "、".join(dup)))

    filler = _hit_any(title, FILLER_WORDS)
    if filler:
        issues.append(Issue("seo", "low", "无信息量修饰词占位",
                            f"「{'、'.join(filler)}」不带来搜索流量，白占字数。",
                            "删掉，换成属性词或场景词", "、".join(filler)))
    return issues


# ── 转化 ───────────────────────────────────────────────────
def check_conversion(title: str, selling_points: list[str], detail: str) -> list[Issue]:
    issues: list[Issue] = []
    text = title + " " + " ".join(selling_points) + " " + detail

    # 只把「价格锚点」「信任要素」定为硬问题；场景/规格/CTA 是优化项
    for key, label, level, suggest in [
        ("price_anchor", "价格锚点", "high", "补「到手价 / 券后价 / 划线价说明」，让用户 3 秒内知道便宜在哪"),
        ("trust", "信任要素", "high", "补销量、评价数、退货政策、质保、正品承诺中的至少 2 项"),
        ("scene", "使用场景", "low", "补 1-2 个具体场景（通勤/居家/送礼），把参数翻译成生活语言"),
        ("spec", "规格信息", "low", "补规格、材质、适用人群，减少售前咨询"),
        ("cta", "行动号召", "low", "补「领券」「加入购物车」等明确下一步"),
    ]:
        if not _hit_any(text, CONVERSION_ELEMENTS[key]):
            issues.append(Issue("conversion", level, f"缺少{label}",
                                f"全文没有出现{label}相关表述（{'、'.join(CONVERSION_ELEMENTS[key][:4])} 等）。",
                                suggest, ""))

    if len(selling_points) < 3:
        issues.append(Issue("conversion", "high", "卖点过少",
                            f"只有 {len(selling_points)} 条卖点，用户没有继续读的理由。",
                            "补到 3-5 条，按「痛点 → 方案 → 证据」排", ""))
    elif len(selling_points) > 6:
        issues.append(Issue("conversion", "mid", "卖点过多",
                            f"{len(selling_points)} 条卖点，用户记不住。",
                            "压到 5 条以内，最强的一条放第一", ""))

    if selling_points:
        first = selling_points[0]
        has_num = any(ch.isdigit() for ch in first)
        if not has_num and len(first) < 10:
            issues.append(Issue("conversion", "low", "首条卖点偏弱",
                                f"第一条是「{first}」，既没有数字也没有具体收益，撑不起首屏。",
                                "首条用「具体数字 + 结果」写法，例如「充一次用 30 天」", first))
    return issues


# ── 合规 ───────────────────────────────────────────────────
def check_compliance(title: str, selling_points: list[str], detail: str) -> list[Issue]:
    issues: list[Issue] = []
    text = "\n".join([title] + selling_points + [detail])
    hits = scan_terms(text)

    grouped: dict[str, list[dict]] = {}
    for h in hits:
        grouped.setdefault(h["word"], []).append(h)

    for word, hs in grouped.items():
        h0 = hs[0]
        cnt = len(hs)
        issues.append(Issue(
            "compliance", h0["level"],
            f"违规表述：「{word}」{f'（出现 {cnt} 次）' if cnt > 1 else ''}",
            f"依据：{h0['basis']}。原文片段：「{h0['context']}」",
            f"建议改为：{h0['suggest']}",
            h0["context"],
        ))
    return issues


def score_of(issues: list[Issue], base: int = 100) -> int:
    pen = {"high": 22, "mid": 10, "low": 4}
    s = base
    for it in issues:
        s -= pen.get(it.level, 6)
    return max(0, min(100, s))


def diagnose(title: str, selling_points: list[str], detail: str, category: str = "通用") -> dict:
    raw = (check_seo(title, detail, category)
           + check_conversion(title, selling_points, detail)
           + check_compliance(title, selling_points, detail))

    issues = [i for i in raw if i.level in ("high", "mid")]
    suggestions = [i for i in raw if i.level == "low"]

    s_seo = score_of([i for i in raw if i.kind == "seo"])
    s_cv = score_of([i for i in raw if i.kind == "conversion"])
    s_cp = score_of([i for i in raw if i.kind == "compliance"])
    total = round(s_seo * 0.3 + s_cv * 0.3 + s_cp * 0.4)

    order = {"high": 0, "mid": 1, "low": 2}
    issues.sort(key=lambda x: (order[x.level], x.kind))
    suggestions.sort(key=lambda x: x.kind)

    return {
        "score": {"seo": s_seo, "conversion": s_cv, "compliance": s_cp, "total": total},
        "issues": [i.to_dict() for i in issues],
        "suggestions": [i.to_dict() for i in suggestions],
        "counts": {
            "total": len(issues),
            "high": sum(1 for i in issues if i.level == "high"),
            "mid": sum(1 for i in issues if i.level == "mid"),
            "suggestions": len(suggestions),
        },
    }
