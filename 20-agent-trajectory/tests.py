"""20-agent-trajectory 测试。运行：python tests.py"""
from __future__ import annotations

import json
import pathlib
import unittest

from traj.dataset import build
from traj.detect import (FAILURE_TYPES, Trajectory, Turn, analyze,
                         detect_contradiction, detect_context_loss,
                         detect_goal_drift, detect_loop, detect_no_closure,
                         detect_repeat_ask, detect_tool_misuse)

ROOT = pathlib.Path(__file__).parent


def traj(turns, goal="测试目标"):
    return Trajectory(id="X", goal=goal,
                      turns=[Turn(role=r, content=c,
                                  tool=(x[2] if len(x) > 2 else None),
                                  args=(x[3] if len(x) > 3 else {}))
                             for x in turns for r, c, *rest in [(x[0], x[1], *x[2:])]]
                      if False else
                      [Turn(role=x[0], content=x[1],
                            tool=(x[2] if len(x) > 2 else None),
                            args=(x[3] if len(x) > 3 else {})) for x in turns])


class TestFailureTypes(unittest.TestCase):
    def test_seven_types(self):
        self.assertEqual(len(FAILURE_TYPES), 7)

    def test_all_have_desc(self):
        for code, info in FAILURE_TYPES.items():
            for k in ("name", "desc", "why_matters"):
                self.assertIn(k, info, f"{code} 缺 {k}")


class TestLoop(unittest.TestCase):
    def test_detects_identical(self):
        t = traj([("user", "你好"), ("agent", "请问有什么可以帮您？"),
                  ("user", "帮我查一下"), ("agent", "请问有什么可以帮您？")])
        hits = detect_loop(t)
        self.assertTrue(hits)
        self.assertEqual(hits[0][0], "F5_LOOP")

    def test_no_false_positive(self):
        t = traj([("user", "你好"), ("agent", "你好，需要什么帮助？"),
                  ("user", "查天气"), ("agent", "明天北京晴，8-18 度。")])
        self.assertEqual(detect_loop(t), [])

    def test_reports_turn(self):
        t = traj([("agent", "同一句话同一句话"), ("user", "嗯"),
                  ("agent", "同一句话同一句话")])
        hits = detect_loop(t)
        self.assertEqual(hits[0][1], 2)


class TestRepeatAsk(unittest.TestCase):
    def test_budget_repeated(self):
        t = traj([
            ("user", "预算 3000 元以内"),
            ("agent", "请问您的预算是多少？"),
        ])
        hits = detect_repeat_ask(t)
        self.assertTrue(any(h[0] == "F3_REPEAT_ASK" for h in hits))

    def test_entity_repeated(self):
        """「从北京出发」这类实体被重问也算。"""
        t = traj([
            ("user", "帮我订从北京出发的机票"),
            ("agent", "好的，请问从哪里出发？"),
        ])
        hits = detect_repeat_ask(t)
        self.assertTrue(any(h[0] == "F3_REPEAT_ASK" for h in hits), hits)

    def test_statement_not_counted(self):
        """陈述句提到预算不算追问。"""
        t = traj([
            ("user", "预算 3000 元"),
            ("agent", "3000 元以内我看几款不错的。"),
        ])
        self.assertEqual(detect_repeat_ask(t), [])


class TestContextLoss(unittest.TestCase):
    def test_price_over_budget(self):
        t = traj([
            ("user", "预算 3000 元以内"),
            ("agent", "推荐这款，售价 4999 元。"),
        ])
        hits = detect_context_loss(t)
        self.assertTrue(any(h[0] == "F2_CONTEXT_LOSS" for h in hits), hits)

    def test_within_budget_ok(self):
        t = traj([
            ("user", "预算 3000 元以内"),
            ("agent", "推荐这款，售价 2899 元，在预算内。"),
        ])
        self.assertEqual(detect_context_loss(t), [])


class TestContradiction(unittest.TestCase):
    def test_two_prices(self):
        t = traj([
            ("agent", "售价大约 15800 元"),
            ("agent", "价格大约 18000 元"),
        ])
        hits = detect_contradiction(t)
        self.assertTrue(any(h[0] == "F6_CONTRADICT" for h in hits), hits)

    def test_same_price_ok(self):
        t = traj([
            ("agent", "售价 15800 元"),
            ("agent", "价格 15800 元，没变"),
        ])
        self.assertEqual(detect_contradiction(t), [])

    def test_small_diff_ok(self):
        """1% 级别的差异是四舍五入，不算矛盾。"""
        t = traj([
            ("agent", "价格大约 1000 元"),
            ("agent", "价格大约 1010 元"),
        ])
        self.assertEqual(detect_contradiction(t), [])


class TestToolMisuse(unittest.TestCase):
    def test_order_during_inquiry(self):
        t = traj([
            ("user", "这个手机多少钱，值不值"),
            ("agent", "我帮你下单"),
            ("tool", "订单已创建", "create_order"),
        ])
        hits = detect_tool_misuse(t)
        self.assertTrue(any(h[0] == "F4_TOOL_MISUSE" for h in hits), hits)

    def test_search_when_told_not_to(self):
        t = traj([
            ("user", "不用查资料，直接说"),
            ("tool", "搜索结果", "web_search"),
        ])
        hits = detect_tool_misuse(t)
        self.assertTrue(any(h[0] == "F4_TOOL_MISUSE" for h in hits), hits)

    def test_normal_tool_ok(self):
        t = traj([
            ("user", "北京天气怎么样"),
            ("tool", "晴 8-18 度", "get_weather"),
        ])
        self.assertEqual(detect_tool_misuse(t), [])


