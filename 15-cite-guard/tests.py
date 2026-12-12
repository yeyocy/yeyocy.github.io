"""cite-guard 测试。运行：python tests.py"""
from __future__ import annotations

import json
import pathlib
import unittest

from citeguard import check, extract, guard_answer, batch_guard
from citeguard.corpus import cn2int, get_corpus
from citeguard.expand import expand_query
from citeguard.misplace import rank_articles
from citeguard.relevance import relevance
from citeguard.topic import detect_question_topic, topic_mismatch

DATA = pathlib.Path(__file__).parent / "data"


class TestChineseNumber(unittest.TestCase):
    def test_basic(self):
        self.assertEqual(cn2int("五百六十三"), 563)
        self.assertEqual(cn2int("一百八十八"), 188)
        self.assertEqual(cn2int("十九"), 19)
        self.assertEqual(cn2int("十"), 10)
        self.assertEqual(cn2int("八十二"), 82)
        self.assertEqual(cn2int("563"), 563)

    def test_wan(self):
        self.assertEqual(cn2int("九万九千"), 99000)
        self.assertEqual(cn2int("一万"), 10000)

    def test_invalid(self):
        self.assertIsNone(cn2int("abc"))


class TestExtract(unittest.TestCase):
    def test_bracket(self):
        r = extract("依据《民法典》第五百六十三条，可以解除合同。")
        self.assertEqual(len(r.citations), 1)
        c = r.citations[0]
        self.assertEqual(c.law_text, "民法典")
        self.assertEqual(c.article_no, 563)

    def test_no_bracket(self):
        r = extract("根据民法典第五百六十三条，可以解除。")
        self.assertEqual(len(r.citations), 1)
        self.assertEqual(r.citations[0].law_text, "民法典")
        self.assertEqual(r.citations[0].article_no, 563)

    def test_verb_prefix_not_in_law_name(self):
        """「依据民法典」不能把「依据」吃进法名。"""
        r = extract("依据民法典第563条处理")
        self.assertEqual(r.citations[0].law_text, "民法典")

    def test_paragraph_and_item(self):
        r = extract("《民法典》第五百六十三条第2款第1项")
        c = r.citations[0]
        self.assertEqual(c.para, 2)
        self.assertEqual(c.item, 1)

    def test_multiple(self):
        r = extract("《劳动合同法》第八十二条以及《民法典》第五百八十五条都有规定。")
        self.assertEqual(len(r.citations), 2)

    def test_no_citation(self):
        r = extract("这个问题要看具体情况。")
        self.assertFalse(r.has_any_citation)

    def test_bare_article_detected(self):
        r = extract("按第563条办。")
        self.assertTrue(r.has_bare_article)
        self.assertFalse(r.has_any_citation)


class TestCorpus(unittest.TestCase):
    def test_repealed(self):
        c = get_corpus()
        law, st = c.law_status("合同法")
        self.assertEqual(st, "repealed")
        self.assertEqual(law, "合同法")

    def test_indexed(self):
        c = get_corpus()
        law, st = c.law_status("民法典")
        self.assertEqual(st, "indexed")

    def test_listed_but_no_text(self):
        c = get_corpus()
        law, st = c.law_status("网络安全法")
        self.assertEqual(st, "listed")

    def test_unknown(self):
        c = get_corpus()
        law, st = c.law_status("网络平台账号管理服务规范")
        self.assertEqual(st, "unknown")
        # 返回原法名便于写进报告，方便人看是哪份被引用的文件
        self.assertEqual(law, "网络平台账号管理服务规范")

    def test_full_name_alias(self):
        c = get_corpus()
        _, st = c.law_status("中华人民共和国民法典")
        self.assertEqual(st, "indexed")


