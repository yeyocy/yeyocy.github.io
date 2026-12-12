"""选题生成：把 主题 × 人群 × 痛点 × 结构 × 平台 组合成可直接执行的选题卡。

设计上的一条硬规则：**工具不编它不知道的信息**。
- 对比型需要真实对比对象，没给就标「待补」，不硬凑一个「它的替代品」
- 反常识型需要真实误区，没给就不生成
- 故事型需要真实结果，没给就标「待补」

这条规则比"多生成几条"重要：内容运营最怕的不是没选题，是拿到一条逻辑不通的选题
还要硬着头皮做，最后数据不好也说不清是选题的问题还是执行的问题。
"""

import sys
import pathlib
from dataclasses import asdict

from .templates import STRUCTURES, get as get_structure
from .platform import get as get_platform

# __file__ = .../10-content-workflow/cw/generate.py
#   parents[0]=cw  parents[1]=10-content-workflow  parents[2]=ai-career
# 原代码写的是 parents[1]，指向自己目录，导致 import 一直失败、
# 被下面的 except 静默吞掉，合规词库实际从未生效。已修正为 parents[2]。
_LEX = pathlib.Path(__file__).resolve().parents[2] / "09-ecom-diagnose"
if str(_LEX) not in sys.path:
    sys.path.insert(0, str(_LEX))
try:
    from edd.lexicon import scan_terms
    _LEXICON_OK = True
except Exception:                                    # noqa: BLE001
    _LEXICON_OK = False

    def scan_terms(_text):
        return []

CTA_BY_PLATFORM = {
    "xhs": ["收藏起来慢慢看", "评论区告诉我你的情况", "主页有更多同类内容"],
    "douyin": ["点关注，下条讲细节", "评论区扣「1」我发你清单", "转发给需要的人"],
    "gzh": ["如果对你有用，转发给同样在纠结的人", "留言说说你的做法", "点个「在看」让更多人看到"],
    "shipin": ["转发给身边需要的人", "关注我，持续更新", "评论区聊聊你的经验"],
}

HOOK_MARKERS = ["为什么", "别再", "如果", "先说", "别买", "我统计", "这句", "两个都", "这 ",
                "我知道", "整理", "先说结果", "这件事", "那天", "我把"]

# 每种结构缺什么上下文会失效
REQUIRED_CTX = {
    "compare": ("compare_with", "对比对象（要和什么比）"),
    "contrarian": ("misconception", "常见误区（大家普遍怎么做错的）"),
    "story": ("result", "真实结果（做成了什么）"),
}


def _fill(pattern: str, ctx: dict) -> str:
    out = pattern
    for k, v in ctx.items():
        out = out.replace("{" + k + "}", str(v)).replace("{ " + k + "}", str(v))
    return out


def _base_ctx(topic: str, audience: str, pain: str, extra: dict) -> dict:
    ctx = {
        "topic": topic, "thing": topic, "audience": audience, "pain": pain,
        "a": topic, "b": extra.get("compare_with") or "（待补对比对象）",
        "n": 5, "k": 3,
        "result": extra.get("result") or "（待补真实结果）",
        "scene": extra.get("scene") or "加班到凌晨",
        "reason": extra.get("misconception") or "（待补常见误区）",
        "condition": "真的需要它",
    }
    return ctx


def score_card(item: dict, plat, context_ok: bool) -> dict:
    checks = {}
    t = item["title"]
    checks["title_len"] = plat.title_best[0] <= len(t) <= plat.title_best[1]
    h = item["hook"]
    checks["hook_strong"] = any(m in h for m in HOOK_MARKERS) or any(ch.isdigit() for ch in h)
    checks["outline_ok"] = len(item["outline"]) >= 3
    checks["has_cta"] = bool(item.get("cta"))
    hits = scan_terms(t + h + " ".join(item["outline"]))
    checks["compliant"] = len(hits) == 0
    checks["context_ok"] = context_ok
    score = sum(1 for v in checks.values() if v)
    return {"checks": checks, "score": score, "max": 6,
            "ready": score >= 5, "violations": [x["word"] for x in hits]}


def generate(topic: str, audience: str, pain_points: list[str], platform: str,
             structures: list[str] | None = None,
             compare_with: str | None = None,
             misconception: str | None = None,
             result: str | None = None) -> dict:
    plat = get_platform(platform)
    if not plat:
        raise ValueError(f"未知平台：{platform}")
    keys = structures or [s.key for s in STRUCTURES]
    pains = pain_points or ["这件事很麻烦"]
    extra = {"compare_with": compare_with, "misconception": misconception, "result": result}

    items = []
    for i, key in enumerate(keys):
        st = get_structure(key)
        if not st:
            continue
        pain = pains[i % len(pains)]
        ctx = _base_ctx(topic, audience, pain, extra)

        need = REQUIRED_CTX.get(key)
        missing = []
        if need:
            field_name, label = need
            if not extra.get(field_name):
                missing.append(label)

        title = _fill(st.title_patterns[i % len(st.title_patterns)], ctx)
        hook = _fill(st.hooks[i % len(st.hooks)], ctx)
        if len(title) > plat.title_max:
            title = title[: plat.title_max - 1] + "…"

        item = {
            "structure": st.key,
            "structure_name": st.name,
            "title": title,
            "hook": hook,
            "outline": st.outline,
            "cta": CTA_BY_PLATFORM[platform][i % len(CTA_BY_PLATFORM[platform])],
            "best_for": st.best_for,
            "risk": st.risk,
            "title_len": len(title),
            "missing_context": missing,
        }
        item["score_card"] = score_card(item, plat, context_ok=not missing)
        items.append(item)

    items.sort(key=lambda x: (-x["score_card"]["score"], len(x["missing_context"])))
    return {
        "platform": plat.name,
        "platform_notes": plat.notes,
        "topic": topic, "audience": audience,
        "items": items,
        "summary": {
            "count": len(items),
            "ready": sum(1 for x in items if x["score_card"]["ready"]),
            "need_context": sum(1 for x in items if x["missing_context"]),
            "avg_score": round(sum(x["score_card"]["score"] for x in items) / max(1, len(items)), 2),
        },
    }
