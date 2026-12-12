# -*- coding: utf-8 -*-
"""HookLab 单元测试：>= 30 项，含隐私/禁词零泄漏与跨语言一致性。

    python -W default tests.py         # 全部跑（必须 0 失败 0 警告）
    python -W default tests.py -v      # 看每条用例名

测试分七组：
  [数据]   60 + 12 的规模、垂类配比、标注自洽、无重复
  [特征]   6 负向 / 6 正向逐条触发、上下文边界、D05/D06 的窗口约束
  [仿真]   31 点、单调不增、上下界、4 平台差异、断崖落在对的窗口
  [改装]   4 种确定性、正文不丢、Lift 与收益公式自洽
  [分镜]   4–6 镜、时间连续、双语 Prompt 完整
  [评测]   报告与重算一致、阈值达标、eval_report.js 与 json 逐字节一致
  [铁律]   隐私零泄漏、禁词、无外链、跨语言对齐、截图真实、本地服务探活
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
import unittest
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

from hooklab import analyzer as A          # noqa: E402
from hooklab import remixer as RX          # noqa: E402
from hooklab import rules as R             # noqa: E402
from hooklab import storyboard as SB       # noqa: E402

DATA = os.path.join(ROOT, "data")
WEB = os.path.join(ROOT, "web")


def load(name: str) -> dict:
    with open(os.path.join(DATA, name), "r", encoding="utf-8") as fh:
        return json.load(fh)


def read_js_payload(name: str) -> dict:
    with open(os.path.join(WEB, name), "r", encoding="utf-8") as fh:
        raw = fh.read()
    return json.loads(raw[raw.index("return ") + len("return "):raw.rindex(";\n}")])


# ---------------------------------------------------------------------------
# [数据]
# ---------------------------------------------------------------------------
class TestData(unittest.TestCase):
    def test_files_parse_and_sizes(self):
        main = load("scripts_60.json")
        hold = load("holdout_12.json")
        self.assertEqual(len(main["samples"]), 60)
        self.assertEqual(len(hold["samples"]), 12)
        self.assertEqual(main["meta"]["high"], 30)
        self.assertEqual(main["meta"]["low"], 30)

    def test_vertical_split(self):
        rows = load("scripts_60.json")["samples"]
        counts = {}
        for r in rows:
            counts.setdefault(r["vertical_key"], {"high": 0, "low": 0})
            counts[r["vertical_key"]][r["label"]] += 1
        self.assertEqual(counts["drama"], {"high": 8, "low": 7})
        self.assertEqual(counts["tech"], {"high": 6, "low": 6})
        self.assertEqual(counts["retro"], {"high": 6, "low": 6})
        self.assertEqual(counts["knowledge"], {"high": 6, "low": 5})
        self.assertEqual(counts["ecom"], {"high": 4, "low": 6})

    def test_no_duplicate_texts(self):
        rows = load("scripts_60.json")["samples"] + load("holdout_12.json")["samples"]
        texts = [r["text"] for r in rows]
        self.assertEqual(len(set(texts)), len(texts))
        ids = [r["id"] for r in rows]
        self.assertEqual(len(set(ids)), len(ids))

    def test_labels_are_consistent_with_structure(self):
        """低留存稿结尾必须真的没有 CTA；高留存稿必须有——标注不能自相矛盾。"""
        rows = load("scripts_60.json")["samples"] + load("holdout_12.json")["samples"]
        for r in rows:
            n = len(r["text"])
            tail = r["text"][n - (n * 350 // 1000):]
            has_cta = any(tok in tail for tok in R.CTA_TOKENS)
            if r["label"] == "high":
                self.assertTrue(has_cta, "%s 是高留存却没有结尾钩子" % r["id"])
            elif "D06" in (r.get("expected_drops") or []):
                self.assertFalse(has_cta, "%s 标注 D06 却有 CTA" % r["id"])

    def test_presets_cover_both_directions(self):
        highs = [p for p in R.PRESETS if p["expect"] == "high"]
        lows = [p for p in R.PRESETS if p["expect"] == "low"]
        self.assertEqual((len(highs), len(lows)), (4, 2))
        for p in R.PRESETS:
            res = A.analyze(p["text"], p["platform"])
            self.assertEqual(res["scores"]["label"], p["expect"],
                             "%s 期望 %s，实际 %s" % (p["id"], p["expect"], res["scores"]["label"]))

    def test_no_non_bmp_chars(self):
        """非 BMP 字符会让 Python len 与 JS length 不等——数据集里一个都不许有。"""
        rows = load("scripts_60.json")["samples"] + load("holdout_12.json")["samples"]
        for r in rows:
            for ch in r["text"]:
                self.assertLessEqual(ord(ch), 0xFFFF, "%s 含非 BMP 字符" % r["id"])


# ---------------------------------------------------------------------------
# [特征]
# ---------------------------------------------------------------------------
class TestFeatures(unittest.TestCase):
    def test_rule_table_shape(self):
        self.assertEqual(len(R.NEGATIVES), 6)
        self.assertEqual(len(R.POSITIVES), 6)
        self.assertEqual(len({r["code"] for r in R.NEGATIVES}), 6)
        self.assertEqual(len({r["code"] for r in R.POSITIVES}), 6)
        for r in R.NEGATIVES:
            self.assertIsInstance(r["weight"], int)
            self.assertIn(r["scope"], ("window", "script", "early"))
        for r in R.POSITIVES:
            self.assertIsInstance(r["weight"], int)

    def test_each_negative_fires_on_its_own_trigger(self):
        cases = {
            "D01": "大家好，我是老王，今天想跟大家聊聊我的想法。\n第二句才开始说正事，但正事也没说清楚。",
            "D02": "关于这件事我想分享一些我的感受和看法。\n然后呢就是各种各样的想法都有，比较杂乱。",
            "D03": "这款产品采用不锈钢内胆，容量五百。\n它的保温效果不错。\n价格是 129 元。",
            "D05": "点击下方链接下单，优惠券限时立减。\n我第三句才开始讲产品好不好用。",
        }
        for code, text in cases.items():
            res = A.analyze(text, "kuaishou")
            got = [h["code"] for h in res["negatives"]]
            self.assertIn(code, got, "%s 没在「%s」上触发，实际 %s" % (code, text[:14], got))

    def test_d06_fires_only_when_tail_has_no_cta(self):
        no_cta = "婚礼进行到一半，婆婆把红酒泼在我婚纱上。\n我说这房子是我妈买的，全款。\n全场没人说话。\n他脸白了。\n谢谢大家的观看。"
        with_cta = no_cta.replace("谢谢大家的观看。", "下集我把婚退了，评论区扣 1。")
        self.assertIn("D06", [h["code"] for h in A.analyze(no_cta)["negatives"]])
        self.assertNotIn("D06", [h["code"] for h in A.analyze(with_cta)["negatives"]])

    def test_d05_ignores_late_hard_sell(self):
        """15 秒之后的「购买链接」不算过早暴露——只罚前 15 秒。"""
        early = "点击下方链接下单。\n这款杯子容量五百毫升。\n它的内胆是不锈钢。\n保温十二小时。\n价格一百二十九。"
        res = A.analyze(early)
        self.assertIn("D05", [h["code"] for h in res["negatives"]])
        self.assertEqual([h["window"] for h in res["negatives"] if h["code"] == "D05"][0], 0)
        late = ("这款杯子容量五百毫升，内胆是不锈钢，保温十二小时，价格一百二十九元。"
                "我用了三个月，保温依然稳定。\n它的杯盖密封做得不错。\n颜色有三种可选。\n"
                "购买链接放在下方，需要的自取。")
        res2 = A.analyze(late)
        self.assertNotIn("D05", [h["code"] for h in res2["negatives"]])

    def test_four_boosters_detected(self):
        text = "这台手机我摔了三次，屏幕没碎。\n但是主摄从 1 英寸砍到 1/1.3。\n你猜为什么？\n下集拆给你看，评论区扣 1。"
        res = A.analyze(text, "douyin")
        codes = [h["code"] for h in res["positives"]]
        for code in ("B01", "B02", "B03", "B04", "B05"):
            self.assertIn(code, codes, "%s 未命中，实际 %s" % (code, codes))

    def test_b06_short_sentence(self):
        short = "我摔了三次。屏没碎。人先傻了。下集拆开看。"
        long_one = "我今天想跟大家完整地讲述一下我这一段时间以来在使用这款产品的过程当中所遇到的全部问题。"
        self.assertIn("B06", [h["code"] for h in A.analyze(short)["positives"]])
        self.assertNotIn("B06", [h["code"] for h in A.analyze(long_one)["positives"]])

    def test_d02_requires_absence_of_concrete(self):
        abstract = "关于这个话题我想说几句，其实也没有特别准备什么内容。"
        concrete = "婚礼进行到一半，红酒泼在我婚纱上，全场三十桌没人说话。"
        self.assertIn("D02", [h["code"] for h in A.analyze(abstract)["negatives"]])
        self.assertNotIn("D02", [h["code"] for h in A.analyze(concrete)["negatives"]])

    def test_spans_stay_inside_text(self):
        for p in R.PRESETS:
            res = A.analyze(p["text"], p["platform"])
            for m in res["marks"]:
                self.assertLess(m["s"], m["e"])
                self.assertLessEqual(m["e"], len(p["text"]))
            for h in res["negatives"] + res["positives"]:
                for s, e in h["spans"]:
                    self.assertGreaterEqual(s, 0)
                    self.assertLessEqual(e, len(p["text"]))
                    self.assertLess(s, e)


# ---------------------------------------------------------------------------
# [仿真]
# ---------------------------------------------------------------------------
class TestSimulation(unittest.TestCase):
    def test_curve_shape(self):
        for p in R.PLATFORMS:
            curve = R.build_baseline(p["anchors"])
            self.assertEqual(len(curve), 31)
            self.assertEqual(curve[0], 1000)
            for t in range(1, 31):
                self.assertLessEqual(curve[t], curve[t - 1], "%s 在 %ds 反弹了" % (p["key"], t))

    def test_platform_baselines_differ(self):
        b = {p["key"]: R.build_baseline(p["anchors"]) for p in R.PLATFORMS}
        self.assertEqual(len({tuple(v) for v in b.values()}), 4)
        self.assertGreater(b["bilibili"][15], b["douyin"][15], "B站 15s 留存应高于抖音信息流")

    def test_retention_monotonic_and_bounded(self):
        for p in R.PRESETS:
            for plat in R.PLATFORMS:
                c = A.analyze(p["text"], plat["key"])["retention_pm"]
                self.assertEqual(len(c), 31)
                self.assertEqual(c[0], 1000)
                for t in range(1, 31):
                    self.assertLessEqual(c[t], c[t - 1])
                    self.assertGreaterEqual(c[t], R.SIM["floor_pm"])
                    self.assertLessEqual(c[t], 1000)

    def test_high_beats_low_on_same_platform(self):
        for plat in ("kuaishou", "douyin", "xhs", "bilibili"):
            hi = A.analyze(R.PRESETS[0]["text"], plat)["retention_pm"][3]
            lo = A.analyze(R.PRESETS[4]["text"], plat)["retention_pm"][3]
            self.assertGreater(hi, lo + 200, "%s 上高留存没有明显高于低留存" % plat)

    def test_cliff_lands_in_its_window(self):
        res = A.analyze(R.PRESETS[4]["text"], "douyin")
        self.assertTrue(res["cliffs"], "反面教材必须能定位到断崖")
        for c in res["cliffs"]:
            self.assertEqual(c["t"], R.WINDOWS[c["window"]]["cliff_sec"])
            self.assertGreater(c["drop_pp"], 0)

    def test_metrics_consistent(self):
        res = A.analyze(R.PRESETS[1]["text"], "kuaishou")
        m = res["metrics"]
        self.assertAlmostEqual(m["retention_3s"], res["retention_pm"][3] / 1000.0, places=9)
        self.assertAlmostEqual(m["retention_15s"], res["retention_pm"][15] / 1000.0, places=9)
        self.assertAlmostEqual(m["completion_30s"], res["retention_pm"][30] / 1000.0, places=9)
        self.assertAlmostEqual(m["sum_pm"], sum(res["retention_pm"][1:31]))
        self.assertAlmostEqual(m["eff_vv_rate"], m["sum_pm"] / 30000.0, places=12)

    def test_edge_inputs_do_not_crash(self):
        for text in ("", "   ", "\n\n", "看", "。。。", "12345", "大家好"):
            res = A.analyze(text)
            self.assertIn(res["scores"]["label"], ("high", "low"))
            self.assertEqual(len(res["retention_pm"]), 31)
            self.assertEqual(sum(1 for v in res["retention_pm"] if 0 <= v <= 1000), 31)


# ---------------------------------------------------------------------------
# [改装]
# ---------------------------------------------------------------------------
class TestRemix(unittest.TestCase):
    def test_four_variants_deterministic(self):
        text = R.PRESETS[5]["text"]
        a = RX.remix_all(text, "kuaishou")
        b = RX.remix_all(text, "kuaishou")
        self.assertEqual([v["code"] for v in a["variants"]], ["A", "B", "C", "D"])
        for va, vb in zip(a["variants"], b["variants"]):
            self.assertEqual(va["text"], vb["text"])
            self.assertEqual(va["gains"], vb["gains"])

    def test_body_is_preserved(self):
        """改装只替换开场：原稿的正文句子必须还在。"""
        text = R.PRESETS[5]["text"]
        segs = [s for s in A.split_segments(text) if s["chars"] > 6]
        for v in RX.remix_all(text, "kuaishou")["variants"]:
            kept = sum(1 for s in segs[1:] if s["text"].strip()[:8] in v["text"])
            self.assertGreaterEqual(kept, len(segs) - 2, "%s 把正文弄丢了" % v["code"])

    def test_bad_script_gets_positive_lift(self):
        rx = RX.remix_all(R.PRESETS[4]["text"], "kuaishou")
        best = rx["best"]
        var = [v for v in rx["variants"] if v["code"] == best][0]
        self.assertGreater(var["gains"]["d3_pp"], 5.0, "水稿改装后 3s 留存必须明显提升")
        self.assertGreater(var["gains"]["d_rev"], 0)

    def test_revenue_formula_is_auditable(self):
        v = RX.remix_one(R.PRESETS[5]["text"], "B", "kuaishou")
        price = v["platform"]["rev_per_1k"]
        self.assertAlmostEqual(v["after"]["rev"], v["after"]["eff_vv"] * price / 1000.0, places=9)
        self.assertAlmostEqual(v["after"]["eff_vv"], 100000 * v["after"]["eff_vv_rate"], places=9)

    def test_gains_match_curves(self):
        for code in ("A", "B", "C", "D"):
            v = RX.remix_one(R.PRESETS[5]["text"], code, "douyin")
            expect = (v["after"]["retention_pm"][3] - v["before"]["retention_pm"][3]) / 10.0
            self.assertAlmostEqual(v["gains"]["d3_pp"], expect, places=9)
            self.assertEqual(len(v["after"]["retention_pm"]), 31)


# ---------------------------------------------------------------------------
# [分镜]
# ---------------------------------------------------------------------------
class TestStoryboard(unittest.TestCase):
    def test_shot_count_in_range(self):
        for p in R.PRESETS:
            board = SB.compile_storyboard(p["text"], p["platform"])
            self.assertGreaterEqual(board["n"], R.SHOT_MIN, "%s 分镜太少" % p["id"])
            self.assertLessEqual(board["n"], R.SHOT_MAX, "%s 分镜太多" % p["id"])

    def test_times_are_monotonic(self):
        board = SB.compile_storyboard(R.PRESETS[0]["text"], "kuaishou")
        prev = -1.0
        for shot in board["shots"]:
            t0 = float(shot["t0"])
            t1 = float(shot["t1"])
            self.assertGreater(t1, t0)
            self.assertGreaterEqual(t0, prev - 1e-9)
            prev = t1
            self.assertGreater(float(shot["dur"]), 0)

    def test_prompts_are_complete(self):
        board = SB.compile_storyboard(R.PRESETS[2]["text"], "kuaishou")
        for shot in board["shots"]:
            self.assertIn("9:16", shot["prompt_zh"])
            self.assertIn("Vertical 9:16", shot["prompt_en"])
            self.assertIn("seconds", shot["prompt_en"])
            self.assertNotIn("{", shot["prompt_zh"], "Prompt 模板没替换干净")
            self.assertNotIn("{", shot["prompt_en"])
            self.assertTrue(shot["subject"])
            self.assertTrue(shot["line"])
        self.assertIn("Shot 1", board["prompt_en"])

    def test_short_text_still_produces_shots(self):
        for text in ("看这里。", "第一句。第二句。", "大家好。"):
            board = SB.compile_storyboard(text, "douyin")
            self.assertGreaterEqual(board["n"], 1)
            for shot in board["shots"]:
                self.assertTrue(shot["prompt_zh"])


# ---------------------------------------------------------------------------
# [评测]
# ---------------------------------------------------------------------------
class TestEval(unittest.TestCase):
    def test_report_matches_recompute(self):
        path = os.path.join(WEB, "eval_report.json")
        self.assertTrue(os.path.isfile(path), "先跑 python eval.py")
        with open(path, "r", encoding="utf-8") as fh:
            rep = json.load(fh)
        rows = load("scripts_60.json")["samples"]
        ok = 0
        for r in rows:
            if A.analyze(r["text"], "kuaishou")["scores"]["label"] == r["label"]:
                ok += 1
        self.assertAlmostEqual(rep["main"]["accuracy"], round(ok / len(rows), 4), places=4)
        self.assertEqual(rep["main"]["n"], 60)
        self.assertEqual(rep["holdout"]["n"], 12)

    def test_thresholds_met(self):
        with open(os.path.join(WEB, "eval_report.json"), "r", encoding="utf-8") as fh:
            rep = json.load(fh)
        self.assertGreaterEqual(rep["main"]["accuracy"], 0.90)
        self.assertGreaterEqual(rep["main"]["spearman"], 0.75)
        self.assertGreaterEqual(rep["main"]["cliff_recall"], 0.80)
        for a in rep["assertions"]:
            self.assertTrue(a["pass"], "断言未通过：%s" % a["label"])

    def test_eval_js_equals_json(self):
        with open(os.path.join(WEB, "eval_report.json"), "r", encoding="utf-8") as fh:
            want = json.load(fh)
        self.assertEqual(read_js_payload("eval_report.js"), want)

    def test_bad_cases_are_explained(self):
        with open(os.path.join(WEB, "eval_report.json"), "r", encoding="utf-8") as fh:
            rep = json.load(fh)
        self.assertTrue(rep["main"]["errors"] or rep["holdout"]["errors"], "至少要暴露一条真实漏判")
        for e in rep["main"]["errors"] + rep["holdout"]["errors"]:
            self.assertTrue(e["why"], "%s 的漏判没有原因说明" % e["id"])
            self.assertNotEqual(e["label"], e["pred"])
        self.assertTrue(rep["limits"], "方法边界必须写明")


# ---------------------------------------------------------------------------
# [铁律]
# ---------------------------------------------------------------------------
TEXT_EXT = (".py", ".js", ".json", ".html", ".md", ".txt", ".css")
RE_ID = re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)")
RE_PHONE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
RE_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.(?:com|cn|net|org|edu|io|me|co)\b", re.I)
RE_WECHAT = re.compile(r"(微信号|微信|wechat|vx|wx)\s*[:：=]\s*[A-Za-z0-9_-]{4,}")
BANNED = R.BANNED_PHRASES


def iter_text_files(roots):
    for root in roots:
        if os.path.isfile(root):
            yield root
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in ("__pycache__", ".git", "node_modules")]
            for fn in filenames:
                if fn.lower().endswith(TEXT_EXT) and not fn.endswith(".min.js"):
                    yield os.path.join(dirpath, fn)


class TestPrivacy(unittest.TestCase):
    def scan(self, roots):
        hits = []
        for path in iter_text_files(roots):
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                text = fh.read()
            rel = os.path.relpath(path, ROOT)
            for name, rx in (("身份证号", RE_ID), ("手机号", RE_PHONE),
                             ("邮箱", RE_EMAIL), ("微信号", RE_WECHAT)):
                for m in rx.finditer(text):
                    hits.append((rel, name, m.group(0)[:40]))
        return hits

    def test_no_pii_anywhere(self):
        hits = self.scan([os.path.join(ROOT, "hooklab"), os.path.join(DATA),
                          os.path.join(WEB), os.path.join(ROOT, "tools"),
                          os.path.join(ROOT, "README.md"), os.path.join(ROOT, "eval.py"),
                          os.path.join(ROOT, "tests.py"), os.path.join(ROOT, "server.py")])
        self.assertEqual(hits, [], "隐私零泄漏铁律被打破：%s" % hits[:5])

    def test_banned_phrases_absent(self):
        for path in iter_text_files([os.path.join(ROOT, "hooklab"), os.path.join(DATA),
                                     os.path.join(WEB), os.path.join(ROOT, "tools"),
                                     os.path.join(ROOT, "README.md")]):
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                text = fh.read()
            for bad in BANNED:
                self.assertNotIn(bad, text,
                                 "%s 里出现了文案禁语" % os.path.relpath(path, ROOT))

    def test_dataset_has_no_identity_fields(self):
        allowed = {"id", "vertical", "vertical_key", "tier", "label", "title", "text",
                   "target_3s", "expected_hooks", "expected_drops", "note", "hard",
                   "chars", "spoken_chars", "duration_sec", "sentences", "sha_len"}
        for r in load("scripts_60.json")["samples"] + load("holdout_12.json")["samples"]:
            self.assertTrue(set(r.keys()) <= allowed, "出现了不该有的字段：%s" % (set(r.keys()) - allowed))


class TestStatic(unittest.TestCase):
    def test_index_html_self_contained(self):
        with open(os.path.join(WEB, "index.html"), "r", encoding="utf-8") as fh:
            html = fh.read()
        for bad in (r"<script[^>]+src=[\"']https?:", r"<link[^>]+href=[\"']https?:",
                    r"@import\s+url\(http", r"fetch\(", r"XMLHttpRequest"):
            self.assertIsNone(re.search(bad, html), "页面里出现了外链或网络请求：%s" % bad)
        for asset in ("rules_data.js", "hook_engine.js", "bundle_data.js",
                      "eval_report.js", "engine_parity.js"):
            self.assertIn(asset, html)
            self.assertTrue(os.path.isfile(os.path.join(WEB, asset)), "缺少 %s" % asset)

    def test_svg_margins_and_flex_shrink(self):
        with open(os.path.join(WEB, "index.html"), "r", encoding="utf-8") as fh:
            html = fh.read()
        self.assertIn('viewBox="0 0 940 420"', html)
        self.assertIn("flex-shrink:0", html, "Flex 卡片必须加 flex-shrink:0 防压缩")
        self.assertIn("preserveAspectRatio", html)

    def test_browser_bundle_matches_python(self):
        got = read_js_payload("rules_data.js")
        self.assertEqual([r["code"] for r in got["negatives"]], [r["code"] for r in R.NEGATIVES])
        self.assertEqual([r["code"] for r in got["positives"]], [r["code"] for r in R.POSITIVES])
        for js_rule, py_rule in zip(got["negatives"], R.NEGATIVES):
            self.assertEqual(js_rule["tokens"], py_rule["tokens"], "%s 词表不同源" % js_rule["code"])
            self.assertEqual(js_rule["weight"], py_rule["weight"])
        self.assertEqual(len(got["platforms"]), 4)
        for p_js, p_py in zip(got["platforms"], R.PLATFORMS):
            self.assertEqual(p_js["curve"], R.build_baseline(p_py["anchors"]))

    def test_preview_screenshot_is_real_png(self):
        path = os.path.join(WEB, "preview.png")
        self.assertTrue(os.path.isfile(path), "先跑 python tools/qa_browser.py --shot")
        with open(path, "rb") as fh:
            head = fh.read(8)
        self.assertEqual(head, b"\x89PNG\r\n\x1a\n")
        self.assertGreater(os.path.getsize(path), 300 * 1024, "截图太小，可能是空页")

    def test_cross_language_parity(self):
        """真正的守门人：node 侧重放 Python 的黄金轨迹，任何字段不一致就挂。"""
        script = os.path.join(ROOT, "tools", "parity_check.js")
        proc = subprocess.run(["node", script], cwd=ROOT, capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=240)
        self.assertEqual(proc.returncode, 0,
                         "跨语言不一致：\n%s\n%s" % (proc.stdout[-3000:], proc.stderr[-800:]))
        self.assertIn("PARITY PASS", proc.stdout)


class TestServer(unittest.TestCase):
    def test_health_and_analyze(self):
        import server
        httpd = server.build_server(port=0, host="127.0.0.1")
        port = httpd.server_address[1]
        th = threading.Thread(target=httpd.serve_forever, daemon=True)
        th.start()
        try:
            with urllib.request.urlopen("http://127.0.0.1:%d/api/health" % port, timeout=5) as r:
                body = json.loads(r.read().decode("utf-8"))
            self.assertTrue(body["ok"])
            self.assertEqual(body["rules"], 6)
            with urllib.request.urlopen(
                    "http://127.0.0.1:%d/api/analyze?text=%%E5%%A4%%A7%%E5%%AE%%B6%%E5%%A5%%BD" % port,
                    timeout=5) as r:
                res = json.loads(r.read().decode("utf-8"))
            self.assertIn("scores", res)
            self.assertEqual(len(res["retention_pm"]), 31)
        finally:
            httpd.shutdown()
            httpd.server_close()

    def test_index_served(self):
        import server
        httpd = server.build_server(port=0, host="127.0.0.1")
        port = httpd.server_address[1]
        th = threading.Thread(target=httpd.serve_forever, daemon=True)
        th.start()
        try:
            with urllib.request.urlopen("http://127.0.0.1:%d/" % port, timeout=5) as r:
                html = r.read().decode("utf-8")
            self.assertIn("HookLab", html)
        finally:
            httpd.shutdown()
            httpd.server_close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
