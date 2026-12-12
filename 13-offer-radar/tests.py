# -*- coding: utf-8 -*-
"""OfferRadar 单元测试：>= 20 项，含隐私零泄漏扫描与跨语言一致性。

    python tests.py            # 全部跑
    python tests.py -v         # 看每条用例名

测试分五组：
  [数据]   三份数据集的规模、标签、单调性、边际均衡
  [引擎]   18 类红灯 / 上下文闸门 / 豁免词 / 硬门槛 / 5 维 / 选版
  [话术]   AI 味打分、结构模板、重复敬称、复读 JD、改写可复现
  [漏斗]   卡方 / Wilson 区间的数学性质，统计口径与数据集一致
  [铁律]   隐私零泄漏、文案禁语、评测报告与前端一致、无外链、跨语言对齐

隐私扫描是硬断言：任何一条 18 位身份证、11 位手机号、邮箱、私人微信号、
或禁语出现在 data/ web/ README.md 里，整套测试直接红。
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

from radar import ai_smell, funnel as FN, jd_xray  # noqa: E402

DATA = os.path.join(ROOT, "data")
WEB = os.path.join(ROOT, "web")


def load(name: str) -> dict:
    with open(os.path.join(DATA, name), "r", encoding="utf-8") as fh:
        return json.load(fh)


# ---------------------------------------------------------------------------
# [数据]
# ---------------------------------------------------------------------------
class TestData(unittest.TestCase):
    def test_data_files_parse_and_sizes(self):
        bench = load("jd_eval_40.json")
        fun = load("funnel_90.json")
        cam = load("campus_top120.json")
        self.assertEqual(len(bench["samples"]), 40)
        self.assertEqual(len(bench["samples"]) + len(bench["holdout"]), 50)
        self.assertEqual(len(fun["samples"]), 90)
        self.assertEqual(len(cam["samples"]), 120)

    def test_jd_eval_label_balance(self):
        bench = load("jd_eval_40.json")
        risk = [s for s in bench["samples"] if s["label"] == "risk"]
        good = [s for s in bench["samples"] if s["label"] == "good"]
        self.assertEqual(len(risk), 15)
        self.assertEqual(len(good), 25)
        for s in risk:
            self.assertTrue(s["expected_rules"], "%s 是坑位样本但没标注期望规则" % s["id"])
            for code in s["expected_rules"]:
                self.assertRegex(code, r"^R\d{2}$")
        for s in good:
            self.assertEqual(s["expected_rules"], [], "%s 是优质岗却标注了红灯规则" % s["id"])

    def test_funnel_monotonic_and_balanced(self):
        rows = load("funnel_90.json")["samples"]
        for r in rows:
            self.assertEqual(r["greeted"], 1)
            self.assertGreaterEqual(r["read"], r["resume_req"], r["id"])
            self.assertGreaterEqual(r["resume_req"], r["interview"], r["id"])
            self.assertIn(r["read"], (0, 1))
        for key, expect in (("script", {"A": 45, "B": 45}),
                            ("resume", {"generic": 45, "tailored": 45}),
                            ("channel", {"official": 30, "boss_big": 30, "boss_smb": 30})):
            counts = {}
            for r in rows:
                counts[r[key]] = counts.get(r[key], 0) + 1
            self.assertEqual(counts, expect, "%s 的边际不均衡会带偏 A/B 结论" % key)

    def test_campus_pool_schema(self):
        cam = load("campus_top120.json")
        tracks = {}
        for s in cam["samples"]:
            tracks[s["track"]] = tracks.get(s["track"], 0) + 1
            self.assertIn("本科", s["edu_label"])
            self.assertTrue(s["link"].startswith("https://"))
            self.assertIn("【岗位名称】", s["jd_text"])
            self.assertNotIn("?", s["link"], "链接必须剥掉 query，避免把 reqId 之类带进仓库")
        self.assertEqual(sorted(tracks.values()), [30, 30, 30, 30])
        self.assertEqual(len(tracks), 4)


# ---------------------------------------------------------------------------
# [引擎]
# ---------------------------------------------------------------------------
class TestXray(unittest.TestCase):
    def test_rule_table_shape(self):
        self.assertEqual(len(jd_xray.RULES), 18)
        self.assertEqual(len({r["code"] for r in jd_xray.RULES}), 18)
        self.assertEqual(len({r["key"] for r in jd_xray.RULES}), 18)
        for r in jd_xray.RULES:
            self.assertIn(r["severity"], ("red", "amber"))
            self.assertIsInstance(r["weight"], int)
            self.assertTrue(r["any"])
        self.assertEqual(len(jd_xray.HARD_GATES), 10)

    def test_each_red_rule_fires_on_its_own_trigger(self):
        cases = {
            "R01": "负责逾期案件的回款，需现场等候、上门走访。",
            "R02": "薪资结构：无底薪，纯提成。",
            "R03": "要求自带客户资源与人脉。",
            "R04": "入职需缴纳培训费 2000 元。",
            "R05": "先免费试岗两周，合适再签协议。",
            "R06": "一人多岗，行政、前台、客服都要做。",
            "R07": "目前没有导师带，需要自己摸索。",
            "R09": "工作时间单休，早 9 晚 9。",
            "R10": "管培生岗位，需地推陌拜完成销售指标。",
            "R11": "通过电话销售与陌生拜访开发新客户。",
            "R12": "每日外呼 150 通，末位淘汰。",
            "R13": "试用期三个月不缴社保，转正后统一缴纳。",
            "R16": "签订服务期协议，提前离职需支付违约金。",
        }
        for code, text in cases.items():
            res = jd_xray.inspect(text, with_opening=False)
            codes = [h["code"] for h in res["hits"]]
            self.assertIn(code, codes, "%s 没在「%s」上触发" % (code, text))
            self.assertEqual(res["verdict"], "red", "%s 命中后应判红" % code)

    def test_context_gate_blocks_single_word_verdict(self):
        # 「管培」本身不是坑，必须和提成 / 地推 / 陌拜共现才升级为销售岗伪装
        res = jd_xray.inspect("管理培训生，轮岗 12 个月，配备导师，双休。", with_opening=False)
        self.assertNotIn("R10", [h["code"] for h in res["hits"]])
        self.assertEqual(res["verdict"], "green")

    def test_exemption_words_suppress_rules(self):
        pairs = [
            ("无底薪", "无责任底薪 5000 元，另有提成", "R02"),
            ("自带资源", "公司提供客户资源，无需自带资源", "R03"),
            ("无培训", "一对一带教，有导师带，培训体系完整", "R07"),
            ("不缴社保", "入职即缴五险一金，按实际工资缴纳", "R13"),
            ("单休", "双休，周末不加班", "R09"),
        ]
        for label, text, code in pairs:
            res = jd_xray.inspect(text, with_opening=False)
            self.assertNotIn(code, [h["code"] for h in res["hits"]],
                             "豁免词失效：%s 不该在「%s」上命中" % (label, text))

    def test_hard_gates_extracted(self):
        text = ("任职要求：985/211 院校本科及以上，CET-6 500 分以上，已通过法律职业资格考试，"
                "中共党员优先，需立即到岗。")
        res = jd_xray.inspect(text, with_opening=False)
        codes = {g["code"] for g in res["gates"]}
        for code in ("G01", "G05", "G07", "G10", "G08"):
            self.assertIn(code, codes)
        self.assertTrue(all(g["spans"] for g in res["gates"]), "硬门槛必须有原文区间")

    def test_dims_sum_to_100_and_pick_top(self):
        res = jd_xray.inspect("负责合同审查、合规风险与监管政策跟踪，需跨部门沟通推进。", with_opening=False)
        pct = res["dims"]["pct"]
        self.assertEqual(sum(pct.values()), 100)
        self.assertEqual(res["dims"]["top"], "legal_compliance")
        self.assertEqual(res["dims"]["family"]["key"], "legal")

    def test_resume_version_mapping(self):
        cases = [
            ("AI 产品实习生，负责 PRD、原型与 Prompt 评测。", "no_club"),
            ("法务专员，负责合同审查与合规。", "no_club"),
            ("运营专员，负责社群与内容，需跨部门协调。", "with_club"),
            ("管理培训生，轮岗培养，组织活动。", "with_club"),
            ("HR 实习生，负责招聘与面试安排。", "with_club"),
        ]
        for text, want in cases:
            res = jd_xray.inspect(text, with_opening=False)
            self.assertEqual(res["resume"]["code"], want, "「%s」的选版判断错了" % text)

    def test_presets_verdicts_match_expectation(self):
        for p in jd_xray.PRESETS:
            res = jd_xray.inspect(p["text"], with_opening=False)
            self.assertEqual(res["verdict"], p["expect"], "%s 期望 %s，实际 %s" % (p["id"], p["expect"], res["verdict"]))

    def test_marks_cover_every_hit_span(self):
        res = jd_xray.inspect(jd_xray.PRESETS[1]["text"], with_opening=False)
        want = 0
        for h in res["hits"]:
            want += len(h["spans"])
        for g in res["gates"]:
            want += len(g["spans"])
        self.assertEqual(len(res["marks"]), want)
        for m in res["marks"]:
            self.assertLess(m["s"], m["e"])
            self.assertLessEqual(m["e"], len(res["text"]))

    def test_empty_and_short_input_no_crash(self):
        for text in ("", "   ", "招人", "AI", "\n\n"):
            res = jd_xray.inspect(text)
            self.assertIn(res["verdict"], ("red", "amber", "green"))
            self.assertEqual(sum(res["dims"]["pct"].values()), 100 if any(res["dims"]["raw"].values()) else 0)

    def test_fullwidth_and_halfwidth_agree(self):
        a = jd_xray.inspect("单休，能接受高强度加班，无底薪。", with_opening=False)
        b = jd_xray.inspect("单休,能接受高强度加班,无底薪。", with_opening=False)
        self.assertEqual(a["verdict"], b["verdict"])
        self.assertEqual([h["code"] for h in a["hits"]], [h["code"] for h in b["hits"]])


# ---------------------------------------------------------------------------
# [话术]
# ---------------------------------------------------------------------------
class TestSmell(unittest.TestCase):
    def test_natural_text_scores_low(self):
        for row in ai_smell.SELFTEST_CORPUS:
            if row["label"] != "human":
                continue
            d = ai_smell.diagnose(row["text"])
            self.assertLess(d["score"], 45, "%s 被误判成 AI 味" % row["id"])

    def test_template_text_scores_high(self):
        for row in ai_smell.SELFTEST_CORPUS:
            if row["label"] != "ai":
                continue
            d = ai_smell.diagnose(row["text"])
            self.assertGreaterEqual(d["score"], 45, "%s 没被判出 AI 味" % row["id"])

    def test_numbered_structure_detected(self):
        d = ai_smell.diagnose("1. 我会 SQL；2. 我会 Excel；3. 我沟通好。")
        self.assertGreater(d["parts"]["structure"], 0)
        self.assertTrue(any("分点" in h["term"] for h in d["hits"]))

    def test_repeated_salute_detected(self):
        d = ai_smell.diagnose("老师好，我想问下岗位。老师好，我做过社群。老师好，方便看简历吗？")
        self.assertGreater(d["parts"]["salute"], 0)
        self.assertTrue(any("老师好" in h["term"] for h in d["hits"]))

    def test_jd_echo_detected(self):
        jd = ("任职要求：熟练使用 SQL 与 Excel；具备良好的沟通能力与跨部门协作能力；"
              "有较强的数据分析能力与业务理解能力。")
        copied = "岗位要求熟练使用 SQL 与 Excel，具备良好的沟通能力与跨部门协作能力，有较强的数据分析能力。"
        d = ai_smell.diagnose(copied, jd)
        self.assertGreater(d["echo_ratio"], 0.6)
        self.assertGreater(d["parts"]["echo"], 0)

    def test_rewrite_removes_buzzwords(self):
        src = "您好，非常荣幸能与您沟通。贵司的业务闭环与我的方法论高度契合，希望为您赋能。"
        rw = ai_smell.diagnose(src)["rewrite"]
        for bad in ("赋能", "闭环", "方法论", "贵司", "非常荣幸"):
            self.assertNotIn(bad, rw["text"], "改写后还留着「%s」" % bad)
        self.assertIn("岗位", rw["skeleton"], "骨架里必须带一个具体问题")
        self.assertTrue(rw["skeleton"].endswith("？"))

    def test_rewrite_is_deterministic_and_keeps_facts(self):
        src = "您好，我实习时用 Excel 做过三个渠道的日报，把出表时间从两小时压到二十分钟。"
        a = ai_smell.diagnose(src)["rewrite"]
        b = ai_smell.diagnose(src)["rewrite"]
        self.assertEqual(a, b)
        self.assertTrue(a["facts"], "含数字与工具名的句子应被保留为证据")
        self.assertIn("Excel", a["facts"][0])

    def test_smell_corpora_accuracy(self):
        main = ai_smell.evaluate()
        self.assertGreaterEqual(main["accuracy"], 0.9)
        self.assertTrue(main["separable"], "AI 组最低分应高于自然组最高分")


# ---------------------------------------------------------------------------
# [漏斗]
# ---------------------------------------------------------------------------
class TestFunnel(unittest.TestCase):
    def test_wilson_interval_properties(self):
        for k, n in ((0, 30), (1, 30), (15, 30), (29, 30), (30, 30)):
            lo, hi = FN.wilson(k, n)
            self.assertLessEqual(0.0, lo)
            self.assertGreaterEqual(1.0, hi)
            self.assertLessEqual(lo, k / n)
            self.assertGreaterEqual(hi, k / n)

    def test_chi2_detects_planted_difference(self):
        t = FN.chi2_2x2(2, 45, 21, 45)
        self.assertLess(t["p"], 0.05)
        t2 = FN.chi2_2x2(9, 45, 10, 45)
        self.assertGreater(t2["p"], 0.05)
        self.assertGreaterEqual(t["chi2"], t["chi2_yates"])

    def test_summary_matches_dataset(self):
        rows = load("funnel_90.json")["samples"]
        s = FN.summarize(rows)
        self.assertEqual(s["n"], 90)
        self.assertEqual(s["overall"]["counts"]["read"], sum(r["read"] for r in rows))
        self.assertEqual(s["overall"]["counts"]["interview"], sum(r["interview"] for r in rows))
        self.assertEqual(len(s["comparisons"]), 3)
        for c in s["comparisons"]:
            self.assertLessEqual(c["diff_ci"][0], c["diff"])
            self.assertGreaterEqual(c["diff_ci"][1], c["diff"])
        script = [c for c in s["comparisons"] if c["key"] == "script"][0]
        self.assertGreater(script["b"]["rate"], script["a"]["rate"])

    def test_stage_matrix_covers_all_stages(self):
        s = FN.summarize(load("funnel_90.json")["samples"])
        for block in s["stage_matrix"]:
            self.assertEqual([r["stage"] for r in block["rows"]], ["read", "resume_req", "interview"])


# ---------------------------------------------------------------------------
# [铁律] 隐私 / 文案 / 一致性 / 静态可开 / 跨语言
# ---------------------------------------------------------------------------
TEXT_EXT = (".py", ".js", ".json", ".html", ".md", ".txt", ".css")

RE_ID = re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)")
RE_PHONE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
RE_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.(?:com|cn|net|org|edu|io|me|co)\b", re.I)
RE_WECHAT = re.compile(r"(微信号|微信|wechat|vx|wx)\s*[:：=]\s*[A-Za-z0-9_-]{4,}")
RE_PRIVATE_CHAT = re.compile(r"(聊天记录|私聊截图|对话截图)\s*[:：]\s*\S|(对方|HR|老师)回复\s*[:：]\s*\S")
BANNED = ["抖音生活服务" + "BD", "90%" + "送达", "统招" + "一本"]


def iter_text_files(roots: list[str]):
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
    def scan(self, roots: list[str]) -> list[tuple[str, str, str]]:
        hits = []
        for path in iter_text_files(roots):
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                text = fh.read()
            rel = os.path.relpath(path, ROOT)
            for name, rx in (("身份证号", RE_ID), ("手机号", RE_PHONE), ("邮箱", RE_EMAIL),
                             ("微信号", RE_WECHAT), ("私聊记录", RE_PRIVATE_CHAT)):
                for m in rx.finditer(text):
                    hits.append((rel, name, m.group(0)[:40]))
        return hits

    def test_no_pii_in_data_web_readme(self):
        targets = [os.path.join(DATA), os.path.join(WEB), os.path.join(ROOT, "README.md")]
        hits = self.scan(targets)
        self.assertEqual(hits, [], "隐私零泄漏铁律被打破：%s" % hits[:5])

    def test_no_pii_in_source_code(self):
        """源码里同样不许出现真实号码——测试自己只用正则，不写具体号码。"""
        hits = self.scan([os.path.join(ROOT, "radar"), os.path.join(ROOT, "tools"),
                          os.path.join(ROOT, "eval.py"), os.path.join(ROOT, "server.py")])
        self.assertEqual(hits, [], "源码里出现了疑似真实联系方式：%s" % hits[:5])

    def test_banned_phrases_absent(self):
        targets = [os.path.join(DATA), os.path.join(WEB), os.path.join(ROOT, "README.md"),
                   os.path.join(ROOT, "radar")]
        for path in iter_text_files(targets):
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                text = fh.read()
            for bad in BANNED:
                self.assertNotIn(bad, text, "%s 里出现了文案禁语「%s」" % (os.path.relpath(path, ROOT), bad))

    def test_funnel_rows_have_no_identity_fields(self):
        allowed = {"id", "channel", "channel_label", "script", "script_label", "resume",
                   "resume_label", "role_family", "city", "company_scale", "greeted", "read",
                   "resume_req", "interview"}
        for r in load("funnel_90.json")["samples"]:
            self.assertEqual(set(r.keys()), allowed, "漏斗样本只允许出现行业/规模标签")


class TestConsistency(unittest.TestCase):
    def test_eval_report_matches_recompute(self):
        path = os.path.join(WEB, "eval_report.json")
        self.assertTrue(os.path.isfile(path), "先跑 python eval.py")
        with open(path, "r", encoding="utf-8") as fh:
            rep = json.load(fh)
        bench = load("jd_eval_40.json")
        fresh = jd_xray.evaluate(bench["samples"])
        self.assertEqual(rep["jd"]["main"]["recall"], fresh["recall"])
        self.assertEqual(rep["jd"]["main"]["fp_rate"], fresh["fp_rate"])
        self.assertEqual(rep["jd"]["main"]["tp"], fresh["tp"])
        self.assertGreaterEqual(rep["jd"]["main"]["recall"], 0.90)
        self.assertLessEqual(rep["jd"]["main"]["fp_rate"], 0.08)
        smell = ai_smell.evaluate()
        self.assertEqual(rep["smell"]["main"]["accuracy"], smell["accuracy"])
        fun = FN.summarize(load("funnel_90.json")["samples"])
        self.assertEqual(rep["funnel"]["overall"]["counts"]["read"], fun["overall"]["counts"]["read"])

    def test_eval_report_js_equals_json(self):
        with open(os.path.join(WEB, "eval_report.json"), "r", encoding="utf-8") as fh:
            want = json.load(fh)
        with open(os.path.join(WEB, "eval_report.js"), "r", encoding="utf-8") as fh:
            raw = fh.read()
        got = json.loads(raw[raw.index("return ") + len("return "):raw.rindex(";\n}" )])
        self.assertEqual(got, want, "eval_report.js 与 eval_report.json 不一致，前端会看到另一份数字")

    def test_browser_bundle_rules_match_python(self):
        with open(os.path.join(WEB, "rules_data.js"), "r", encoding="utf-8") as fh:
            raw = fh.read()
        got = json.loads(raw[raw.index("return ") + len("return "):raw.rindex(";\n}")])
        self.assertEqual(len(got["xray"]["rules"]), len(jd_xray.RULES))
        self.assertEqual([r["code"] for r in got["xray"]["rules"]], [r["code"] for r in jd_xray.RULES])
        self.assertEqual(len(got["smell"]["buzzwords"]), len(ai_smell.BUZZWORDS))
        # 词库只有一处入口：JS 里的套话词必须与 Python 完全同序同分
        for (term, pen, _), (py_term, (py_pen, _w)) in zip(got["smell"]["buzzwords"], ai_smell.BUZZWORDS.items()):
            self.assertEqual(term, py_term)
            self.assertEqual(pen, py_pen)


class TestStatic(unittest.TestCase):
    def test_index_html_self_contained(self):
        with open(os.path.join(WEB, "index.html"), "r", encoding="utf-8") as fh:
            html = fh.read()
        for bad in (r"<script[^>]+src=[\"']https?:", r"<link[^>]+href=[\"']https?:",
                    r"@import\s+url\(http", r"fetch\(", r"XMLHttpRequest"):
            self.assertIsNone(re.search(bad, html), "页面里出现了外链或网络请求：%s" % bad)
        for asset in ("rules_data.js", "smell_engine.js", "xray_engine.js",
                      "bundle_data.js", "eval_report.js", "engine_parity.js"):
            self.assertIn(asset, html)
            self.assertTrue(os.path.isfile(os.path.join(WEB, asset)), "缺少 %s" % asset)

    def test_preview_screenshot_is_real_png(self):
        path = os.path.join(WEB, "preview.png")
        self.assertTrue(os.path.isfile(path))
        with open(path, "rb") as fh:
            head = fh.read(8)
        self.assertEqual(head, b"\x89PNG\r\n\x1a\n")
        self.assertGreater(os.path.getsize(path), 200 * 1024, "截图太小，可能是空页")

    def test_cross_language_parity(self):
        """真正的守门人：node 侧重放 Python 的黄金轨迹，任何字段不一致就挂。"""
        script = os.path.join(ROOT, "tools", "parity_check.js")
        if not os.path.isfile(script):
            self.skipTest("parity_check.js 不存在")
        proc = subprocess.run(["node", script], cwd=ROOT, capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=180)
        self.assertEqual(proc.returncode, 0,
                         "跨语言不一致：\n%s\n%s" % (proc.stdout[-2000:], proc.stderr[-800:]))
        self.assertIn("PARITY PASS", proc.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
