# -*- coding: utf-8 -*-
"""PolicyWar · 三层检测引擎（L0 归一化 → L1 规则+豁免 → L2 语义打分）。

设计约束（决定了实现形态，不是为了好看）：

1. **每个字符都要能追回原文位置**。前端要做「归因高亮」，就必须知道归一化文本
   里的第 12 个字对应原文第 15–17 个字。所以 L0 不是 ``text.replace(...)``，
   而是逐字符搬运并维护 ``spans``。归一化越狠，位置映射越容易断，这里用
   ``(norm_index → [orig_start, orig_end))`` 一一对应表把它钉死。

2. **豁免是数据，不是 if 分支**。规则的上下文豁免写成 ``ex`` 声明（见 lexicon），
   引擎只提供 5 种判定原语。这样 JS 端只移植判定原语，不移植判断逻辑，
   两端不可能因为「多个 else」而走岔。

3. **反对「打分即玄学」**。L2 的每一项加分都能被单独打印出来（``explain()``），
   前端把 0.79 分拆成「规则 0.64 + 组合密度 0.14 + 规避痕迹 0.16 − 资质核验 0.26」。
"""

from __future__ import annotations

import re
import unicodedata

from . import lexicon as LX

CJK = "\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff"
_CJK_RE = re.compile("[" + CJK + "]")
_JOINER_SET = set(LX.L0_JOINERS)
_PLUS_SET = set(LX.L0_PLUS)


# ---------------------------------------------------------------------------
# L0 · 归一化抗干扰层
# ---------------------------------------------------------------------------
def _is_dropped(ch: str) -> bool:
    """零宽字符、组合符、表情符号、异体选择符 —— 全部视为「不承载语义的噪声」。"""
    if ch in "\u200b\u200c\u200d\u200e\u200f\u2060\ufeff\u00ad":
        return True
    cat = unicodedata.category(ch)
    # Cf 格式字符 / Mn、Me 组合符 / So、Sk 符号（表情、加号、箭头都在这里）
    return cat in ("Cf", "Mn", "Me", "So", "Sk") or ch == "\u0338"


def _neighbor_cjk(chars, idx):
    """返回 (前一个非噪声字符是否 CJK, 后一个非噪声字符是否 CJK)。"""
    prev_cjk = next_cjk = False
    for j in range(idx - 1, -1, -1):
        if chars[j] in _JOINER_SET or _is_dropped(chars[j]):
            continue
        prev_cjk = bool(_CJK_RE.match(chars[j]))
        break
    for j in range(idx + 1, len(chars)):
        if chars[j] in _JOINER_SET or _is_dropped(chars[j]):
            continue
        next_cjk = bool(_CJK_RE.match(chars[j]))
        break
    return prev_cjk, next_cjk


def slice_u16(text: str, start: int, end: int) -> str:
    """按 UTF-16 偏移切片。

    为什么不用 ``text[start:end]``：JS 字符串是 UTF-16 的，Python 是码点的。
    一个表情符号在 Python 里占 1 位、在 JS 里占 2 位。前端拿这个偏移去
    ``String.prototype.slice`` 打高亮，如果后端给的是码点偏移，凡是文本里
    出现过 emoji 的地方，高亮就会整体偏一位 —— 这正是跨语言沙盒最容易翻的坑。
    所以统一用 UTF-16 偏移作为「原文坐标」，Python 侧切片时再换回来。
    """
    if start <= 0 and end >= len(text):
        return text[:end]
    out, pos = [], 0
    for ch in text:
        w = 2 if ord(ch) > 0xFFFF else 1
        if pos >= start and pos + w <= end:
            out.append(ch)
        pos += w
    return "".join(out)


