"""eval-set-builder 测试。运行：python tests.py"""
from __future__ import annotations

import csv
import io
import json
import pathlib
import unittest

from evalset import (DatasetSpec, Dimension, Level, audit, balance_report,
                     cohen_kappa, cohen_kappa_multi, coverage_gaps, dedupe,
                     fingerprint, krippendorff_alpha, leakage_check,
                     merge_annotations, near_duplicate_groups, normalize_text,
                     percent_agreement, split, stratified_sample,
                     to_csv_template, to_markdown, validate_submission)

ROOT = pathlib.Path(__file__).parent


def lvl(n, ex=None, ce=None):
    return Level(level=n, name=f"L{n}", definition=f"第 {n} 级的判定说明文字",
                 examples=ex or [f"正例{n}"], counter_examples=ce or [f"反例{n}"])


class TestSpec(unittest.TestCase):
    def make_valid(self) -> DatasetSpec:
        return DatasetSpec(
            name="t", version="1", task="判断文本是否违规", domain="内容安全",
            dimensions=[Dimension(key="v", name="违规", question="这段文本违规吗？",
                                  levels=[lvl(1), lvl(2)])],
            guidelines=["先看是否直接违规", "再看是否擦边"],
            out_of_scope=["不判断文采"], annotator_count=2)

    def test_valid_spec_passes(self):
        s = self.make_valid()
        self.assertEqual(s.validate(), [])
        self.assertTrue(s.is_valid())

    def test_missing_task(self):
        s = self.make_valid()
        s.task = ""
        self.assertTrue(any("task" in e for e in s.validate()))

    def test_levels_must_be_consecutive(self):
        s = self.make_valid()
        s.dimensions[0].levels = [lvl(1), lvl(3)]
        errs = s.validate()
        self.assertTrue(any("连续递增" in e for e in errs))

    def test_single_level_rejected(self):
        s = self.make_valid()
        s.dimensions[0].levels = [lvl(1)]
        self.assertTrue(any("至少要 2 个等级" in e for e in s.validate()))

    def test_level_needs_example(self):
        s = self.make_valid()
        s.dimensions[0].levels[0].examples = []
        self.assertTrue(any("正例" in e for e in s.validate()))

    def test_missing_out_of_scope(self):
        s = self.make_valid()
        s.out_of_scope = []
        self.assertTrue(any("out_of_scope" in e for e in s.validate()))

    def test_single_annotator_rejected(self):
        s = self.make_valid()
        s.annotator_count = 1
        self.assertTrue(any("annotator_count" in e for e in s.validate()))

    def test_duplicate_dimension_key(self):
        s = self.make_valid()
        d2 = Dimension(key="v", name="另一个", question="另一个问题吗？",
                       levels=[lvl(1), lvl(2)])
        s.dimensions.append(d2)
        self.assertTrue(any("key 重复" in e for e in s.validate()))

    def test_coverage_score(self):
        s = self.make_valid()
        c = s.coverage_score()
        self.assertEqual(c["passed"], c["total"])
        self.assertEqual(c["score"], 1.0)

    def test_coverage_penalises_no_counter_example(self):
        s = self.make_valid()
        for lv in s.dimensions[0].levels:
            lv.counter_examples = []          # 所有等级都没有反例
        c = s.coverage_score()
        self.assertLess(c["score"], 1.0)
        self.assertFalse(c["checks"]["有反例（防过度判定）"])

    def test_roundtrip(self):
        s = self.make_valid()
        p = ROOT / "out" / "_t_spec.json"
        p.parent.mkdir(exist_ok=True)
        s.save(p)
        s2 = DatasetSpec.load(p)
        self.assertEqual(s2.name, s.name)
        self.assertEqual(len(s2.dimensions), len(s.dimensions))
        self.assertEqual(s2.dimensions[0].levels[0].name, "L1")
        p.unlink()


