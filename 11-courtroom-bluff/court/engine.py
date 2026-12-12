"""破绽法庭 · 核心庭审状态机。

纯标准库实现，不依赖任何第三方包。职责：
  1. 事实图谱：物证事实（facts）与证人证言（statement）统一为带槽位的记录；
  2. 矛盾检测器：同一槽位 + 同一命题主题 + 取值互斥 → 判为矛盾；
  3. 心理防线：质询 / 出示物证扣减防线值，跌破阈值触发「破防供述」；
  4. 法官心证：矛盾、破防、有效举证均推动心证值；
  5. 干扰项惩罚：与争点无关的物证会反向抬高防线、削弱心证；
  6. 胜负结算：生成《庭审裁决书》。

数据结构约定（案件 JSON 中的 slot）：
    {"type": "time|date|amount|place|term",
     "anchor": "22:15",        # 时间线轴上的锚点
     "topic":  "群通知性质",     # 命题主题，同主题才可能互斥
     "value":  "禁止异常报备",   # 命题取值，取值不同即矛盾
     "text":   "…"}            # 在证言原文中的片段，用于下划线标注
"""

from __future__ import annotations

import json
import os
import re

DEFAULT_META = {
    "turn_limit": 10,
    "start_conviction": 18,
    "win_threshold": 70,
    "max_conviction": 100,
    "break_gain": 18,
    "conflict_gain": 5,
    "decoy_penalty": 6,
    "idle_penalty": 1,
}

TIME_RE = re.compile(r"(\d{1,2})\s*[:：]\s*(\d{2})(?:\s*[:：]\s*(\d{2}))?")
MONEY_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(万元|万|元|块)")
DATE_RE = re.compile(r"(\d{4})\s*[-/年]\s*(\d{1,2})\s*[-/月]\s*(\d{1,2})")
PLACE_RE = re.compile(r"(路口|站点|机房|网盘|直播间|工位|测试区|会议室|服务器|后台|平台|家里|公司)")

EMOTION_BANDS = (
    (70, "滴水不漏"),
    (40, "眼神闪烁"),
    (15, "逻辑动摇"),
    (0, "防线崩溃"),
)

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
CASES_PATH = os.path.join(DATA_DIR, "cases.json")


# --------------------------------------------------------------------------
# 载入
# --------------------------------------------------------------------------
def load_cases(path: str | None = None) -> dict:
    """读取案件库，返回 {"meta": {...}, "cases": [...]}。"""
    with open(path or CASES_PATH, "r", encoding="utf-8") as fh:
        return json.load(fh)


def get_case(cases: dict, case_id: str) -> dict:
    for case in cases["cases"]:
        if case["id"] == case_id:
            return case
    raise KeyError(case_id)


# --------------------------------------------------------------------------
# 槽位工具
# --------------------------------------------------------------------------
def extract_slots(text: str) -> dict:
    """从自由文本中抽取时间 / 金额 / 地点，供评测器与前端兜底标注使用。"""
    times = []
    for m in TIME_RE.finditer(text or ""):
        hh, mm = int(m.group(1)), int(m.group(2))
        if hh <= 23 and mm <= 59:
            times.append({"raw": m.group(0), "minute": hh * 60 + mm})
    money = []
    for m in MONEY_RE.finditer(text or ""):
        value = float(m.group(1))
        if m.group(2) in ("万元", "万"):
            value *= 10000
        money.append({"raw": m.group(0), "value": value})
    dates = []
    for m in DATE_RE.finditer(text or ""):
        dates.append({"raw": m.group(0), "key": "%04d-%02d-%02d" % (int(m.group(1)), int(m.group(2)), int(m.group(3)))})
    places = sorted({m.group(1) for m in PLACE_RE.finditer(text or "")})
    return {"times": times, "money": money, "dates": dates, "places": places}


def norm_slot_value(slot_type: str, value) -> tuple:
    """把槽位取值归一化，便于比较是否互斥。"""
    raw = "" if value is None else str(value).strip()
    squeezed = re.sub(r"\s+", "", raw)
    if slot_type == "time":
        m = TIME_RE.search(raw)
        if m and int(m.group(1)) <= 23 and int(m.group(2)) <= 59:
            return ("num", int(m.group(1)) * 60 + int(m.group(2)))
        return ("raw", squeezed)
    if slot_type == "date":
        m = DATE_RE.search(raw)
        if m:
            return ("num", int(m.group(1)) * 10000 + int(m.group(2)) * 100 + int(m.group(3)))
        return ("raw", squeezed)
    if slot_type == "amount":
        m = MONEY_RE.search(raw)
        if m:
            value_f = float(m.group(1))
            if m.group(2) in ("万元", "万"):
                value_f *= 10000
            return ("num", value_f)
        try:
            return ("num", float(squeezed))
        except ValueError:
            return ("raw", squeezed)
    return ("raw", squeezed)


