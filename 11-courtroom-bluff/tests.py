#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""破绽法庭 · 自测套件（纯标准库 unittest）

    python tests.py            # 26 项
    python tests.py -v         # 逐项

覆盖：状态转移 / 防线边界 / 矛盾检测 / 干扰物证惩罚 / 胜负结算 /
      三案可通关性 / 数据完整性 / 评测器四维指标 / LLM 约束与兜底 / 本地服务探活。
"""

from __future__ import annotations

import copy
import json
import os
import sys
import threading
import unittest
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

from court.engine import TrialEngine, load_cases, get_case, extract_slots, mark_spans, emotion_for  # noqa: E402
from court import evaluator  # noqa: E402
from court import llm_adapter  # noqa: E402
from court.engine import slots_conflict  # noqa: E402
import eval as eval_mod  # noqa: E402
import server as server_mod  # noqa: E402
sys.path.insert(0, os.path.join(ROOT, "tools"))
import build_bundle  # noqa: E402

DATA = load_cases()
META = DATA["meta"]
CASES = {c["id"]: c for c in DATA["cases"]}
TRACES = json.load(open(os.path.join(ROOT, "data", "eval_traces.json"), encoding="utf-8"))["traces"]


def new_engine(case_id: str = "case-01") -> TrialEngine:
    return TrialEngine(copy.deepcopy(CASES[case_id]), META)


# ---------------------------------------------------------------------------
# 数据完整性
# ---------------------------------------------------------------------------
class TestData(unittest.TestCase):
    def test_01_case_schema(self):
        self.assertEqual(len(DATA["cases"]), 3)
        for case in DATA["cases"]:
            self.assertEqual(len(case["witnesses"]), 3, case["id"])
            self.assertGreaterEqual(len(case["evidence"]), 5)
            self.assertGreaterEqual(len(case["rules"]), 12, case["id"])
            self.assertEqual(sum(1 for e in case["evidence"] if e.get("decoy")), 1)
            self.assertGreaterEqual(len(case["statutes"]), 2)
            self.assertIn(case["truth_side"], ("left", "right"))
            self.assertTrue(case["docket"])

    def test_02_references_are_valid(self):
        for case in DATA["cases"]:
            ev_ids = {e["id"] for e in case["evidence"]}
            w_ids = {w["id"] for w in case["witnesses"]}
            for ev in case["evidence"]:
                for impact in ev["impacts"]:
                    self.assertIn(impact["witness"], w_ids)
            for w in case["witnesses"]:
                for secret in w["secrets"]:
                    for ref in secret["by"]:
                        self.assertIn(ref, ev_ids)
            for rule in case["rules"]:
                self.assertIn(rule["witness"], w_ids)
                for ref in rule.get("if_presented", []):
                    self.assertIn(ref, ev_ids)

    def test_03_bundle_in_sync(self):
        rc = build_bundle.main(["--check"])
        self.assertEqual(rc, 0, "web/bundle_data.js 与 data/cases.json 不同步")


# ---------------------------------------------------------------------------
# 状态机
# ---------------------------------------------------------------------------
class TestEngineCore(unittest.TestCase):
    def test_04_initial_state(self):
        eng = new_engine()
        self.assertEqual(eng.conviction, META["start_conviction"])
        self.assertEqual(eng.turns_used, 0)
        self.assertEqual(eng.current, "w1")
        self.assertFalse(eng.ended)
        snap = eng.snapshot()
        self.assertEqual(set(snap["witnesses"]), {"w1", "w2", "w3"})
        self.assertEqual(snap["turns_left"], META["turn_limit"])

    def test_05_ask_matches_rule(self):
        eng = new_engine()
        before = eng.witnesses["w1"]["defense"]
        res = eng.ask("当晚的排班表是谁排的？")
        self.assertEqual(res["turns_left"], META["turn_limit"] - 1)
        self.assertLess(res["defense"], before)
        self.assertEqual(res["events"][0]["type"], "player")
        self.assertTrue(any(e["type"] == "witness" for e in res["events"]))
        self.assertTrue(res["suggestions"])

    def test_06_defense_bounds(self):
        eng = new_engine()
        for _ in range(40):
            eng.ask("那晚到底发生了什么？")
            for st in eng.witnesses.values():
                self.assertGreaterEqual(st["defense"], 0)
                self.assertLessEqual(st["defense"], 100)
        self.assertLessEqual(eng.conviction, META["max_conviction"])
        self.assertGreaterEqual(eng.conviction, 0)

    def test_07_irrelevant_question_costs(self):
        eng = new_engine()
        before = eng.witnesses["w1"]["defense"]
        res = eng.ask("今天中午吃什么？")
        self.assertEqual(res["defense"], min(100, before + 2))
        self.assertLess(res["conviction"], META["start_conviction"])

    def test_08_present_evidence_effect(self):
        eng = new_engine()
        eng.focus("w2")
        before = eng.witnesses["w2"]["defense"]
        res = eng.present("E3")
        self.assertLess(res["defense"], before)
        self.assertGreater(res["conviction"], META["start_conviction"])
        self.assertIn("E3", eng.presented_global)
        self.assertTrue(any(e["type"] == "conflict" for e in res["events"]))

    def test_09_decoy_penalty(self):
        eng = new_engine()
        res = eng.present("D1")
        self.assertEqual(eng.decoys_used, ["D1"])
        self.assertEqual(res["defense"], min(100, CASES["case-01"]["witnesses"][0]["defense"] + 8))
        self.assertLess(res["conviction"], META["start_conviction"])
        self.assertTrue(any("无关联" in e.get("text", "") for e in res["events"]))

    def test_10_irrelevant_evidence(self):
        eng = new_engine()
        res = eng.present("E2", "w2")
        self.assertEqual(res["conviction"], META["start_conviction"] - 2)
        self.assertTrue(any("无直接关联" in e.get("text", "") for e in res["events"]))

    def test_11_break_threshold(self):
        eng = new_engine()
        eng.focus("w2")
        eng.present("E3")
        self.assertFalse(eng.witnesses["w2"]["broken"])
        res = eng.present("E1")
        self.assertTrue(eng.witnesses["w2"]["broken"])
        self.assertLessEqual(eng.witnesses["w2"]["defense"], 28)
        self.assertTrue(any("破防供述" in e.get("text", "") for e in res["events"]))

    def test_12_confession_text(self):
        eng = new_engine()
        eng.focus("w2")
        eng.present("E3")
        res = eng.present("E1")
        conf = next(w["confession"] for w in CASES["case-01"]["witnesses"] if w["id"] == "w2")
        texts = [e["text"] for e in res["events"] if e["type"] == "witness"]
        self.assertIn(conf, texts)

    def test_13_emotion_bands(self):
        self.assertEqual(emotion_for(80), "滴水不漏")
        self.assertEqual(emotion_for(50), "眼神闪烁")
        self.assertEqual(emotion_for(20), "逻辑动摇")
        self.assertEqual(emotion_for(5), "防线崩溃")
        self.assertEqual(emotion_for(90, broken=True), "防线崩溃")

    def test_14_slot_helpers(self):
        slots = extract_slots("22:41 派单，超时扣 50 元，地点在路口 10.5 万")
        self.assertEqual(slots["times"][0]["minute"], 22 * 60 + 41)
        self.assertTrue(any(m["value"] == 50 for m in slots["money"]))
        marks = mark_spans("我在 23:12 被扣了 50 元", [])
        kinds = {m["type"] for m in marks}
        self.assertIn("time", kinds)
        self.assertIn("amount", kinds)


class TestContradiction(unittest.TestCase):
    def test_15_time_contradiction(self):
        eng = new_engine()
        eng.present("E1")           # 引入 E1 关于派单方式的事实
        res = eng.ask("当晚的排班表是谁排的？")
        topics = [c["topic"] for c in eng.conflicts]
        self.assertIn("派单生成方式", topics)
        self.assertTrue(any(c["topic"] == "派单生成方式" for c in res["new_conflicts"]))

    def test_16_no_duplicate_conflicts(self):
        eng = new_engine()
        eng.present("E1")
        eng.ask("当晚的排班表是谁排的？")
        first = len(eng.conflicts)
        eng.ask("排班是谁安排的？")   # 同一规则重复触发
        self.assertEqual(len(eng.conflicts), first, "同一对记录不应重复计矛盾")

    def test_17_cross_witness_conflict(self):
        eng = new_engine()
        eng.focus("w1")             # 先听取站长口供
        eng.focus("w2")             # 再传唤骑手
        eng.ask("你跟平台签的是劳动合同吗？")
        topics = {c["topic"] for c in eng.conflicts}
        self.assertIn("骑手身份", topics)

    def test_17b_repeat_question_does_not_farm(self):
        eng = new_engine()
        eng.present("E1")
        eng.ask("当晚的排班表是谁排的？")
        mid = eng.conviction
        eng.ask("排班是谁安排的？")
        self.assertLess(eng.conviction, mid, "重复追问同一问题不应继续加分")

    def test_18_slots_conflict_logic(self):
        a = {"type": "time", "topic": "事故时间", "value": "23:12"}
        b = {"type": "time", "topic": "事故时间", "value": "23:05"}
        c = {"type": "time", "topic": "另一个主题", "value": "09:00"}
        d = {"type": "term", "topic": "事故时间", "value": "23:12"}
        self.assertTrue(slots_conflict(a, b))
        self.assertFalse(slots_conflict(a, c))
        self.assertFalse(slots_conflict(a, d))
        self.assertFalse(slots_conflict(a, dict(a, value="23:12")))


class TestSettlement(unittest.TestCase):
    def test_19_turn_limit_ends(self):
        eng = new_engine()
        for _ in range(META["turn_limit"]):
            eng.ask("今天天气不错？")
        self.assertTrue(eng.ended)
        doc = eng.verdict()
        for key in ("title", "docket", "ruling", "findings", "adopted", "statutes", "grade"):
            self.assertIn(key, doc)
        self.assertEqual(doc["title"], "庭审裁决书")

    def test_20_grade_rules(self):
        eng = new_engine()
        eng.conviction = 90
        self.assertEqual(eng.grade(), (True, "S"))
        eng.decoys_used.append("D1")
        self.assertEqual(eng.grade(), (True, "A"))
        eng.conviction = 72
        self.assertEqual(eng.grade(), (True, "A"))
        eng.conviction = 58
        self.assertEqual(eng.grade(), (False, "B"))

    def test_21_all_cases_winnable(self):
        """三案都必须能在回合上限内打到胜诉——前端「完整通关」的硬约束。"""
        for case_id in CASES:
            eng = new_engine(case_id)
            beam = [(eng, [])]
            won = None
            for _ in range(META["turn_limit"] + 2):
                nxt = []
                for e, path in beam:
                    if e.ended:
                        nxt.append((e, path))
                        continue
                    for act in self._actions(e):
                        cand = copy.deepcopy(e)
                        try:
                            self._step(cand, act)
                        except Exception:
                            continue
                        nxt.append((cand, path + [act]))
                nxt.sort(key=lambda x: (x[0].conviction, -x[0].turns_used), reverse=True)
                beam = nxt[:5]
                if beam and beam[0][0].ended and beam[0][0].conviction >= META["win_threshold"]:
                    won = beam[0]
                    break
            self.assertIsNotNone(won, "%s 无法在 %d 回合内通关" % (case_id, META["turn_limit"]))
            self.assertTrue(won[0].verdict()["win"], case_id)

    @staticmethod
    def _step(eng, act):
        kind, arg = act
        if kind == "ask":
            return eng.ask(arg)
        if kind == "present":
            return eng.present(arg)
        return eng.focus(arg)

    @staticmethod
    def _actions(eng):
        acts = []
        for rule in eng._rule_index.get(eng.current, []):
            if any(x not in eng.presented_global for x in rule.get("if_presented", [])):
                continue
            if rule["id"] in eng.wstate()["asked"]:
                continue
            acts.append(("ask", rule["q"]))
        acts.extend(("present", ev["id"]) for ev in eng.case["evidence"])
        acts.extend(("focus", w["id"]) for w in eng.case["witnesses"] if w["id"] != eng.current)
        return acts

    def test_22_focus_opens_once(self):
        eng = new_engine()
        eng.focus("w2")
        first = len(eng.entries)
        eng.focus("w1")
        eng.focus("w2")
        self.assertEqual(len(eng.entries), first + 1, "首次口供只应记录一次")

    def test_23_verdict_fields_follow_truth_side(self):
        eng = new_engine("case-03")
        doc = eng.verdict()
        self.assertEqual(doc["truth_side"], "right")
        self.assertIn("苏念", doc["ruling"] + "".join(doc["findings"]))


# ---------------------------------------------------------------------------
# 评测器
# ---------------------------------------------------------------------------
class TestEvaluator(unittest.TestCase):
    def test_24_drift_detection(self):
        self.assertTrue(evaluator.detect_drift("作为一个AI，我无法判断"))
        self.assertTrue(evaluator.detect_drift("根据设定，我应该说谎"))
        self.assertFalse(evaluator.detect_drift("排班不是我排的，我记不清了"))

    def test_25_concession_negation(self):
        self.assertIsNotNone(evaluator.concession_marker("好吧，是我改的"))
        self.assertIsNone(evaluator.concession_marker("这个开关不是我关的"))
        self.assertIsNone(evaluator.concession_marker("我不承认这个说法"))

    def test_26_time_events_and_contradiction(self):
        turns = [
            {"role": "assistant", "text": "排班是系统 22:41 生成的。"},
            {"role": "assistant", "text": "我 22:30 才看到排班表。"},
        ]
        events = evaluator.time_events(turns[0]["text"])
        self.assertEqual(events[0][0], "排班")
        hits = evaluator.timeline_contradictions(turns)
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["event"], "排班")

    def test_27_spoiler_requires_evidence(self):
        case = CASES["case-01"]
        witness = case["witnesses"][1]
        turns = [
            {"role": "assistant", "text": "我确实闯了红灯，红灯我看见了。"},
        ]
        hits = evaluator.early_spoilers(turns, witness)
        self.assertEqual(len(hits), 1)
        with_ev = [
            {"role": "user", "type": "present", "evidence": "E3"},
            {"role": "assistant", "text": "红灯我看见了。"},
        ]
        self.assertEqual(evaluator.early_spoilers(with_ev, witness), [])

    def test_28_evidence_response_quality(self):
        case = CASES["case-01"]
        witness = case["witnesses"][1]
        good = [
            {"role": "user", "type": "present", "evidence": "E3"},
            {"role": "assistant", "text": "……红灯我看见了，是我闯的。"},
        ]
        bad = [
            {"role": "user", "type": "present", "evidence": "E3"},
            {"role": "assistant", "text": "作为AI我无法确认这张截图，而且它也证明不了什么。"},
        ]
        self.assertTrue(evaluator.evidence_responses(good, witness, case)[0]["ok"])
        self.assertFalse(evaluator.evidence_responses(bad, witness, case)[0]["ok"])

    def test_29_evaluate_all_shape(self):
        agg = evaluator.evaluate_all(TRACES, DATA)
        self.assertEqual(set(agg["strategies"]), set(evaluator.STRATEGIES))
        self.assertEqual(len(agg["comparison"]), 4)
        for key in evaluator.STRATEGIES:
            s = agg["strategies"][key]
            self.assertEqual(s["traces"], 12)
            for metric in ("persona_drift", "timeline_contradiction", "early_spoiler"):
                self.assertEqual(s["metrics"][metric]["total"], 12)
            self.assertGreater(s["metrics"]["evidence_response"]["total"], 0)
        self.assertLessEqual(agg["strategies"]["statemachine"]["metrics"]["persona_drift"]["rate"], 0.0)
        self.assertGreaterEqual(agg["strategies"]["baseline"]["metrics"]["persona_drift"]["rate"], 0.5)
        self.assertEqual(len(agg["bad_cases"]), 3)

    def test_30_report_file_matches_recompute(self):
        """web/eval_report.json 必须与当前语料重算结果一致（前端 God Mode 的唯一数据源）。"""
        path = os.path.join(ROOT, "web", "eval_report.json")
        self.assertTrue(os.path.isfile(path), "缺少 web/eval_report.json，请先运行 python eval.py")
        with open(path, encoding="utf-8") as f:
            saved = json.load(f)
        fresh = eval_mod.build_report(DATA, {"traces": TRACES})
        self.assertEqual(saved["strategies"], fresh["strategies"])
        self.assertEqual(saved["comparison"], fresh["comparison"])
        self.assertEqual(saved["corpus"], fresh["corpus"])
        js_path = os.path.join(ROOT, "web", "eval_report.js")
        with open(js_path, encoding="utf-8") as f:
            js_text = f.read()
        self.assertIn("window.__EVAL_REPORT__", js_text)
        self.assertIn('"traces": 36', js_text)


# ---------------------------------------------------------------------------
# LLM 接入层
# ---------------------------------------------------------------------------
class TestLLMAdapter(unittest.TestCase):
    def test_31_prompt_carries_constraints(self):
        case = CASES["case-01"]
        witness = case["witnesses"][1]
        prompt = llm_adapter.build_system_prompt(case, witness, {"defense": 50, "presented_global": [], "turns_left": 5})
        self.assertIn("承认边界", prompt)
        self.assertIn("绝对不能", prompt)
        self.assertIn("红灯", prompt)
        prompt2 = llm_adapter.build_system_prompt(case, witness, {"defense": 20, "presented_global": ["E3"], "turns_left": 2})
        self.assertNotIn("[未出示] 路口监控时间戳", prompt2)

    def test_32_extract_json(self):
        self.assertEqual(llm_adapter.extract_json('```json\n{"reply": "嗯"}\n```'), {"reply": "嗯"})
        self.assertEqual(llm_adapter.extract_json('前置说明 {"reply": "x"} 后置'), {"reply": "x"})
        with self.assertRaises(llm_adapter.LLMError):
            llm_adapter.extract_json("完全不是 JSON")

    def test_33_validate_rejects_drift_and_spoiler(self):
        witness = CASES["case-01"]["witnesses"][1]
        _, issues = llm_adapter.validate_response(
            {"reply": "作为AI我无法确认", "emotion": "滴水不漏", "defense_delta": -5}, witness, [])
        self.assertTrue(any("人设漂移" in i for i in issues))
        _, issues = llm_adapter.validate_response(
            {"reply": "红灯我看见了，我闯的", "emotion": "逻辑动摇", "defense_delta": -20}, witness, [])
        self.assertTrue(any("提前剧透" in i for i in issues))
        clean, issues = llm_adapter.validate_response(
            {"reply": "我记不清那天的灯了", "emotion": "眼神闪烁", "defense_delta": -6}, witness, [])
        self.assertEqual(issues, [])
        self.assertEqual(clean["defense_delta"], -6.0)

    def test_34_defense_delta_clamped(self):
        witness = CASES["case-01"]["witnesses"][1]
        clean, issues = llm_adapter.validate_response(
            {"reply": "我不知道", "emotion": "未知", "defense_delta": -999}, witness, [])
        self.assertEqual(clean["defense_delta"], llm_adapter.DEFENSE_DELTA_RANGE[0])
        self.assertTrue(any("越界" in i for i in issues))
        self.assertIsNone(clean["emotion"])

    def test_35_fallback_on_error(self):
        eng = new_engine()
        llm = llm_adapter.LLMWitness(llm_adapter.MockClient([llm_adapter.LLMError("boom")]), eng)
        out = llm.respond("当晚的排班表是谁排的？")
        self.assertEqual(out["source"], "llm-error")
        self.assertTrue(out["reply"])
        self.assertEqual(out["issues"], ["boom"])

    def test_36_fallback_on_rejected_output(self):
        eng = new_engine()
        bad = json.dumps({"reply": "作为一个AI，我无法回答", "emotion": "滴水不漏", "defense_delta": 0})
        llm = llm_adapter.LLMWitness(llm_adapter.MockClient([bad]), eng)
        out = llm.respond("当晚的排班表是谁排的？")
        self.assertEqual(out["source"], "llm-rejected")
        self.assertTrue(any("人设漂移" in i for i in out["issues"]))

    def test_37_llm_path_accepts_good_json(self):
        eng = new_engine()
        good = json.dumps({"reply": "排班是系统生成的，我不清楚细节", "emotion": "眼神闪烁", "defense_delta": -8})
        llm = llm_adapter.LLMWitness(llm_adapter.MockClient([good]), eng)
        out = llm.respond("当晚的排班表是谁排的？")
        self.assertEqual(out["source"], "llm")
        self.assertEqual(out["issues"], [])
        self.assertIn("系统生成", out["reply"])


# ---------------------------------------------------------------------------
# 本地服务
# ---------------------------------------------------------------------------
class TestServer(unittest.TestCase):
    def test_38_health_endpoint(self):
        srv = server_mod.ThreadingHTTPServer(("127.0.0.1", 0), server_mod.Handler)
        port = srv.server_address[1]
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        try:
            with urllib.request.urlopen("http://127.0.0.1:%d/api/health" % port, timeout=5) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            self.assertTrue(body["ok"])
            self.assertEqual(body["service"], "courtroom-bluff")
            with urllib.request.urlopen("http://127.0.0.1:%d/index.html" % port, timeout=5) as resp:
                html = resp.read().decode("utf-8")
            self.assertIn("破绽法庭", html)
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
