"""工具层：Agent 的手。

每个工具都有明确的 name / 参数 / 返回值，并且**真的做事**：
检索的是 829 条真实法条，算的是 Decimal 精确金额，校验的是真实条文库。

工具不是给模型看的装饰。它们的粒度决定了 Agent 能做什么 ——
如果只有「分析案情」一个工具，Agent 就没法「先查法条再分析」，
也就没有多步推理可言。
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

ROOT = Path(os.environ.get("LEGAL_ROOT") or Path(__file__).resolve().parents[2])
for _p in (ROOT / "04-labor-calc", ROOT / "02-legal-eval"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from lc import calc                                        # noqa: E402
from lc.engine import analyze                              # noqa: E402
from lc.extract import get_extractor                       # noqa: E402
from lev.citation import (                                 # noqa: E402
    load_laws,
    load_statutes,
    validate_citations,
)

from .memory import CaseMemory, Observation                # noqa: E402

D04 = ROOT / "04-labor-calc" / "data"
D02 = ROOT / "02-legal-eval" / "data"


# ---------------------------------------------------------------- 法条索引


class StatuteIndex:
    """829 条法条全文的检索索引。"""

    def __init__(self) -> None:
        data = json.loads((D04 / "laws_full.json").read_text(encoding="utf-8"))
        self.articles: list[dict] = []
        for law in data["laws"]:
            for a in law["articles"]:
                self.articles.append({
                    "law": law["full_name"],
                    "short": law["full_name"].replace("中华人民共和国", ""),
                    "num": a["num"],
                    "label": a["label"],
                    "chapter": a["chapter"],
                    "text": a["text"],
                })
        self._tokens = [self._tok(f"{x['short']} {x['label']} {x['text']}") for x in self.articles]
        self._build_idf()

    @staticmethod
    def _tok(s: str) -> list[str]:
        import re

        out: list[str] = []
        for seg in re.findall(r"[\u4e00-\u9fff]+|[a-z0-9]+", s.lower()):
            if "\u4e00" <= seg[0] <= "\u9fff":
                out.extend(seg)
                out.extend(seg[i:i + 2] for i in range(len(seg) - 1))
            else:
                out.append(seg)
        return out

    def _build_idf(self) -> None:
        import math
        from collections import Counter

        df: Counter = Counter()
        for t in self._tokens:
            df.update(set(t))
        n = len(self._tokens)
        self.idf = {k: math.log(1 + (n - v + 0.5) / (v + 0.5)) for k, v in df.items()}
        self.avgdl = sum(len(t) for t in self._tokens) / max(1, n)

    def search(self, query: str, top_k: int = 3) -> list[dict]:
        from collections import Counter

        q = self._tok(query)
        scores: list[tuple[int, float]] = []
        k1, b = 1.5, 0.75
        for i, toks in enumerate(self._tokens):
            tf = Counter(toks)
            dl = len(toks)
            s = 0.0
            for term in q:
                f = tf.get(term)
                if not f:
                    continue
                s += self.idf.get(term, 0) * f * (k1 + 1) / (
                    f + k1 * (1 - b + b * dl / self.avgdl))
            if s > 0:
                scores.append((i, s))
        scores.sort(key=lambda x: -x[1])
        return [
            {**self.articles[i], "score": round(s, 2)}
            for i, s in scores[:top_k]
        ]

    def get(self, law_hint: str, num: int) -> dict | None:
        hint = law_hint.replace("中华人民共和国", "")
        for a in self.articles:
            if a["num"] == num and (hint in a["short"] or a["short"] in hint):
                return a
        return None


_INDEX: StatuteIndex | None = None


def index() -> StatuteIndex:
    global _INDEX
    if _INDEX is None:
        _INDEX = StatuteIndex()
    return _INDEX


_LAWS = load_laws(D02 / "laws.json")


def _load_full_corpus() -> list[dict]:
    """用 04 的 829 条法条全文当引用校验的语料。

    为什么不用 02 自带的 39 条：
        39 条只够校验「法律是否存在、条文号是否越界」，校验不了「引文对不对」。
        而且会给第 40 条这种真实条文报「未收录」——那是语料不够，不是引用错。
    """
    p = ROOT / "04-labor-calc" / "data" / "laws_full.json"
    if not p.exists():
        return load_statutes(D02 / "statutes.json")
    data = json.loads(p.read_text(encoding="utf-8"))
    out: list[dict] = []
    for law in data["laws"]:
        short = law["full_name"].replace("中华人民共和国", "")
        for a in law["articles"]:
            out.append({
                "law": short,
                "article": a["label"],
                "text": a["text"],
                "chapter": a.get("chapter", ""),
            })
    return out


_STATUTES = _load_full_corpus()


# ---------------------------------------------------------------- 工具定义


@dataclass
class ToolSpec:
    name: str
    title: str
    description: str
    params: dict[str, str]
    fn: Callable[..., dict]


@dataclass
class ToolContext:
    memory: CaseMemory
    answerer: Callable[[str], str | None]   # 向用户追问，返回答案（None 表示无法回答）


def _extract_facts(ctx: ToolContext, text: str = "") -> dict:
    """从原始描述里抽取结构化事实。"""
    src = text or ctx.memory.query
    ex = get_extractor("rule").extract(src)
    ctx.memory.update_facts(ex.facts)
    return {
        "extracted": ex.facts,
        "missing": ex.missing,
        "sources": ex.sources,
    }


def _ask_user(ctx: ToolContext, question: str, field: str = "") -> dict:
    """向用户追问缺失信息。同一字段只问一次。

    注意顺序：先问、后记录。因为 Web 模式下 answerer 可能抛 NeedAnswer 挂起，
    此时若已写入 asked_fields，恢复后就会被当成「已问过」而跳过，问题永远得不到回答。
    """
    if field and field in ctx.memory.asked_fields:
        return {"answer": None, "skipped": True, "reason": f"{field} 已经问过"}
    if question in ctx.memory.asked:
        return {"answer": None, "skipped": True, "reason": "已经问过，用户未提供"}

    answer = ctx.answerer(question)          # 可能抛 NeedAnswer

    ctx.memory.asked.append(question)
    if field:
        ctx.memory.asked_fields.append(field)

    if answer:
        if field:
            ctx.memory.update_facts({field: answer})
        return {"answer": answer, "field": field}
    return {"answer": None, "field": field, "reason": "用户未回答"}


def _analyze_claims(ctx: ToolContext) -> dict:
    """逐要件分析全部请求权。"""
    a = analyze(ctx.memory.facts)
    out = {}
    for c in a.claims:
        out[c.id] = {
            "name": c.name,
            "status": c.status,
            "amount": c.amount,
            "elements": [
                {"id": e.id, "name": e.name, "status": e.status, "burden": e.burden}
                for e in c.elements
            ],
        }
        if c.status == "成立" and c.amount:
            ctx.memory.amounts[c.id] = c.amount
    ctx.memory.claim_results = out
    return {
        "claims": out,
        "total": a.total,
        "gaps": [
            {"claim": g.claim, "element": g.element, "burden": g.burden}
            for g in a.gaps
        ],
    }


def _calc_claim(ctx: ToolContext, claim_id: str) -> dict:
    """单独复核某一项请求权的金额。"""
    a = analyze(ctx.memory.facts)
    c = next((x for x in a.claims if x.id == claim_id), None)
    if not c:
        return {"ok": False, "error": f"未知请求权 {claim_id}"}
    if claim_id not in ctx.memory.calc_checked:
        ctx.memory.calc_checked.append(claim_id)
    return {
        "ok": c.status == "成立",
        "claim": c.name,
        "status": c.status,
        "amount": c.amount,
        "formula": c.calc.get("formula", ""),
        "statute": c.calc.get("statute", ""),
    }


def _search_statute(ctx: ToolContext, query: str, top_k: int = 3) -> dict:
    """在 829 条法条全文中检索。"""
    hits = index().search(query, top_k=top_k)
    for h in hits:
        if not any(r["label"] == h["label"] for r in ctx.memory.statute_refs):
            ctx.memory.statute_refs.append(
                {"law": h["short"], "label": h["label"], "text": h["text"]}
            )
    return {
        "query": query,
        "count": len(hits),
        "hits": [
            {"law": h["short"], "label": h["label"], "text": h["text"][:120]}
            for h in hits
        ],
    }


def _get_statute(ctx: ToolContext, law: str, num: int) -> dict:
    """按法律名 + 条文号精确取原文。"""
    a = index().get(law, int(num))
    if not a:
        return {"ok": False, "error": f"未找到《{law}》第 {num} 条"}
    return {"ok": True, "law": a["short"], "label": a["label"], "text": a["text"]}


def _check_citations(ctx: ToolContext, text: str) -> dict:
    """校验一段文字里的法条引用是否真实、是否废止、条文号是否越界。"""
    cits = validate_citations(text, _LAWS, _STATUTES)
    issues = []
    for c in cits:
        for i in c.issues:
            issues.append({"code": i["code"], "severity": i["severity"], "title": i["title"]})
    ctx.memory.citation_issues = issues
    return {
        "citations": len(cits),
        "issues": issues,
        "high": sum(1 for i in issues if i["severity"] == "high"),
    }


def _write_report(ctx: ToolContext, body: str) -> dict:
    """落盘最终报告。"""
    ctx.memory.report = body
    return {"ok": True, "chars": len(body)}


# ---------------------------------------------------------------- 律师模式工具


def _ingest_materials(ctx: ToolContext, folder: str = "") -> dict:
    """读取并分类材料。只做「读 + 分类 + 汇总事实」，不做时间轴和矛盾检查。

    为什么拆开：如果 ingest 把什么都做完了，Agent 的后续步骤就永远是空的，
    轨迹上只剩一步 —— 那既看不出它在干什么，也没法单独重跑某一步。
    """
    from .materials import CaseFile, load_materials, merge_facts

    path = folder or "data/case_demo"
    p = Path(path) if Path(path).is_absolute() else ROOT / "05-legal-agent" / path
    mats = load_materials(p)
    cf = CaseFile(materials=mats)
    cf.facts = merge_facts(mats)
    ctx.memory.casefile = cf
    ctx.memory.update_facts(cf.facts)
    by_kind: dict[str, int] = {}
    for m in mats:
        by_kind[m.kind] = by_kind.get(m.kind, 0) + 1
    return {
        "count": len(mats),
        "materials": [{"name": m.name, "kind": m.kind, "chars": m.chars} for m in mats],
        "by_kind": by_kind,
    }


def _build_timeline(ctx: ToolContext) -> dict:
    """按日期排事件。"""
    from .materials import build_timeline

    cf = ctx.memory.casefile
    if cf is None:
        return {"ok": False, "error": "尚未读取材料"}
    cf.timeline = build_timeline(cf.materials)
    return {
        "count": len(cf.timeline),
        "events": [{"date": e.date, "desc": e.desc, "source": e.source} for e in cf.timeline],
    }


def _cross_check(ctx: ToolContext) -> dict:
    """交叉比对多份材料，找矛盾。"""
    from .materials import find_contradictions

    cf = ctx.memory.casefile
    if cf is None:
        return {"ok": False, "error": "尚未读取材料"}
    cf.contradictions = find_contradictions(cf.materials)
    return {
        "count": len(cf.contradictions),
        "contradictions": [
            {"field": c.field, "entries": c.entries, "note": c.note}
            for c in cf.contradictions
        ],
    }


def _write_casefile(ctx: ToolContext, body: str) -> dict:
    ctx.memory.report = body
    return {"ok": True, "chars": len(body)}


# ---------------------------------------------------------------- 跨项目工具（接 08）


def _docket(ctx: ToolContext, procedure: str = "劳动仲裁", file_date: str = "") -> dict:
    """调 08 的期限引擎，推算本案的法定期间。"""
    p08 = ROOT / "08-lawfirm"
    if str(p08) not in sys.path:
        sys.path.insert(0, str(p08))
    try:
        from datetime import date

        from firm.deadlines import compute
        from firm.models import Case as FirmCase
    except Exception as e:                                    # noqa: BLE001
        return {"ok": False, "error": f"期限引擎不可用：{e}"}

    f = ctx.memory.facts
    fd = file_date or f.get("立案日", "")
    simulated = not fd
    if simulated:
        # 还没立案：按「今天立案」推演一遍，告诉律师接下来会撞上哪些期限
        from datetime import date as _date
        fd = _date.today().isoformat()

    c = FirmCase(
        id="TMP", title="临时案件", procedure=procedure,
        file_date=fd,
        judgment_date=f.get("判决日", ""),
        hearing_date=f.get("开庭日", ""),
    )
    dls = compute(c)
    today = date.today()
    return {
        "ok": True,
        "simulated": simulated,
        "basis_date": fd,
        "count": len(dls),
        "deadlines": [
            {"name": d.name, "date": d.date.isoformat(),
             "days": d.days_left(today), "level": d.level(today),
             "basis": d.basis, "critical": d.critical}
            for d in dls
        ],
    }


def _draft(ctx: ToolContext, kind: str = "仲裁申请书") -> dict:
    """调 08 的文书引擎，用本案数据出稿。"""
    p08 = ROOT / "08-lawfirm"
    if str(p08) not in sys.path:
        sys.path.insert(0, str(p08))
    try:
        from firm import documents
        from firm.models import Case as FirmCase, Party
    except Exception as e:                                    # noqa: BLE001
        return {"ok": False, "error": f"文书引擎不可用：{e}"}

    f = ctx.memory.facts
    claims = [
        {"name": r["name"], "status": r["status"], "amount": r.get("amount", 0)}
        for r in ctx.memory.claim_results.values()
    ]
    c = FirmCase(
        id="TMP", title="劳动争议", procedure="劳动仲裁",
        amount=ctx.memory.total_amount(),
        client=Party("（申请人）", "申请人"),
        opposing=Party("（被申请人）", "被申请人"),
    )
    try:
        text = documents.generate(kind, c, claims=claims) if kind == "仲裁申请书" \
            else documents.generate(kind, c)
    except Exception as e:                                    # noqa: BLE001
        return {"ok": False, "error": str(e)}
    ctx.memory.drafts[kind] = text
    return {"ok": True, "kind": kind, "chars": len(text), "text": text}


TOOLS: list[ToolSpec] = [
    ToolSpec(
        "extract_facts", "抽取事实",
        "从用户的自然语言描述中抽取结构化事实（日期、工资、解除方式等）",
        {"text": "原始描述，留空则用案件原始输入"},
        _extract_facts,
    ),
    ToolSpec(
        "ask_user", "追问用户",
        "向用户追问缺失的关键信息。同一个问题只问一次",
        {"question": "要问的问题", "field": "对应的事实字段名"},
        _ask_user,
    ),
    ToolSpec(
        "analyze_claims", "要件分析",
        "基于当前事实，逐要件分析全部六类请求权，返回成立/不成立/待补证",
        {},
        _analyze_claims,
    ),
    ToolSpec(
        "calc_claim", "核算金额",
        "复核某一项请求权的金额与计算式",
        {"claim_id": "请求权 id，如 illegal_termination"},
        _calc_claim,
    ),
    ToolSpec(
        "search_statute", "检索法条",
        "在 829 条法条全文中检索相关条文",
        {"query": "检索词", "top_k": "返回条数，默认 3"},
        _search_statute,
    ),
    ToolSpec(
        "get_statute", "取条文原文",
        "按法律名与条文号精确取原文，用于核对引用",
        {"law": "法律简称，如 劳动合同法", "num": "条文号，如 47"},
        _get_statute,
    ),
    ToolSpec(
        "check_citations", "校验引用",
        "校验文本中的法条引用：是否存在、是否已废止、条文号是否越界",
        {"text": "待校验的文本"},
        _check_citations,
    ),
    ToolSpec(
        "write_report", "写入报告",
        "把最终报告写入案件记忆",
        {"body": "报告正文"},
        _write_report,
    ),
    # ---- 律师模式 ----
    ToolSpec(
        "ingest_materials", "读取并分类材料",
        "读取一个目录下的全部材料，逐份识别类型（合同/解除通知/工资条/聊天记录/考勤）",
        {"folder": "材料目录，默认 data/case_demo"},
        _ingest_materials,
    ),
    ToolSpec(
        "build_timeline", "构建事实时间轴",
        "把各份材料里带日期的事件抽出来，按时间排序",
        {},
        _build_timeline,
    ),
    ToolSpec(
        "cross_check", "交叉比对找矛盾",
        "同一事实在不同材料里说法不一致时标出来——这是律师最值钱的活",
        {},
        _cross_check,
    ),
    ToolSpec(
        "write_casefile", "生成案卷",
        "把材料目录、时间轴、矛盾、请求权分析汇总成一份案卷",
        {"body": "案卷正文"},
        _write_casefile,
    ),
    ToolSpec(
        "docket", "期限推算",
        "按程序类型推算法定期间（答辩期、举证期、上诉期、审限），带法条依据",
        {"procedure": "程序类型，如 劳动仲裁 / 民一", "file_date": "立案日 YYYY-MM-DD"},
        _docket,
    ),
    ToolSpec(
        "draft", "生成文书",
        "用本案数据生成文书：仲裁申请书 / 证据清单 / 案件摘要",
        {"kind": "文书类型"},
        _draft,
    ),
]

TOOL_MAP = {t.name: t for t in TOOLS}