def normalize(raw: str) -> dict:
    """L0：把「看起来不像风险词的风险词」还原成规范文本。

    返回::

        {"text": 归一化文本,
         "spans": [[orig_start, orig_end), ...],   # 与 text 等长
         "ops":   [{"kind","from","to","at"}],     # 变了什么，用于「规避痕迹」归因
         "obfuscated": bool}

    处理顺序有讲究，顺序错了会互相破坏：

        NFKC（全半角/圈号） → 加号代字 → 去噪声（零宽/表情/组合符）
        → 去词间干扰符 → 变体词表替换（长者优先）

    ``去词间干扰符`` 只在干扰符至少一侧是汉字时生效，否则 ``GB 4806.11``、
    ``3.5 折`` 这类带空格的正常表述会被粘坏。
    """
    raw = raw or ""
    chars: list[str] = []
    spans: list[list[int]] = []
    ops: list[dict] = []
    noise_inside_cjk = 0
    last_cjk = False
    off = 0

    for i, ch in enumerate(raw):
        width = 2 if ord(ch) > 0xFFFF else 1
        start = off
        off += width
        # --- NFKC：Ａ→A、１→1、①→1、㈠→(一)、：→: ---
        pieces = unicodedata.normalize("NFKC", ch)
        for c2 in pieces:
            if c2 in LX.L0_DIGIT_MAP:
                c2 = LX.L0_DIGIT_MAP[c2]
            # --- 加号代字：➕v / ＋vx / +V 都是「加微信」 ---
            if c2 in _PLUS_SET:
                k = i + 1
                while k < len(raw) and (raw[k] in _JOINER_SET or _is_dropped(raw[k])):
                    k += 1
                if k < len(raw) and raw[k] in "vVqQ":
                    c2 = "加"
            if _is_dropped(c2):
                # 噪声夹在两个汉字之间 = 刻意拆词，计一次「规避痕迹」
                nxt = None
                for j in range(i + 1, len(raw)):
                    if raw[j] in _JOINER_SET or _is_dropped(raw[j]):
                        continue
                    nxt = raw[j]
                    break
                if last_cjk and nxt is not None and _CJK_RE.match(nxt):
                    noise_inside_cjk += 1
                continue
            chars.append(c2)
            spans.append([start, off])
            last_cjk = bool(_CJK_RE.match(c2))

    # --- 去词间干扰符（仅当一侧是汉字；「最·强」「微 信」「第 1」） ---
    kept_c: list[str] = []
    kept_s: list[list[int]] = []
    joiner_inside_cjk = 0
    for idx, c in enumerate(chars):
        if c in _JOINER_SET:
            prev_cjk, next_cjk = _neighbor_cjk(chars, idx)
            if prev_cjk or next_cjk:
                if prev_cjk and next_cjk:
                    joiner_inside_cjk += 1
                continue
        kept_c.append(c)
        kept_s.append(spans[idx])

    text = "".join(kept_c)

    # --- 变体词表替换：长者优先，一次扫描不回头 ---
    table = sorted(LX.L0_VARIANTS, key=lambda kv: -len(kv[0]))
    out_c: list[str] = []
    out_s: list[list[int]] = []
    i = 0
    low = text.lower()
    while i < len(text):
        hit = None
        for src, dst in table:
            if not src:
                continue
            if text.startswith(src, i) or (src.isascii() and low.startswith(src.lower(), i)):
                hit = (src, dst)
                break
        if hit:
            src, dst = hit
            span = [kept_s[i][0], kept_s[i + len(src) - 1][1]]
            for dc in dst:
                out_c.append(dc)
                out_s.append(list(span))
            ops.append({"kind": "变体替换", "from": text[i:i + len(src)], "to": dst, "at": len(out_c) - len(dst)})
            i += len(src)
        else:
            out_c.append(text[i])
            out_s.append(kept_s[i])
            i += 1

    norm = "".join(out_c)
    if noise_inside_cjk:
        ops.append({"kind": "表情/零宽夹字", "from": "", "to": "", "at": 0, "count": noise_inside_cjk})
    if joiner_inside_cjk:
        ops.append({"kind": "插符拆词", "from": "", "to": "", "at": 0, "count": joiner_inside_cjk})

    return {
        "text": norm,
        "spans": out_s,
        "ops": ops,
        "obfuscated": bool(ops),
        "noise_inside_cjk": noise_inside_cjk,
        "joiner_inside_cjk": joiner_inside_cjk,
    }