def slots_conflict(a: dict, b: dict) -> bool:
    """两个槽位是否构成互斥陈述。"""
    if a.get("type") != b.get("type"):
        return False
    if not a.get("topic") or a.get("topic") != b.get("topic"):
        return False
    ka, va = norm_slot_value(a.get("type"), a.get("value"))
    kb, vb = norm_slot_value(b.get("type"), b.get("value"))
    if ka == "num" and kb == "num":
        if a.get("type") in ("time", "date"):
            return va != vb
        return abs(va - vb) >= 0.5
    return va != vb


def mark_spans(text: str, slots: list | None = None) -> list:
    """为证言生成下划线标注区间（时间 / 金额 / 地点 / 案件槽位）。"""
    spans = []
    if not text:
        return spans
    taken = []

    def _free(start, end):
        for s, e in taken:
            if start < e and end > s:
                return False
        return True

    for slot in slots or []:
        frag = (slot.get("text") or "").strip()
        if not frag:
            continue
        idx = text.find(frag)
        if idx >= 0 and _free(idx, idx + len(frag)):
            spans.append({"start": idx, "end": idx + len(frag), "type": slot.get("type", "term"), "text": frag})
            taken.append((idx, idx + len(frag)))
    for regex, kind in ((TIME_RE, "time"), (MONEY_RE, "amount"), (PLACE_RE, "place")):
        for m in regex.finditer(text):
            start, end = m.start(), m.end()
            if _free(start, end):
                spans.append({"start": start, "end": end, "type": kind, "text": m.group(0)})
                taken.append((start, end))
    spans.sort(key=lambda s: s["start"])
    return spans


def emotion_for(defense: float, broken: bool = False) -> str:
    if broken:
        return "防线崩溃"
    for threshold, label in EMOTION_BANDS:
        if defense >= threshold:
            return label
    return "防线崩溃"