class TestAgreement(unittest.TestCase):
    def test_perfect(self):
        a = ["1", "2", "3", "1"]
        r = cohen_kappa(a, a)
        self.assertEqual(r["kappa"], 1.0)
        self.assertEqual(r["po"], 1.0)

    def test_known_value(self):
        # 手算：10 条中 8 条一致（po=0.8）；两边边际各 5/5，pe=0.5；kappa=(0.8-0.5)/0.5=0.6
        a = ["x", "x", "y", "y", "x", "y", "x", "y", "x", "y"]
        b = ["x", "x", "y", "y", "y", "x", "x", "y", "x", "y"]
        r = cohen_kappa(a, b)
        self.assertAlmostEqual(r["po"], 0.8, places=2)
        self.assertAlmostEqual(r["pe"], 0.5, places=2)
        self.assertAlmostEqual(r["kappa"], 0.6, places=2)

    def test_all_same_label(self):
        r = cohen_kappa(["a"] * 5, ["a"] * 5)
        self.assertEqual(r["kappa"], 1.0)

    def test_length_mismatch_raises(self):
        with self.assertRaises(ValueError):
            cohen_kappa(["a"], ["a", "b"])

    def test_empty(self):
        r = cohen_kappa([], [])
        self.assertIsNone(r["kappa"])

    def test_interpretation_bands(self):
        from evalset import interpret
        self.assertIn("低于随机", interpret(-0.1))
        self.assertIn("极低", interpret(0.1))
        self.assertIn("偏低", interpret(0.3))
        self.assertIn("中等", interpret(0.5))
        self.assertIn("较高", interpret(0.7))
        self.assertIn("很高", interpret(0.9))

    def test_alpha_perfect(self):
        m = [["1", "1"], ["2", "2"], ["3", "3"]]
        self.assertEqual(krippendorff_alpha(m), 1.0)

    def test_alpha_total_disagreement(self):
        m = [["1", "2"], ["1", "2"], ["1", "2"]]
        self.assertLess(krippendorff_alpha(m), 0)

    def test_alpha_handles_missing(self):
        m = [["1", "1"], ["2", None], ["3", "3"]]
        a = krippendorff_alpha(m)
        self.assertIsNotNone(a)

    def test_percent(self):
        self.assertEqual(percent_agreement(["1", "2"], ["1", "2"]), 1.0)
        self.assertEqual(percent_agreement(["1", "2"], ["1", "1"]), 0.5)

    def test_multi_kappa(self):
        r = cohen_kappa_multi([["1", "2", "1"], ["1", "2", "3"]])
        self.assertEqual(len(r["pairs"]), 1)


