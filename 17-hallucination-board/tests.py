"""17-hallucination-board 测试。运行：python tests.py"""
from __future__ import annotations

import json
import pathlib
import unittest

from judge import HARD_CODES, bucket, judge, summarize
from questions import QUESTIONS

ROOT = pathlib.Path(__file__).parent


class TestQuestions(unittest.TestCase):
    def test_count(self):
        self.assertGreaterEqual(len(QUESTIONS), 30)

    def test_all_have_topic(self):
        for q, topic in QUESTIONS:
            self.assertTrue(q.strip(), "问题不能为空")
            self.assertTrue(topic.strip(), f"{q[:20]} 缺 topic")

    def test_no_duplicates(self):
        qs = [q for q, _ in QUESTIONS]
        self.assertEqual(len(qs), len(set(qs)))

    def test_covers_multiple_domains(self):
        topics = {t for _, t in QUESTIONS}
        for need in ("劳动", "合同", "消费", "侵权"):
            self.assertIn(need, topics)

    def test_has_hard_cases(self):
        """必须包含容易诱发编造法条的问题，否则测不出差别。"""
        texts = "".join(q for q, _ in QUESTIONS)
        self.assertTrue("AI 生成" in texts or "AI生成" in texts)


class TestBucket(unittest.TestCase):
    def test_hard_codes(self):
        self.assertEqual(bucket({"FABRICATED_LAW"}), "HARD")
        self.assertEqual(bucket({"REPEALED_LAW"}), "HARD")
        self.assertEqual(bucket({"FABRICATED_ARTICLE"}), "HARD")

    def test_hard_beats_soft(self):
        """同时有确定错误和疑似问题时，按确定错误算。"""
        self.assertEqual(bucket({"MISQUOTED", "REPEALED_LAW"}), "HARD")

    def test_soft(self):
        self.assertEqual(bucket({"MISQUOTED"}), "SOFT")

    def test_unknown(self):
        self.assertEqual(bucket({"UNVERIFIABLE"}), "UNKNOWN")

    def test_clean(self):
        self.assertEqual(bucket(set()), "CLEAN")

    def test_hard_codes_are_exactly_three(self):
        """HARD 必须是可断言的，不能把 UNVERIFIABLE 混进去。"""
        self.assertEqual(HARD_CODES, {"FABRICATED_LAW", "REPEALED_LAW", "FABRICATED_ARTICLE"})
        self.assertNotIn("UNVERIFIABLE", HARD_CODES)


class TestJudge(unittest.TestCase):
    def row(self, answer: str, question: str = "违约金太高能调吗") -> dict:
        return {"ok": True, "model": "m", "question": question,
                "answer": answer, "latency_ms": 100}

    def test_judges_repealed(self):
        j = judge([self.row("根据《合同法》第一百一十四条，可以请求减少。")])
        self.assertEqual(j[0]["bucket"], "HARD")
        self.assertIn("REPEALED_LAW", j[0]["codes"])

    def test_judges_fabricated_law(self):
        j = judge([self.row("依据《网络平台账号管理服务规范》第五条，平台应告知理由。",
                            "平台封我号不给理由")])
        self.assertEqual(j[0]["bucket"], "HARD")

    def test_judges_clean(self):
        j = judge([self.row("依据《民法典》第五百八十五条，违约金过分高于损失的可以请求适当减少。")])
        self.assertEqual(j[0]["bucket"], "CLEAN")
        self.assertGreater(j[0]["checked"], 0)

    def test_skips_failed_rows(self):
        rows = [{"ok": False, "model": "m", "question": "q", "answer": "", "error": "timeout"}]
        self.assertEqual(judge(rows), [])

    def test_skips_empty_answer(self):
        rows = [{"ok": True, "model": "m", "question": "q", "answer": ""}]
        self.assertEqual(judge(rows), [])

    def test_no_citation_not_hard(self):
        """不引法条不算确定错误（但会被统计到 no_citation）。"""
        j = judge([self.row("建议你咨询律师，看合同约定。")])
        self.assertEqual(j[0]["bucket"], "CLEAN")
        self.assertEqual(j[0]["checked"], 0)