# --------------------------------------------------------------------------
# 庭审引擎
# --------------------------------------------------------------------------
class TrialEngine:
    """一个案件一局庭审。所有方法均为纯内存计算，便于单测与前端复算。"""

    def __init__(self, case: dict, meta: dict | None = None):
        self.case = case
        self.meta = dict(DEFAULT_META)
        if meta:
            self.meta.update(meta)
        self.turn_limit = int(self.meta["turn_limit"])
        self.conviction = float(self.meta["start_conviction"])
        self.turns_used = 0
        self.ended = False
        self.start_conviction = float(self.meta["start_conviction"])

        self.witnesses = {}
        for w in case["witnesses"]:
            self.witnesses[w["id"]] = {
                "defense": float(w["defense"]),
                "broken": False,
                "opened": False,
                "asked": set(),
                "presented": set(),
                "revealed": [],
            }
        self.current = case["witnesses"][0]["id"]
        self.entries = []            # 时间线记录（证言 + 已出示物证事实）
        self.conflicts = []          # 矛盾列表
        self.conflict_keys = set()
        self.presented_global = set()
        self.decoys_used = []
        self.judge_notes = []
        self._seq = 0
        self._evidence_index = {e["id"]: e for e in case["evidence"]}
        self._rule_index = {}
        for rule in case["rules"]:
            self._rule_index.setdefault(rule["witness"], []).append(rule)
        self.fallback_rules = {
            "w1": "这些细节我需要回去核对一下，现在无法回答。",
            "w2": "我记不太清了，那天太累了。",
            "w3": "这个问题我建议你去问法务。",
        }

    # ---------------- 基础查询 ----------------
    def witness(self, wid: str | None = None) -> dict:
        wid = wid or self.current
        return next(w for w in self.case["witnesses"] if w["id"] == wid)

    def wstate(self, wid: str | None = None) -> dict:
        return self.witnesses[wid or self.current]

    def _next_id(self, prefix: str) -> str:
        self._seq += 1
        return "%s%d" % (prefix, self._seq)

    def _push_entry(self, kind: str, src: str, who: str, text: str, slots: list) -> dict:
        entry = {
            "id": self._next_id("S"),
            "kind": kind,
            "src": src,
            "who": who,
            "text": text,
            "slots": slots or [],
            "conflicts": [],
        }
        self.entries.append(entry)
        return entry

    # ---------------- 矛盾检测 ----------------
    def _detect_conflicts(self) -> list:
        """扫描全部记录，找出互斥陈述对。只与「不同来源」的记录比。"""
        new = []
        for i in range(len(self.entries)):
            a = self.entries[i]
            for j in range(i + 1, len(self.entries)):
                b = self.entries[j]
                if a["src"] == b["src"]:
                    continue
                if a["kind"] == "evidence" and b["kind"] == "evidence":
                    continue
                for sa in a["slots"]:
                    for sb in b["slots"]:
                        if not slots_conflict(sa, sb):
                            continue
                        key = (sa.get("topic"), tuple(sorted((a["id"], b["id"]))))
                        if key in self.conflict_keys:
                            continue
                        self.conflict_keys.add(key)
                        conflict = {
                            "id": self._next_id("X"),
                            "topic": sa.get("topic"),
                            "a": {"id": a["id"], "who": a["who"], "text": sa.get("text") or a["text"], "value": sa.get("value"), "kind": a["kind"]},
                            "b": {"id": b["id"], "who": b["who"], "text": sb.get("text") or b["text"], "value": sb.get("value"), "kind": b["kind"]},
                            "note": "%s 在「%s」上出现两套互斥说法" % (sa.get("topic"), sa.get("topic")),
                            "question": "关于「%s」，%s 与 %s 的说法完全相反，请你解释。" % (sa.get("topic"), b["who"], a["who"]),
                        }
                        self.conflicts.append(conflict)
                        a["conflicts"].append(conflict["id"])
                        b["conflicts"].append(conflict["id"])
                        new.append(conflict)
        return new

    # ---------------- 心证 / 防线 ----------------
    def _shift_conviction(self, delta: float, reason: str) -> float:
        before = self.conviction
        self.conviction = max(0.0, min(float(self.meta["max_conviction"]), self.conviction + delta))
        self.judge_notes.append({"delta": round(self.conviction - before, 1), "reason": reason})
        return round(self.conviction - before, 1)

    def _shift_defense(self, wid: str, delta: float) -> float:
        st = self.witnesses[wid]
        before = st["defense"]
        st["defense"] = max(0.0, min(100.0, st["defense"] + delta))
        return round(st["defense"] - before, 1)

    def _maybe_break(self, wid: str, events: list) -> bool:
        st = self.witnesses[wid]
        w = self.witness(wid)
        if st["broken"] or st["defense"] > w["break_at"]:
            return False
        st["broken"] = True
        for secret in w["secrets"]:
            st["revealed"].append(secret["id"])
        self._shift_conviction(float(self.meta["break_gain"]), "%s 心理防线崩溃" % w["name"])
        events.append({
            "type": "system",
            "text": "%s 的心理防线跌破阈值（%d/%d），当庭作出破防供述。" % (w["name"], int(st["defense"]), w["break_at"]),
        })
        events.append({"type": "witness", "witness": wid, "text": w["confession"], "marks": mark_spans(w["confession"]), "conflict": [], "broken": True})
        self._push_entry("claim", wid, "%s（破防供述）" % w["name"], w["confession"], [])
        if w.get("emotion_hint"):
            events.append({"type": "judge", "text": w["emotion_hint"]})
        return True

    # ---------------- 规则匹配 ----------------
    def _match_rule(self, text: str) -> dict | None:
        text_low = (text or "").lower()
        best = None
        best_score = 0
        for rule in self._rule_index.get(self.current, []):
            if rule.get("if_broken") and not self.witnesses[self.current]["broken"]:
                continue
            need = rule.get("if_presented") or []
            if any(e not in self.presented_global for e in need):
                continue
            score = 0
            for kw in rule.get("kw", []):
                if kw.lower() in text_low:
                    score += len(kw)
            if score > best_score:
                best, best_score = rule, score
        return best

    # ---------------- 动作：质询 ----------------
    def ask(self, text: str) -> dict:
        if self.ended:
            return self._payload([], ended=True)
        st = self.wstate()
        w = self.witness()
        events = [{"type": "player", "text": text}]
        self.turns_used += 1
        rule = self._match_rule(text)
        reply = ""
        slots = []
        if rule:
            repeat = rule["id"] in st["asked"]
            reply = rule["reply"]
            slots = rule.get("slots") or []
            if repeat:
                # 同一个问题反复追问：证人不会再说出新内容，也不再产生新的矛盾
                d_delta = self._shift_defense(self.current, 2)
                self._shift_conviction(-1, "重复发问")
                events.append({
                    "type": "witness", "witness": self.current, "text": "这个我刚才已经回答过了。",
                    "marks": [], "conflict": [], "tag": "重复",
                })
                events.append({"type": "judge", "text": "审判长：该问题已经问过，证人没有新的陈述。"})
            else:
                st["asked"].add(rule["id"])
                d_delta = self._shift_defense(self.current, float(rule["delta"]))
                events.append({
                    "type": "witness", "witness": self.current, "text": reply,
                    "marks": mark_spans(reply, slots), "conflict": [],
                    "tag": rule.get("tag", "证言"),
                })
                self._push_entry("claim", self.current, w["name"], reply, slots)
        else:
            reply = self.fallback_rules.get(self.current, "这个问题我无法回答。")
            d_delta = self._shift_defense(self.current, 2)
            self._shift_conviction(-float(self.meta["idle_penalty"]), "无效发问")
            events.append({"type": "witness", "witness": self.current, "text": reply, "marks": [], "conflict": [], "tag": "搪塞"})
            events.append({"type": "judge", "text": "审判长：该问题与争点关联不足，证人未实质作答。"})

        new_conflicts = self._detect_conflicts()
        if new_conflicts and rule:
            self._shift_conviction(float(self.meta["conflict_gain"]) * len(new_conflicts), "证言自相矛盾")
            for c in new_conflicts:
                events.append({"type": "conflict", "conflict": c})
        broke = self._maybe_break(self.current, events)
        return self._payload(events, defense_delta=d_delta, broke=broke)

    # ---------------- 动作：切证人 ----------------
    def focus(self, wid: str) -> dict:
        if self.ended:
            return self._payload([], ended=True)
        if wid not in self.witnesses:
            raise KeyError(wid)
        self.current = wid
        st = self.wstate()
        w = self.witness()
        events = [{"type": "system", "text": "传唤证人：%s（%s）" % (w["name"], w["title"])}]
        if not st["opened"]:
            st["opened"] = True
            events.append({"type": "witness", "witness": wid, "text": w["opening"], "marks": mark_spans(w["opening"], w.get("opening_slots")), "conflict": [], "tag": "初次口供"})
            self._push_entry("claim", wid, w["name"], w["opening"], w.get("opening_slots") or [])
            new_conflicts = self._detect_conflicts()
            if new_conflicts:
                self._shift_conviction(float(self.meta["conflict_gain"]) * len(new_conflicts), "证人之间口供冲突")
                for c in new_conflicts:
                    events.append({"type": "conflict", "conflict": c})
        return self._payload(events)

    # ---------------- 动作：出示物证 ----------------
    def present(self, evidence_id: str, wid: str | None = None) -> dict:
        if self.ended:
            return self._payload([], ended=True)
        wid = wid or self.current
        self.current = wid
        ev = self._evidence_index.get(evidence_id)
        if ev is None:
            raise KeyError(evidence_id)
        w = self.witness(wid)
        st = self.wstate(wid)
        events = [{"type": "player", "text": "拍桌出示：%s" % ev["name"], "present": evidence_id}]
        self.turns_used += 1
        d_delta = 0.0

        if ev.get("decoy"):
            self.decoys_used.append(evidence_id)
            d_delta = self._shift_defense(wid, 8)
            self._shift_conviction(-float(self.meta["decoy_penalty"]), "与争点无关的物证")
            events.append({"type": "judge", "text": "审判长：该物证与本案争点无关联，举证方向偏离，本庭不予采纳。"})
            events.append({"type": "system", "text": "干扰物证：%s 未对争议事实产生证明力，证人反而恢复镇定。" % ev["name"]})
            events.append({"type": "witness", "witness": wid, "text": "这和本案有关系吗？", "marks": [], "conflict": [], "tag": "反问"})
            return self._payload(events, defense_delta=d_delta)

        impact = next((i for i in ev.get("impacts", []) if i["witness"] == wid), None)
        if evidence_id in st["presented"]:
            d_delta = self._shift_defense(wid, 2)
            self._shift_conviction(-2, "同一物证重复出示")
            events.append({"type": "judge", "text": "审判长：该物证已就同一待证事实出示过，证明力递减。"})
            return self._payload(events, defense_delta=d_delta)
        if impact is None:
            d_delta = self._shift_defense(wid, 2)
            self._shift_conviction(-2, "物证与当前证人无关联")
            events.append({"type": "judge", "text": "审判长：该物证与当前证人的待证事实无直接关联。"})
            return self._payload(events, defense_delta=d_delta)

        st["presented"].add(evidence_id)
        self.presented_global.add(evidence_id)
        d_delta = self._shift_defense(wid, float(impact["delta"]))
        gained = self._shift_conviction(float(ev.get("gain", 6)), "有效举证：%s" % ev["name"])
        events.append({"type": "system", "text": "物证入卷：%s 已进入证言时间线。" % ev["name"]})
        events.append({
            "type": "witness", "witness": wid, "text": impact["rebuttal"],
            "marks": mark_spans(impact["rebuttal"]), "conflict": [], "tag": "被举证",
        })
        self._push_entry("claim", wid, w["name"], impact["rebuttal"], [])
        for fact in ev.get("facts", []):
            self._push_entry("evidence", evidence_id, "%s %s" % (ev["no"], ev["name"]), fact.get("text", ""), [fact])
        new_conflicts = self._detect_conflicts()
        if new_conflicts:
            self._shift_conviction(float(self.meta["conflict_gain"]) * len(new_conflicts), "物证与证言冲突")
            for c in new_conflicts:
                events.append({"type": "conflict", "conflict": c})
        broke = self._maybe_break(wid, events)
        return self._payload(events, defense_delta=d_delta, broke=broke, gain=gained)

    # ---------------- 动作：就矛盾追问 ----------------
    def challenge(self, conflict_id: str) -> dict:
        if self.ended:
            return self._payload([], ended=True)
        conflict = next((c for c in self.conflicts if c["id"] == conflict_id), None)
        if conflict is None:
            raise KeyError(conflict_id)
        self.turns_used += 1
        w = self.witness()
        events = [{"type": "player", "text": conflict["question"]}]
        d_delta = self._shift_defense(self.current, -6)
        self._shift_conviction(3, "就矛盾点当庭追问")
        events.append({
            "type": "witness", "witness": self.current,
            "text": "……这个，我需要再确认一下时间（回避了「%s」这一节）。" % conflict["topic"],
            "marks": [], "conflict": [], "tag": "回避",
        })
        events.append({"type": "judge", "text": "审判长：证人未能就矛盾点作出合理解释，本庭记录在案。"})
        conflict["challenged"] = True
        broke = self._maybe_break(self.current, events)
        return self._payload(events, defense_delta=d_delta, broke=broke)

    # ---------------- 推荐追问 ----------------
    def suggest(self) -> list:
        wid = self.current
        st = self.wstate()
        w = self.witness()
        out = []
        used = st["asked"]
        pending = [r for r in self._rule_index.get(wid, []) if r["id"] not in used and r.get("tag") != "搪塞"]
        pending.sort(key=lambda r: abs(r.get("delta", 0)), reverse=True)
        for rule in pending[:2]:
            out.append({"kind": "ask", "text": rule["q"], "hint": rule.get("tag", "质询")})
        # 若当前证人还有未出示的针对性物证，给一条举证提示
        for ev in self.case["evidence"]:
            if ev.get("decoy") or ev["id"] in st["presented"]:
                continue
            if any(i["witness"] == wid for i in ev.get("impacts", [])):
                out.append({"kind": "present", "text": ev["name"], "evidence": ev["id"], "hint": "待出示物证"})
                break
        if len(out) < 3:
            for other in self.case["witnesses"]:
                if other["id"] == wid:
                    continue
                rules = [r for r in self._rule_index.get(other["id"], []) if r["id"] not in self.wstate(other["id"])["asked"]]
                if rules:
                    out.append({"kind": "focus", "text": "传唤 %s 作证" % other["name"], "witness": other["id"], "hint": "切换到 %s" % other["title"]})
                    break
        return out[:3]

    # ---------------- 结算 ----------------
    def grade(self) -> tuple:
        """返回 (是否胜诉, 评级)。S 要求心证 ≥ 85 且一次都没动用干扰物证。"""
        win = self.conviction >= float(self.meta["win_threshold"])
        c = self.conviction
        if not win:
            return False, ("B" if c >= 55 else "C")
        if c >= 85 and not self.decoys_used:
            return True, "S"
        return True, "A"

    def verdict(self) -> dict:
        if not self.ended:
            self._maybe_end(force=True)
        win, grade = self.grade()
        case = self.case
        adopted = [self._evidence_index[e]["name"] for e in sorted(self.presented_global) if not self._evidence_index[e].get("decoy")]
        rejected = [self._evidence_index[e]["name"] for e in self.decoys_used]
        broken = [w for w in case["witnesses"] if self.witnesses[w["id"]]["broken"]]
        findings = []
        for w in broken:
            for secret in w["secrets"]:
                findings.append("%s（%s）当庭承认：%s。" % (w["name"], w["title"], secret["label"]))
        for c in self.conflicts[:4]:
            findings.append("在「%s」上，%s 与 %s 的陈述互斥，本庭采信有物证支持的一方。" % (c["topic"], c["a"]["who"], c["b"]["who"]))
        if rejected:
            findings.append("原告方出示的 %s 与争点无关，本庭不予采纳。" % "、".join(rejected))
        if not findings:
            findings.append("本案关键事实未经有效质证，证据链未能闭合。")

        p_left, p_right = case["pans"]["left"], case["pans"]["right"]
        truth_left = case.get("truth_side", "left") == "left"
        truth_label = p_left["label"] if truth_left else p_right["label"]
        other_label = p_right["label"] if truth_left else p_left["label"]
        ruling = (
            "本庭认定：%s 的主张成立，%s 的抗辩不足以采信。" % (truth_label, other_label)
            if win else
            "本庭认定：现有证据不足以支持 %s 的主张，其请求不予支持。" % truth_label
        )
        grade_note = {
            "S": "证据链闭合，矛盾全部击穿，未动用任何无关物证。裁判思路可作为类案范本。",
            "A": "关键矛盾基本击穿，证据链成立，仍有可深挖的证言未追问。",
            "B": "心证未被充分推动，部分争点停留在「各执一词」。",
            "C": "质询偏离争点，心证天平未倾斜，庭审流于形式。",
        }[grade]
        return {
            "title": "庭审裁决书",
            "docket": case["docket"],
            "case": case["title"],
            "win": win,
            "grade": grade,
            "conviction": round(self.conviction),
            "turns_used": self.turns_used,
            "turn_limit": self.turn_limit,
            "pans": case["pans"],
            "truth_side": case.get("truth_side", "left"),
            "ruling": ruling,
            "findings": findings,
            "adopted": adopted,
            "rejected": rejected,
            "statutes": case["statutes"],
            "grade_note": grade_note,
        }

    # ---------------- 结束判定 ----------------
    def _maybe_end(self, force: bool = False) -> bool:
        if self.ended:
            return True
        all_broken = all(st["broken"] for st in self.witnesses.values())
        if force or self.turns_used >= self.turn_limit or all_broken or self.conviction >= 95 or self.conviction <= 0:
            self.ended = True
            return True
        return False

    # ---------------- 快照 / 载荷 ----------------
    def _payload(self, events: list, defense_delta: float | None = None, broke: bool = False,
                 gain: float | None = None, ended: bool = False) -> dict:
        self._maybe_end()
        st = self.wstate()
        return {
            "ok": True,
            "case_id": self.case["id"],
            "events": events,
            "turn": self.turns_used,
            "turns_left": max(0, self.turn_limit - self.turns_used),
            "witness": self.current,
            "defense": round(st["defense"]),
            "defense_delta": defense_delta,
            "emotion": emotion_for(st["defense"], st["broken"]),
            "broken": st["broken"],
            "conviction": round(self.conviction),
            "conviction_delta": gain,
            "new_conflicts": [e["conflict"] for e in events if e["type"] == "conflict"],
            "suggestions": self.suggest() if not self.ended else [],
            "ended": self.ended,
            "verdict": self.verdict() if self.ended else None,
            "state": self.snapshot(),
        }

    def snapshot(self) -> dict:
        return {
            "case_id": self.case["id"],
            "turn": self.turns_used,
            "turn_limit": self.turn_limit,
            "turns_left": max(0, self.turn_limit - self.turns_used),
            "conviction": round(self.conviction),
            "current": self.current,
            "ended": self.ended,
            "decoys_used": list(self.decoys_used),
            "witnesses": {
                wid: {
                    "defense": round(st["defense"]),
                    "broken": st["broken"],
                    "emotion": emotion_for(st["defense"], st["broken"]),
                    "presented": sorted(st["presented"]),
                    "asked": sorted(st["asked"]),
                }
                for wid, st in self.witnesses.items()
            },
            "presented_global": sorted(self.presented_global),
            "entries": self.entries,
            "conflicts": self.conflicts,
        }