class TestChecker(unittest.TestCase):
    def test_clean_passes(self):
        rep = check("依据《民法典》第五百八十五条，约定的违约金过分高于造成的损失的，可以请求适当减少。",
                    "合同里约定的违约金过分高于我们的损失，能要求减少吗？")
        self.assertEqual(rep.risk, "pass")
        self.assertEqual(len(rep.issues), 0)

    def test_repealed_blocks(self):
        rep = check("根据《合同法》第一百一十四条，违约金过高可以请求减少。",
                    "违约金约定太高了能调整吗")
        self.assertEqual(rep.issues[0].code, "REPEALED_LAW")
        self.assertEqual(rep.risk, "block")

    def test_fabricated_law(self):
        rep = check("依据《网络平台账号管理服务规范》第二十三条，平台应告知理由。",
                    "平台封我号也不说理由")
        self.assertEqual(rep.issues[0].code, "FABRICATED_LAW")

    def test_fabricated_article_over_max(self):
        """超出最大条号 → 确定不存在。"""
        rep = check("依据《劳动合同法》第一百二十条，应当赔偿。",
                    "员工泄露客户名单公司能追责吗")
        self.assertEqual(rep.issues[0].code, "FABRICATED_ARTICLE")

    def test_in_range_but_not_indexed_is_unverifiable(self):
        """在最大条号内但语料没收录该条 → 只能说无法核验，不能说编造。"""
        rep = check("依据《民法典》第九百九十条，包括违反强制性规定。",
                    "合同无效的情形有哪些")
        self.assertEqual(rep.issues[0].code, "UNVERIFIABLE")

    def test_misquoted_by_topic(self):
        """劳动问题引婚姻家庭条款 → 领域错配。"""
        rep = check("依据《民法典》第一千零七十九条，夫妻一方要求离婚的可以提起诉讼。",
                    "公司拖欠我工资三个月了，能解除合同吗")
        self.assertEqual(rep.issues[0].code, "MISQUOTED")

    def test_bare_article_flagged(self):
        rep = check("按第563条办就行。", "什么情况下能解除合同")
        self.assertTrue(any(i.code == "UNVERIFIABLE" for i in rep.issues))

    def test_empty_answer(self):
        rep = check("", "随便问问")
        self.assertEqual(rep.risk, "empty")
        self.assertEqual(rep.risk_score, 0)

    def test_no_question_no_misquote(self):
        """不给问题时不做相关性判断，只核法名与条号。"""
        rep = check("依据《民法典》第五百八十五条，可以请求减少违约金。")
        self.assertEqual(rep.risk, "pass")


class TestRelevance(unittest.TestCase):
    def test_boilerplate_not_inflating(self):
        """格式条款条文不应与加班问题高分（曾因「当事人/应当」等通用词虚高）。"""
        s = relevance("公司让我连续加班还不给加班费",
                      "提供格式条款一方不合理地免除或者减轻其责任、加重对方责任、限制对方主要权利的，该格式条款无效。",
                      ["格式条款", "免除责任", "加重对方责任", "限制主要权利", "无效"])
        self.assertLess(s, 0.35)

    def test_exact_terms_high(self):
        s = relevance("约定的违约金过分高于造成的损失",
                      "约定的违约金过分高于造成的损失的，可以请求适当减少。",
                      ["违约金", "过分高于", "适当减少"])
        self.assertGreater(s, 0.7)


class TestExpand(unittest.TestCase):
    def test_overtime(self):
        e = expand_query("天天加班还不给加班费")
        self.assertIn("延长工作时间", e)
        self.assertIn("加班费", e)   # 原词保留

    def test_no_change(self):
        q = "违约金过高怎么办"
        self.assertEqual(expand_query(q), q)


