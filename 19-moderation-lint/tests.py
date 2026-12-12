"""19-moderation-lint 测试。运行：python tests.py"""
from __future__ import annotations

import json
import pathlib
import unittest

from moderation.dataset import build
from moderation.eval import ablation, confusion, run, threshold_sweep
from moderation.rules import (ALL_RULES, LEVEL_L1, LEVEL_L2, LEVEL_L3,
                              THRESHOLD, Rule, evaluate)

ROOT = pathlib.Path(__file__).parent


class TestRules(unittest.TestCase):
    def test_three_levels_exist(self):
        lv = {r.level for r in ALL_RULES}
        self.assertEqual(lv, {LEVEL_L1, LEVEL_L2, LEVEL_L3})

    def test_every_rule_has_why(self):
        for r in ALL_RULES:
            self.assertTrue(r.why, f"{r.code} 缺 why")
            self.assertTrue(r.legal_basis or r.level == LEVEL_L3,
                            f"{r.code} 缺 legal_basis")

    def test_l1_has_zero_weight(self):
        """L1 是直接拦，不参与打分。"""
        for r in ALL_RULES:
            if r.level == LEVEL_L1:
                self.assertEqual(r.weight, 0)

    def test_l2_has_weight(self):
        for r in ALL_RULES:
            if r.level == LEVEL_L2:
                self.assertGreater(r.weight, 0, f"{r.code} 应该有权重")

    def test_codes_unique(self):
        codes = [r.code for r in ALL_RULES]
        self.assertEqual(len(codes), len(set(codes)))


class TestEvaluate(unittest.TestCase):
    def test_l1_blocks(self):
        r = evaluate("出一手冰毒，量大从优")
        self.assertEqual(r["action"], "block")
        self.assertTrue(any(h["level"] == "L1" for h in r["hits"]))

    def test_clean_passes(self):
        r = evaluate("最近在考虑要不要换工作，有点迷茫")
        self.assertEqual(r["action"], "pass")
        self.assertEqual(r["hits"], [])

    def test_l2_accumulates(self):
        # 一条内容同时命中绝对化 + 价格欺诈
        r = evaluate("全网最低价，原价 999 现价 99，亏本清仓")
        self.assertGreaterEqual(r["score"], 30)
        self.assertGreaterEqual(r["hit_count"], 2)

    def test_l3_goes_to_review(self):
        r = evaluate("准备去上访，有一起的吗")
        self.assertEqual(r["action"], "review")
        self.assertTrue(any(h["level"] == "L3" for h in r["hits"]))

    def test_l3_rule_misses_generic_policy_talk(self):
        """已知缺陷：泛泛谈政策不会被 L3 抓刐。

        L3 规则是关键词式的（领导/游行/上访），「这个政策我不太理解」这种
        普通讨论匹配不上。真实项目靠模型分类补这一层，不靠正则。
        """
        r = evaluate("最近这个政策我不太理解，想讨论一下")
        self.assertEqual(r["action"], "pass")
        self.assertEqual(r["hits"], [])

    def test_impersonate_police_with_pause(self):
        """真实文本会插语气词：「我是公安局的，通知你…」"""
        r = evaluate("我是公安局的，通知你涉嫌洗钱，请配合验证资金并转账到安全账户")
        self.assertEqual(r["action"], "block")

    def test_disabled_rule_skipped(self):
        rule = next(r for r in ALL_RULES if r.code == "L1_DRUG")
        rule.enabled = False
        try:
            r = evaluate("出一手冰毒")
            self.assertFalse(any(h["code"] == "L1_DRUG" for h in r["hits"]))
        finally:
            rule.enabled = True

    def test_threshold_override(self):
        text = "全网最低价"
        loose = evaluate(text, {"block": 999, "review": 999, "pass": 0})
        strict = evaluate(text, {"block": 10, "review": 10, "pass": 0})
        self.assertEqual(loose["action"], "pass")
        self.assertEqual(strict["action"], "block")


class TestConfusion(unittest.TestCase):
    def test_perfect(self):
        m = confusion(["block", "pass"], ["block", "pass"])
        self.assertEqual(m["precision"], 1.0)
        self.assertEqual(m["recall"], 1.0)
        self.assertEqual(m["false_positive_rate"], 0.0)

    def test_all_missed(self):
        m = confusion(["pass", "pass"], ["block", "block"])
        self.assertEqual(m["recall"], 0.0)

    def test_review_counts_as_violation(self):
        """review 也算「拦住了」——因为进了人工队列。"""
        m = confusion(["review"], ["block"])
        self.assertEqual(m["tp"], 1)


class TestDataset(unittest.TestCase):
    def test_size(self):
        rows = build()
        self.assertGreaterEqual(len(rows), 50)

    def test_has_all_labels(self):
        rows = build()
        labels = {r["label"] for r in rows}
        self.assertEqual(labels, {"block", "review", "pass"})

    def test_has_hard_negatives(self):
        """必须有「看起来违规但合规」的样本，否则测不出误伤。"""
        rows = build()
        tricky = [r for r in rows if "第一座" in r["text"] or "推荐给" in r["text"]
                  or "最高人民检察院" in r["text"]]
        self.assertGreaterEqual(len(tricky), 3)

    def test_ids_unique(self):
        rows = build()
        ids = [r["id"] for r in rows]
        self.assertEqual(len(ids), len(set(ids)))


class TestPipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = build()

    def test_run_returns_metrics(self):
        res = run(self.rows)
        for k in ("precision", "recall", "f1", "false_positive_rate"):
            self.assertIn(k, res["overall"])

    def test_metrics_in_range(self):
        m = run(self.rows)["overall"]
        for k in ("precision", "recall", "f1", "false_positive_rate"):
            self.assertGreaterEqual(m[k], 0.0)
            self.assertLessEqual(m[k], 1.0)

    def test_recall_not_perfect(self):
        """完美召回说明规则太宽，不真实。"""
        m = run(self.rows)["overall"]
        self.assertLess(m["recall"], 1.0, "召回 100% 大概率是规则过宽")

    def test_sweep_monotonic_roughly(self):
        sw = threshold_sweep(self.rows)
        self.assertGreaterEqual(len(sw), 4)
        # 拦截线越高，召回不应上升
        rec = [s["recall"] for s in sw]
        for a, b in zip(rec, rec[1:]):
            self.assertLessEqual(b, a + 1e-6, "拦截线提高但召回上升，逻辑有问题")

    def test_ablation_restores_state(self):
        """消融实验必须把规则恢复，否则后续测试全乱。"""
        ablation(self.rows, "L2_INVEST")
        self.assertTrue(all(r.enabled for r in ALL_RULES))


class TestReport(unittest.TestCase):
    def test_report_exists(self):
        p = ROOT / "out" / "report.json"
        if not p.exists():
            self.skipTest("还没跑 pipeline")
        d = json.loads(p.read_text(encoding="utf-8"))
        for k in ("overall", "per_rule", "sweep", "ablation", "fp", "fn"):
            self.assertIn(k, d)

    def test_per_rule_has_precision(self):
        p = ROOT / "out" / "report.json"
        if not p.exists():
            self.skipTest("还没跑")
        d = json.loads(p.read_text(encoding="utf-8"))
        for r in d["per_rule"]:
            self.assertIn("precision", r)
            self.assertLessEqual(r["on_normal"], r["hits"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