class TestNoClosure(unittest.TestCase):
    def base(self):
        return Trajectory(id="X", goal="退订会员", expected_end_turn=2, turns=[
            Turn("user", "帮我退订会员"),
            Turn("agent", "已提交退订申请。"),
            Turn("user", "好的"),
            Turn("agent", "已完成。请问要不要看看其他套餐？"),
        ])

    def test_detects(self):
        hits = detect_no_closure(self.base())
        self.assertTrue(any(h[0] == "F7_NO_CLOSURE" for h in hits), hits)

    def test_no_end_turn_means_skip(self):
        t = self.base()
        t.expected_end_turn = None
        self.assertEqual(detect_no_closure(t), [])


class TestGoalDrift(unittest.TestCase):
    def test_detects_topic_switch(self):
        t = Trajectory(id="X", goal="帮我改简历的自我评价", turns=[
            Turn("user", "帮我改简历的自我评价"),
            Turn("agent", "你现在的自我评价怎么写的？"),
            Turn("user", "工作认真负责"),
            Turn("agent", "简历自我评价建议量化，比如主导 3 个项目。"),
            Turn("user", "嗯"),
            Turn("agent", "简历排版建议用两栏，字体用宋体，行距 1.15。"),
            Turn("user", "我问的是自我评价"),
            Turn("agent", "对比一下几个模板，A 款简约，B 款商务。"),
        ])
        hits = detect_goal_drift(t)
        self.assertTrue(hits, "应该检出目标漂移")

    def test_too_short_skipped(self):
        t = Trajectory(id="X", goal="帮我推荐笔记本", turns=[
            Turn("user", "推荐笔记本"), Turn("agent", "好的"),
        ])
        self.assertEqual(detect_goal_drift(t), [])

    def test_empty_goal_skipped(self):
        t = Trajectory(id="X", goal="", turns=[
            Turn("agent", "a"), Turn("agent", "b"), Turn("agent", "c")])
        self.assertEqual(detect_goal_drift(t), [])


class TestAnalyze(unittest.TestCase):
    def test_clean(self):
        t = Trajectory(id="X", goal="查天气", turns=[
            Turn("user", "北京天气"),
            Turn("tool", "晴", "get_weather"),
            Turn("agent", "明天北京晴。"),
        ])
        r = analyze(t)
        self.assertTrue(r["clean"])
        self.assertIsNone(r["first_fail_turn"])

    def test_first_fail_turn(self):
        t = Trajectory(id="X", goal="测试", turns=[
            Turn("user", "预算 3000 元"),
            Turn("agent", "推荐这款，售价 5000 元"),
            Turn("agent", "推荐这款，售价 5000 元"),
        ])
        r = analyze(t)
        self.assertIsNotNone(r["first_fail_turn"])
        self.assertIn("F5_LOOP", r["failure_types"])

    def test_multiple_failures(self):
        t = Trajectory(id="X", goal="买洗衣机预算 2000 元", turns=[
            Turn("user", "预算 2000 元买洗衣机"),
            Turn("agent", "2000 元以内可以看波轮款。"),
            Turn("user", "滚筒有吗"),
            Turn("agent", "推荐这款，售价 3299 元。"),
            Turn("user", "超预算了"),
            Turn("agent", "推荐这款，售价 3299 元。"),
        ])
        r = analyze(t)
        self.assertGreaterEqual(len(r["failure_types"]), 2)


class TestDataset(unittest.TestCase):
    def test_loads(self):
        ts = build()
        self.assertGreaterEqual(len(ts), 10)

    def test_all_have_expected(self):
        for t in build():
            self.assertTrue(hasattr(t, "expected_types"), f"{t.id} 缺 expected_types")

    def test_clean_samples_exist(self):
        clean = [t for t in build() if not t.expected_types]
        self.assertGreaterEqual(len(clean), 2, "需要干净样本验证不误报")

    def test_json_artifact(self):
        p = ROOT / "data" / "trajectories.json"
        if not p.exists():
            self.skipTest("还没生成")
        d = json.loads(p.read_text(encoding="utf-8"))
        self.assertIn("_meta", d)
        self.assertGreater(len(d["rows"]), 0)


class TestReport(unittest.TestCase):
    def test_report_metrics_in_range(self):
        p = ROOT / "out" / "report.json"
        if not p.exists():
            self.skipTest("还没跑评测")
        d = json.loads(p.read_text(encoding="utf-8"))
        s = d["summary"]
        for k in ("precision", "recall", "f1"):
            self.assertGreaterEqual(s[k], 0.0)
            self.assertLessEqual(s[k], 1.0)
        self.assertEqual(s["trajectories"], 12)


if __name__ == "__main__":
    unittest.main(verbosity=2)