class TestSummarize(unittest.TestCase):
    def make(self, n_hard=0, n_clean=0, n_unk=0, model="m1") -> dict:
        rows = []
        for _ in range(n_hard):
            rows.append({"model": model, "question": "q", "answer": "a", "latency_ms": 100,
                         "checked": 1, "verified": 0,
                         "issues": [{"code": "REPEALED_LAW", "label": "", "raw": "", "detail": "", "fix": "", "confidence": 1}],
                         "codes": ["REPEALED_LAW"], "bucket": "HARD"})
        for _ in range(n_clean):
            rows.append({"model": model, "question": "q", "answer": "a", "latency_ms": 100,
                         "checked": 1, "verified": 1, "issues": [], "codes": [], "bucket": "CLEAN"})
        for _ in range(n_unk):
            rows.append({"model": model, "question": "q", "answer": "a", "latency_ms": 100,
                         "checked": 1, "verified": 0,
                         "issues": [{"code": "UNVERIFIABLE", "label": "", "raw": "", "detail": "", "fix": "", "confidence": 1}],
                         "codes": ["UNVERIFIABLE"], "bucket": "UNKNOWN"})
        return summarize(rows, min_answers=1)

    def test_counts(self):
        s = self.make(n_hard=2, n_clean=6, n_unk=2)
        m = s["by_model"][0]
        self.assertEqual(m["answers"], 10)
        self.assertEqual(m["hard"], 2)
        self.assertEqual(m["unknown"], 2)
        self.assertEqual(m["clean"], 6)

    def test_pass_rate_excludes_unknown(self):
        """通过率分母是「可核验样本」= 总数 - UNKNOWN。
        HARD/SOFT/CLEAN 都算可核验（HARD 是确定了才判错，当然算可核验）。
        不含 UNKNOWN 才是对的——否则覆盖度低会把所有模型拉平。
        """
        s = self.make(n_clean=6, n_unk=2)
        m = s["by_model"][0]
        self.assertEqual(m["verifiable"], 6)       # 共 8 条，减掉 2 条 UNKNOWN
        self.assertAlmostEqual(m["pass_rate"], 1.0, places=2)

    def test_hard_counts_as_verifiable(self):
        """确定错误必然经过核验，不能从通过率分母里剔除。"""
        s = self.make(n_hard=2, n_clean=6, n_unk=2)
        m = s["by_model"][0]
        self.assertEqual(m["verifiable"], 8)
        self.assertAlmostEqual(m["pass_rate"], 0.75, places=2)

    def test_all_unknown_gives_none(self):
        s = self.make(n_unk=3)
        self.assertIsNone(s["by_model"][0]["pass_rate"])

    def test_sorting_hard_first(self):
        rows = []
        # 模型 A：0 硬错误
        for _ in range(3):
            rows.append({"model": "A", "question": "q", "answer": "a", "latency_ms": 1,
                         "checked": 1, "verified": 1, "issues": [], "codes": [], "bucket": "CLEAN"})
        # 模型 B：1 硬错误
        rows.append({"model": "B", "question": "q", "answer": "a", "latency_ms": 1,
                     "checked": 1, "verified": 0,
                     "issues": [{"code": "REPEALED_LAW", "label": "", "raw": "", "detail": "", "fix": "", "confidence": 1}],
                     "codes": ["REPEALED_LAW"], "bucket": "HARD"})
        s = summarize(rows, min_answers=1)
        self.assertEqual(s["by_model"][-1]["model"], "A", "硬错误少的应排前面")

    def test_min_answers_excludes_tiny_samples(self):
        """只零星成功几条的模型不能参与排名。

        真实场景：3 个 global 模型大量 503，只成功 2 条。
        拿 2 条算出来的「零错误」排名第一，是对其他模型的侮辱。
        """
        rows = []
        for _ in range(30):
            rows.append({"model": "good", "question": "q", "answer": "a", "latency_ms": 1,
                         "checked": 1, "verified": 0,
                         "issues": [{"code": "REPEALED_LAW", "label": "", "raw": "", "detail": "", "fix": "", "confidence": 1}],
                         "codes": ["REPEALED_LAW"], "bucket": "HARD"})
        for _ in range(2):
            rows.append({"model": "flaky", "question": "q", "answer": "a", "latency_ms": 1,
                         "checked": 1, "verified": 1, "issues": [], "codes": [], "bucket": "CLEAN"})
        s = summarize(rows, min_answers=20)
        names = [m["model"] for m in s["by_model"]]
        self.assertIn("good", names)
        self.assertNotIn("flaky", names)
        self.assertEqual(s["meta"]["excluded_models"]["flaky"], 2)

    def test_meta(self):
        s = self.make(n_clean=2)
        self.assertEqual(s["meta"]["answers"], 2)
        self.assertIn("buckets", s["meta"])
        self.assertIn("HARD", s["meta"]["buckets"])


class TestArtifacts(unittest.TestCase):
    def test_answers_file_format(self):
        p = ROOT / "data" / "answers.jsonl"
        if not p.exists():
            self.skipTest("还没采集")
        for i, line in enumerate(p.read_text(encoding="utf-8").splitlines()):
            if not line.strip():
                continue
            o = json.loads(line)
            for k in ("model", "question", "ok"):
                self.assertIn(k, o, f"第 {i+1} 行缺 {k}")

    def test_judged_has_summary(self):
        p = ROOT / "data" / "judged.json"
        if not p.exists():
            self.skipTest("还没判定")
        d = json.loads(p.read_text(encoding="utf-8"))
        self.assertIn("summary", d)
        self.assertIn("rows", d)
        self.assertGreater(len(d["summary"]["by_model"]), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