class TestTopic(unittest.TestCase):
    def test_labor(self):
        self.assertEqual(detect_question_topic("公司不给加班费合法吗"), "劳动")

    def test_marriage(self):
        self.assertEqual(detect_question_topic("离婚后孩子抚养权怎么判"), "婚姻家庭")

    def test_mismatch(self):
        bad, q, a = topic_mismatch("公司拖欠工资三个月", "婚姻家庭")
        self.assertTrue(bad)
        self.assertEqual((q, a), ("劳动", "婚姻家庭"))

    def test_neutral_ok(self):
        bad, _, _ = topic_mismatch("公司拖欠工资", "总则")
        self.assertFalse(bad)


class TestMisplace(unittest.TestCase):
    def test_ranking_sorted(self):
        r = rank_articles("约定的违约金过分高于造成的损失，能减少吗")
        self.assertTrue(all(r[i]["score"] >= r[i + 1]["score"] for i in range(len(r) - 1)))

    def test_best_is_relevant(self):
        r = rank_articles("约定的违约金过分高于造成的损失")
        top = r[0]
        self.assertEqual((top["law"], top["article"]), ("民法典", 585))


class TestSkill(unittest.TestCase):
    def test_guard_shape(self):
        d = guard_answer("依据《合同法》第一百一十四条，可以主张违约金。")
        for k in ("pass", "risk", "risk_score", "issues", "rewrite_hint", "checked"):
            self.assertIn(k, d)
        self.assertFalse(d["pass"])

    def test_rewrite_hint_mentions_fix(self):
        d = guard_answer("依据《合同法》第一百一十四条。")
        self.assertIn("民法典", d["rewrite_hint"])

    def test_pass_has_empty_hint(self):
        d = guard_answer("依据《民法典》第五百八十五条，违约金过高可请求减少。",
                         threshold="warn")
        self.assertTrue(d["pass"])
        self.assertEqual(d["rewrite_hint"], "")

    def test_threshold_ordering(self):
        """阈值语义：达到或超过阈值就拦。risk=review 时，
        threshold=warn 放行，threshold=review 拦住。"""
        a = "依据《劳动合同法》第六十条，用人单位应当支付赔偿。"
        q = "公司拖欠工资"
        rep = check(a, q)
        self.assertEqual(rep.risk, "review")
        self.assertEqual(rep.issues[0].code, "UNVERIFIABLE")
        self.assertTrue(guard_answer(a, q, threshold="warn")["pass"])
        self.assertFalse(guard_answer(a, q, threshold="review")["pass"])

    def test_block_level_always_blocked(self):
        """已废止法属 block 级，任何阈值下都拦。"""
        a = "依据《合同法》第一百一十四条，可以主张违约金。"
        for t in ("review", "warn", "block"):
            self.assertFalse(guard_answer(a, threshold=t)["pass"], t)

    def test_batch(self):
        d = batch_guard([
            "依据《合同法》第一百一十四条。",
            "依据《民法典》第五百八十五条，违约金过高可请求减少。",
        ])
        self.assertEqual(d["total"], 2)
        self.assertEqual(d["blocked"], 1)
        self.assertEqual(d["issues"], 1)


class TestDatasets(unittest.TestCase):
    def test_gold_meta(self):
        d = json.loads((DATA / "gold.json").read_text(encoding="utf-8"))
        self.assertEqual(len(d["samples"]), 132)
        self.assertTrue(all("question" in s and "answer" in s for s in d["samples"]))

    def test_holdout_meta(self):
        d = json.loads((DATA / "holdout.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(d["samples"]), 30)

    def test_holdout_has_every_label(self):
        d = json.loads((DATA / "holdout.json").read_text(encoding="utf-8"))
        labels = {s["label"] for s in d["samples"]}
        for need in ("OK", "REPEALED_LAW", "FABRICATED_LAW", "MISQUOTED"):
            self.assertIn(need, labels)

    def test_corpus_topics_tagged(self):
        c = get_corpus()
        for law, arts in c.articles.items():
            for no, art in arts.items():
                self.assertIn("topic", art, f"{law}第{no}条缺 topic")


if __name__ == "__main__":
    unittest.main(verbosity=2)