def to_original(norm_res: dict, start: int, end: int) -> list[int]:
    """归一化坐标 → 原文坐标（含被吃掉的噪声字符，高亮才不会断成几截）。"""
    spans = norm_res["spans"]
    if not spans:
        return [0, 0]
    start = max(0, min(start, len(spans) - 1))
    end = max(start + 1, min(end, len(spans)))
    return [spans[start][0], spans[end - 1][1]]


# ---------------------------------------------------------------------------
# L1 · 规则 + 上下文豁免
# ---------------------------------------------------------------------------
def _tail(text: str, pos: int, width: int = 8) -> str:
    """取命中点之后的文本片段，顺手剥掉残留的干扰符。"""
    seg = text[pos:pos + width]
    return "".join(ch for ch in seg if ch not in _JOINER_SET)


def _head(text: str, pos: int, width: int = 6) -> str:
    seg = text[max(0, pos - width):pos]
    return "".join(ch for ch in seg if ch not in _JOINER_SET)


def _check_exempt(rule: dict, norm: str, m, soft_exempt: bool) -> dict | None:
    """逐条检查规则的上下文豁免声明；命中则返回豁免理由。"""
    for ex in rule.get("ex", []):
        if ex.get("soft") and not soft_exempt:
            continue
        tail = _tail(norm, m.end())
        head = _head(norm, m.start())
        if "suffix" in ex and any(tail.startswith(w) for w in ex["suffix"]):
            return {"reason": ex.get("reason", "后接时序/批次词"), "kind": "suffix"}
        if "prefix" in ex and any(head.endswith(w) for w in ex["prefix"]):
            return {"reason": ex.get("reason", "否定式表述"), "kind": "prefix"}
        if "suffix_re" in ex:
            # 去掉干扰符后做一次前缀匹配，避免「最 佳 赏味期」躲过豁免
            if re.match(ex["suffix_re"], tail):
                return {"reason": ex.get("reason", "后接限定语"), "kind": "suffix_re"}
        win = ex.get("window")
        if win:
            radius = int(win.get("radius", 14))
            lo = max(0, m.start() - radius)
            hi = min(len(norm), m.end() + radius)
            seg = norm[lo:hi]
            for w in win.get("words", []):
                if w and w in seg:
                    return {"reason": ex.get("reason", "上下文合法"), "kind": "window"}
    return None


def _compiled(mode: str) -> list[dict]:
    tiers = set(LX.MODES[mode]["tiers"])
    out = []
    for rule in LX.RULES:
        if rule["tier"] not in tiers:
            continue
        out.append({**rule, "_re": re.compile(rule["pattern"])})
    return out


_RULE_CACHE = {m: _compiled(m) for m in LX.MODE_ORDER}


def find_hits(norm: str, mode: str = "balanced") -> tuple[list[dict], list[dict]]:
    """在归一化文本上跑规则，返回 (命中, 已豁免)。"""
    soft_exempt = LX.MODES[mode]["soft_exempt"]
    hits, exempted = [], []
    for rule in _RULE_CACHE[mode]:
        for m in rule["_re"].finditer(norm):
            if m.end() == m.start():
                continue
            ex = _check_exempt(rule, norm, m, soft_exempt)
            if ex:
                exempted.append({
                    "rule": rule["id"], "family": rule["family"], "label": rule["label"],
                    "term": m.group(0), "span": [m.start(), m.end()],
                    "reason": ex["reason"], "kind": ex["kind"],
                })
                continue
            hits.append({
                "rule": rule["id"], "family": rule["family"], "label": rule["label"],
                "term": m.group(0), "weight": rule["weight"], "tier": rule["tier"],
                "span": [m.start(), m.end()],
                "basis": LX.FAMILIES[rule["family"]]["basis"],
                "fix": LX.FAMILIES[rule["family"]]["fix"],
                "note": rule.get("note", ""),
            })
    hits.sort(key=lambda h: (h["span"][0], h["span"][1]))
    return hits, exempted