class TestSampling(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(normalize_text("你好，世界！"), normalize_text("你好世界"))
        self.assertEqual(normalize_text("A B"), normalize_text("ab"))

    def test_fingerprint_stable(self):
        self.assertEqual(fingerprint("合同无效"), fingerprint(" 合同无效。 "))

    def test_dedupe(self):
        items = [{"text": "合同无效"}, {"text": "合同无效。"}, {"text": "另一条"}]
        r = dedupe(items)
        self.assertEqual(r["after"], 2)
        self.assertEqual(len(r["dropped"]), 1)

    def test_near_duplicate(self):
        items = [{"text": "依据民法典第五百八十五条违约金过高可请求减少"},
                 {"text": "依据民法典第五百八十五条，违约金过高的可请求减少"},
                 {"text": "完全无关的另外一句话内容"}]
        g = near_duplicate_groups(items, threshold=0.7)
        self.assertTrue(any(set(x) == {0, 1} for x in g))

    def test_stratified_keeps_all_labels(self):
        items = ([{"text": f"a{i}", "label": "x"} for i in range(90)]
                 + [{"text": f"b{i}", "label": "y"} for i in range(10)])
        pick = stratified_sample(items, "label", 20)
        self.assertEqual(len(pick), 20)
        self.assertEqual({p["label"] for p in pick}, {"x", "y"})

    def test_split_sizes(self):
        items = [{"text": f"t{i}", "label": "x" if i % 2 else "y"} for i in range(100)]
        sp = split(items, stratify_by="label")
        self.assertEqual(sum(sp["sizes"].values()), 100)
        self.assertGreater(sp["sizes"]["train"], sp["sizes"]["test"])

    def test_balance_report(self):
        items = [{"text": "a", "label": "x"}] * 9 + [{"text": "b", "label": "y"}]
        r = balance_report(items, "label")
        self.assertTrue(r["imbalance_warning"])
        self.assertEqual(r["max_share"], 0.9)


class TestAudit(unittest.TestCase):
    def rows(self, n=10, agree=True):
        out = []
        for i in range(n):
            out.append({"text": f"样本{i}", "label": "a" if i % 2 else "b",
                        "a1": "1" if i % 2 else "2",
                        "a2": ("1" if i % 2 else "2") if agree else "2"})
        return out

    def test_clean_passes(self):
        r = audit(self.rows(), "label", ("a1", "a2"))
        self.assertTrue(r["pass"])
        self.assertFalse(r["duplicates"]["groups"])

    def test_duplicate_detected(self):
        rows = self.rows()
        rows.append(dict(rows[0]))
        r = audit(rows, "label", ("a1", "a2"))
        self.assertFalse(r["pass"])
        self.assertGreater(r["duplicates"]["groups"], 0)

    def test_empty_dataset(self):
        r = audit([], "label")
        self.assertFalse(r["pass"])

    def test_single_label_warned(self):
        rows = [{"text": f"t{i}", "label": "same", "a1": "1", "a2": "1"} for i in range(5)]
        r = audit(rows, "label", ("a1", "a2"))
        self.assertTrue(any("同一个标签" in i for i in r["issues"]))

    def test_leakage_detected(self):
        train = [{"text": "甲"}, {"text": "乙"}]
        test = [{"text": "乙"}, {"text": "丙"}]
        r = leakage_check(train, test)
        self.assertEqual(r["exact_overlap"], 1)
        self.assertFalse(r["pass"])

    def test_no_leakage(self):
        r = leakage_check([{"text": "甲"}], [{"text": "乙"}])
        self.assertTrue(r["pass"])

    def test_coverage_gaps_found(self):
        rows = [{"citation": "1"}, {"citation": "1"}]
        r = coverage_gaps(rows, ["citation", "risk"], row_dims_key=None)
        self.assertFalse(r["pass"])
        self.assertIn("risk", r["uncovered_dims"])


class TestExport(unittest.TestCase):
    def spec(self):
        return DatasetSpec(
            name="导出测试", version="1", task="判断是否违规", domain="内容",
            dimensions=[Dimension(key="v", name="违规", question="违规吗？",
                                  levels=[lvl(1), lvl(2)])],
            guidelines=["规则一", "规则二"], out_of_scope=["不管排版"])

    def test_markdown_contains_sections(self):
        md = to_markdown(self.spec())
        for kw in ("任务", "维度", "判定规则", "不要自己加戏", "怎么提交"):
            self.assertIn(kw, md)

    def test_csv_template_has_bom_and_header(self):
        p = ROOT / "out" / "_t.csv"
        to_csv_template([{"id": "1", "text": "abc"}], self.spec(), p)
        raw = p.read_bytes()
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
        rows = list(csv.DictReader(io.StringIO(p.read_text(encoding="utf-8-sig"))))
        self.assertEqual(rows[0]["v"], "")
        p.unlink()

    def test_validate_submission_catches_errors(self):
        bad = [{"id": "1", "text": "x", "v": "9"}]
        r = validate_submission(bad, self.spec())
        self.assertFalse(r["pass"])
        self.assertTrue(any("非法" in e for e in r["errors"]))

    def test_validate_submission_missing_value(self):
        r = validate_submission([{"id": "1", "text": "x", "v": ""}], self.spec())
        self.assertTrue(any("未填" in e for e in r["errors"]))

    def test_validate_na_abuse_warns(self):
        s = self.spec()
        rows = [{"id": str(i), "text": "x", "v": "NA"} for i in range(10)]
        r = validate_submission(rows, s)
        self.assertTrue(any("NA" in w for w in r["warnings"]))

    def test_merge_annotations(self):
        p1 = ROOT / "out" / "_a.csv"
        p2 = ROOT / "out" / "_b.csv"
        p1.parent.mkdir(exist_ok=True)
        p1.write_text("id,text,v,note\n1,甲,1,\n", encoding="utf-8-sig")
        p2.write_text("id,text,v,note\n1,甲,2,偏严\n", encoding="utf-8-sig")
        merged = merge_annotations([("A", p1), ("B", p2)])
        self.assertEqual(merged[0]["v__A"], "1")
        self.assertEqual(merged[0]["v__B"], "2")
        self.assertEqual(merged[0]["note__B"], "偏严")
        p1.unlink(); p2.unlink()


class TestPipelineArtifacts(unittest.TestCase):
    def test_spec_file_valid(self):
        spec = DatasetSpec.load(ROOT / "specs" / "legal_qa_risk.json")
        self.assertEqual(spec.validate(), [])
        self.assertEqual(len(spec.dimensions), 4)
        self.assertEqual(spec.coverage_score()["score"], 1.0)

    def test_demo_rows_loadable(self):
        d = json.loads((ROOT / "data" / "demo_rows.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(d["rows"]), 72)
        self.assertEqual(d["_meta"]["source"], "synthetic-demo")

    def test_demo_has_disagreements(self):
        d = json.loads((ROOT / "data" / "demo_rows.json").read_text(encoding="utf-8"))
        n = sum(1 for r in d["rows"]
                if any(r[f"{dim}__A"] != r[f"{dim}__B"]
                       for dim in ("citation", "conclusion", "risk", "overreach")))
        self.assertGreater(n, 15, "演示数据应包含足量分歧，否则一致性指标不真实")


if __name__ == "__main__":
    unittest.main(verbosity=2)