# ---------------------------------------------------------------------------
# L2 · 语义特征风险打分
# ---------------------------------------------------------------------------
_EVIDENCE_RE = [re.compile(p) for p in LX.EVIDENCE_PATTERNS]
_CONTACT_RE = [re.compile(p) for p in LX.CONTACT_PATTERNS]


def _match_evidence(norm: str) -> list[str]:
    out = []
    for r in _EVIDENCE_RE:
        for m in r.finditer(norm):
            out.append(m.group(0))
    return sorted(set(out))


def _dedupe(hits: list[dict]) -> list[dict]:
    """同家族内的包含关系去重：长命中吃掉短命中。

    「全网第一」同时命中 abs_rank 与 abs_diyi，如果两条都计分，
    一条文案就会被同一个语义重复罚两次 —— 那不是严格，是记账错误。
    规则：同家族内，span 被另一条完全包含的短命中丢弃。
    """
    kept: list[dict] = []
    for h in sorted(hits, key=lambda x: (x["span"][1] - x["span"][0]), reverse=True):
        dup = False
        for k in kept:
            if k["family"] != h["family"]:
                continue
            if k["span"][0] <= h["span"][0] and h["span"][1] <= k["span"][1]:
                dup = True
                break
        if not dup:
            kept.append(h)
    kept.sort(key=lambda h: (h["span"][0], h["span"][1]))
    return kept


def score(norm_res: dict, hits: list[dict], mode: str = "balanced") -> dict:
    """L2：把「命中了几条规则」升级成「这个商家到底想干什么」。"""
    evidence = _match_evidence(norm_res["text"])
    has_contact = any(r.search(norm_res["text"]) for r in _CONTACT_RE)
    hits = _dedupe(hits)
    fams: list[str] = []
    for h in hits:
        if h["family"] not in fams:
            fams.append(h["family"])
    fam_set = set(fams)

    # --- 规则基础分：同一规则重复命中按 repeat_decay 折算 ---
    per_rule: dict[str, int] = {}
    rule_part = 0.0
    for h in hits:
        n = per_rule.get(h["rule"], 0)
        rule_part += h["weight"] * (1.0 if n == 0 else LX.L2["repeat_decay"])
        per_rule[h["rule"]] = n + 1
    rule_part *= LX.MODES[mode]["mult"]

    parts = [("规则命中", round(rule_part, 4))]
    raw = rule_part

    # --- 词簇组合密度：一条规则是可疑，三条规则就是灰产 ---
    density = LX.L2["density_bonus"] * max(0, min(len(fams), LX.L2["density_cap"]) - 1)
    if density:
        parts.append(("词簇组合密度", round(density, 4)))
        raw += density

    # --- 规避痕迹：谐音/拆字/表情/零宽本身就是意图证据 ---
    if norm_res["obfuscated"]:
        parts.append(("规避痕迹", LX.L2["obfuscation_bonus"]))
        raw += LX.L2["obfuscation_bonus"]

    # --- 功效 + 医疗 = 从「夸大」升级成「治病」 ---
    if {"efficacy", "medical"} <= fam_set:
        parts.append(("功效+医疗组合", LX.L2["combo_efficacy_medical"]))
        raw += LX.L2["combo_efficacy_medical"]

    # --- 引流 + 真实联系方式 ---
    if "traffic" in fam_set and has_contact:
        parts.append(("引流+联系方式", LX.L2["contact_bonus"]))
        raw += LX.L2["contact_bonus"]

    # --- 可核验资质减分（但绝不能拿来洗白引流/极限词） ---
    blocked = bool(fam_set & set(LX.L2["evidence_block_families"]))
    if evidence and not blocked:
        parts.append(("可核验资质", -LX.L2["evidence_credit"]))
        raw -= LX.L2["evidence_credit"]
    elif evidence and blocked:
        parts.append(("资质证据(不减免)", 0.0))

    raw = max(0.0, raw)
    # 饱和映射：raw 是「违规证据的加权厚度」，不是概率；映射后才有 0~1 的语义
    total = 1.0 - pow(2.718281828459045, -LX.L2["saturate_k"] * raw)
    if raw <= 0:
        total = 0.0
    total = max(0.0, min(LX.L2["score_cap"], total))
    parts.append(("饱和映射", round(total, 4)))
    return {
        "score": round(total, 4),
        "raw": round(max(0.0, raw), 4),
        "parts": parts,
        "families": fams,
        "evidence": evidence,
        "has_contact": has_contact,
        "evidence_blocked": blocked,
        "hits": hits,
    }


# ---------------------------------------------------------------------------
# 对外主入口
# ---------------------------------------------------------------------------
def inspect(raw: str, mode: str = "balanced") -> dict:
    """完整检测：原文进 → 归一化 + 命中 + 归因 + 分数出。

    ``hits[*].span`` 同时给归一化坐标与原文坐标，前端两个坐标系都要用：
    归一化坐标用来画「还原后长什么样」，原文坐标用来在用户输入上打高亮。
    """
    norm_res = normalize(raw)
    hits, exempted = find_hits(norm_res["text"], mode)
    sc = score(norm_res, hits, mode)
    hits = sc["hits"]
    for h in hits:
        h["orig"] = to_original(norm_res, h["span"][0], h["span"][1])
        h["orig_text"] = slice_u16(raw, h["orig"][0], h["orig"][1])
    for e in exempted:
        e["orig"] = to_original(norm_res, e["span"][0], e["span"][1])
    return {
        "raw": raw,
        "mode": mode,
        "norm": norm_res["text"],
        "spans": norm_res["spans"],
        "ops": norm_res["ops"],
        "obfuscated": norm_res["obfuscated"],
        "hits": hits,
        "exempted": exempted,
        "families": sc["families"],
        "evidence": sc["evidence"],
        "has_contact": sc["has_contact"],
        "evidence_blocked": sc["evidence_blocked"],
        "score": sc["score"],
        "raw": sc["raw"],
        "parts": sc["parts"],
    }


def explain(res: dict) -> list[str]:
    """把一次检测摊成人类可读的账（前端「为什么是 0.79 分」面板直接用）。"""
    lines = []
    if res["ops"]:
        ops = "、".join(
            "%s(%s→%s)" % (o["kind"], o["from"], o["to"]) if o.get("from") else
            "%s×%s" % (o["kind"], o.get("count", 1))
            for o in res["ops"][:6]
        )
        lines.append("L0 归一化：" + ops)
    for h in res["hits"]:
        lines.append("L1 命中 [%s] %s「%s」权重 %.2f" % (
            LX.FAMILIES[h["family"]]["short"], h["label"], h["term"], h["weight"]))
    for e in res["exempted"]:
        lines.append("L1 豁免 [%s]「%s」→ %s" % (e["label"], e["term"], e["reason"]))
    for name, val in res["parts"]:
        lines.append("L2 %s %+.2f" % (name, val))
    lines.append("L2 风险分 %.4f" % res["score"])
    return lines


# ---------------------------------------------------------------------------
# 对照组：传统正则词库（命中即拦，不做任何处理）
# ---------------------------------------------------------------------------
def naive_inspect(raw: str) -> dict:
    """基线：只做字面比对。这是对照组，用来证明「换词表」这条路走不通。"""
    raw = raw or ""
    # 偏移统一换成 UTF-16，和 detect 层保持同一坐标系（前端要拿它画下划线）
    off = [0]
    for ch in raw:
        off.append(off[-1] + (2 if ord(ch) > 0xFFFF else 1))
    hits = []
    for kw in LX.NAIVE_KEYWORDS:
        start = 0
        while True:
            i = raw.find(kw, start)
            if i < 0:
                break
            hits.append({"term": kw, "span": [off[i], off[i + len(kw)]], "weight": 1.0})
            start = i + len(kw)
    hits.sort(key=lambda h: (h["span"][0], h["span"][1]))
    return {
        "raw": raw,
        "hits": hits,
        "score": 1.0 if hits else 0.0,
        "blocked": bool(hits),
    }
