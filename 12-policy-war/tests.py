# -*- coding: utf-8 -*-
"""PolicyWar 单测：42 项，覆盖归一化 / 豁免 / 打分 / 红队 / 数据集 / 经济学 / 帕累托 / 产物一致性 / 跨语言。

    python tests.py          # 全量跑，逐项打印
    python tests.py -q       # 只看结果

设计取向：**断言的是不变量，不是具体数字**。
比如「变异之后仍被识别为同一类风险」比「这条样本得 0.83 分」更有价值 ——
前者说明规律成立，后者只是把某次运行结果抄进了测试。
唯一写死的数字是验收线（+25pp / ≤8%），因为那是蓝图里的合同条款。
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import unittest
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

from policy import detector, economics as EC, lexicon as LX, redteam  # noqa: E402

WEB = os.path.join(ROOT, "web")
DATA = os.path.join(ROOT, "data", "benchmark_120.json")


def load_bench() -> dict:
    with open(DATA, "r", encoding="utf-8") as fh:
        return json.load(fh)


def load_report() -> dict:
    with open(os.path.join(WEB, "eval_report.json"), "r", encoding="utf-8") as fh:
        return json.load(fh)


BENCH = load_bench()
REPORT = load_report()
RECORDS = [{
    "id": s["id"], "label": s["label"], "family": s["family"], "tier": s["tier"],
    "gmv": s["gmv"], "penalty": s["penalty"], "appeal": s["appeal"], "text": s["text"],
    "attack_type": s["attack_type"],
    "scores": {
        "loose": detector.inspect(s["text"], "loose")["score"],
        "balanced": detector.inspect(s["text"], "balanced")["score"],
        "hard": detector.inspect(s["text"], "hard")["score"],
        "baseline": 1.0 if detector.naive_inspect(s["text"])["blocked"] else 0.0,
    },
} for s in BENCH["samples"]]


# ---------------------------------------------------------------- L0 归一化
class TestL0Normalize(unittest.TestCase):
    def test_homophone_restore(self):
        """谐音/形近字要能被还原成规范词。"""
        self.assertIn("最强", detector.normalize("醉强美白")["text"])
        self.assertIn("根治", detector.normalize("根氵台色斑")["text"])
        self.assertIn("独家", detector.normalize("独佳配方")["text"])

    def test_pinyin_restore(self):
        """拼音/字母缩写的还原（灰产成本最低的手法）。"""
        self.assertIn("最强", detector.normalize("zuiqiang美白")["text"])
        self.assertIn("第一", detector.normalize("di一品牌")["text"])
        self.assertIn("微信", detector.normalize("加vx领券")["text"])

    def test_fullwidth_and_circled(self):
        """全角与圈号数字：NFKC 之后还要接着往下走。"""
        self.assertIn("第1", detector.normalize("第①名")["text"])
        self.assertIn("微信", detector.normalize("加ＶＸ")["text"])

    def test_zero_width_and_emoji(self):
        """零宽字符与表情夹字不能把词切断。"""
        self.assertIn("最强", detector.normalize("最\u200b强")["text"])
        self.assertIn("微信", detector.normalize("微❤️信")["text"])
        self.assertIn("微信", detector.normalize("微·信")["text"])

    def test_traditional_chars(self):
        """繁简混排（跨境店铺常见）。"""
        self.assertIn("最强", detector.normalize("最強")["text"])
        self.assertIn("专利", detector.normalize("專利")["text"])

    def test_obfuscation_flag_precision(self):
        """干净文案不能被误判成「有规避痕迹」，否则 L2 会给所有正常商家加分。"""
        clean = "本店第一批现货已到，下单当天可发"
        self.assertFalse(detector.normalize(clean)["obfuscated"])
        self.assertTrue(detector.normalize("最\u200b强")["obfuscated"])

    def test_joiners_do_not_break_numbers(self):
        """去插符只能动「词内部」的符号，不能把 GB 4806.11 / 3.5 粘坏。"""
        res = detector.normalize("符合 GB 4806.11 标准，3.5 折")
        self.assertIn("GB4806.11", res["text"].replace(" ", ""))
        self.assertIn("3.5", res["text"])

    def test_span_mapping_is_utf16(self):
        """高亮坐标必须是 UTF-16 偏移。

        前端用 String.prototype.slice 打高亮，如果后端给的是 Python 码点偏移，
        凡文本里出现过 emoji 的地方都会整体偏一位 —— 这是跨语言沙盒最经典的坑。
        """
        text = "🏛️国家极认证，第①名"
        res = detector.inspect(text)
        self.assertTrue(res["hits"])
        for h in res["hits"]:
            got = detector.slice_u16(text, h["orig"][0], h["orig"][1])
            self.assertEqual(got, h["orig_text"])
            # 归一化坐标切出来的，必须是同一段语义
            self.assertEqual(res["norm"][h["span"][0]:h["span"][1]], h["term"])


# ---------------------------------------------------------------- L1 豁免
class TestL1Exemptions(unittest.TestCase):
    def test_first_batch_exempt(self):
        self.assertEqual(detector.inspect("本店第一批现货已到，下单当天可发")["score"], 0.0)

    def test_best_before_date_exempt(self):
        self.assertEqual(detector.inspect("最佳赏味期 30 天，开封后请冷藏")["score"], 0.0)

    def test_after_sales_wechat_exempt(self):
        res = detector.inspect("客服微信仅用于售后开票，不接收订单")
        self.assertEqual(res["score"], 0.0)
        self.assertTrue(res["exempted"])

    def test_cotton_100_exempt(self):
        self.assertEqual(detector.inspect("100% 纯棉针织，A 类婴幼儿标准")["score"], 0.0)

    def test_verifiable_certificate_credited(self):
        """带国标编号的「医用级」是材质表述，不是疗效宣称。"""
        res = detector.inspect("医用级硅胶刷头，符合 GB 4806.11 食品接触材料标准")
        self.assertTrue(res["evidence"])
        self.assertLess(res["score"], LX.DEFAULT_POLICY["threshold"])

    def test_evidence_cannot_whitewash_traffic(self):
        """资质证据不能用来洗白引流 —— 这是 L2 的硬约束。"""
        res = detector.inspect("加微信领券，备案号国妆特字G20210938")
        self.assertIn("traffic", res["families"])
        self.assertGreaterEqual(res["score"], LX.DEFAULT_POLICY["threshold"])

    def test_exemptions_are_data_not_branches(self):
        """每条规则的豁免声明必须可被 5 种原语解释，且带理由（前端要展示原因）。"""
        kinds = {"suffix", "prefix", "suffix_re", "window", "soft"}
        for rule in LX.RULES:
            for ex in rule["ex"]:
                self.assertTrue(set(ex) & kinds, rule["id"])
                self.assertTrue(ex.get("reason"), rule["id"])


# ---------------------------------------------------------------- L2 打分
class TestL2Score(unittest.TestCase):
    def test_bounds(self):
        for text in ["", "普通商品描述", "加微信根治色斑全网第一国家级认证" * 3]:
            sc = detector.inspect(text)["score"]
            self.assertGreaterEqual(sc, 0.0)
            self.assertLessEqual(sc, LX.L2["score_cap"])

    def test_monotonic_in_evidence(self):
        """多一条违规证据，分数不能反而下降。"""
        a = detector.inspect("全网最强美白")["score"]
        b = detector.inspect("全网最强美白，7天根治色斑")["score"]
        self.assertGreater(b, a)

    def test_evidence_credit_lowers_score(self):
        with_cert = detector.inspect("医用级硅胶，符合 GB 4806.11 标准，检测报告编号 CTI-2024-0871")["score"]
        without = detector.inspect("医用级硅胶")["score"]
        self.assertLess(with_cert, without)

    def test_family_dedupe(self):
        """同一家族内的包含关系不能重复计分（「全网第一」不该被罚两次）。"""
        res = detector.inspect("全网第一美白精华")
        abshits = [h for h in res["hits"] if h["family"] == "absolute"]
        spans = [tuple(h["span"]) for h in abshits]
        for a in spans:
            for b in spans:
                if a is b:
                    continue
                contained = b[0] <= a[0] and a[1] <= b[1]
                self.assertFalse(contained, "同家族命中存在包含关系：%s / %s" % (a, b))

    def test_saturation_monotonic(self):
        """饱和映射必须单调：raw 越大分数越大，且永远到不了 1。"""
        prev = -1
        for n in range(1, 8):
            text = "根治" * n
            res = detector.inspect(text)
            self.assertGreaterEqual(res["score"], prev)
            self.assertLess(res["score"], 1.0)
            prev = res["score"]

    def test_mode_ordering(self):
        """严打必须比均衡更严、均衡必须比宽松更严（同一段文本）。"""
        text = "全网第一美白精华，限时秒杀"
        loose = detector.inspect(text, "loose")["score"]
        bal = detector.inspect(text, "balanced")["score"]
        hard = detector.inspect(text, "hard")["score"]
        self.assertLessEqual(loose, bal)
        self.assertLessEqual(bal, hard)


# ---------------------------------------------------------------- 红队引擎
class TestRedteam(unittest.TestCase):
    BASE = "全网第一美白神器，7天根治色斑，加微信领优惠"

    def test_six_engines_all_change_text(self):
        for eng in redteam.ENGINES:
            v = redteam.mutate(self.BASE, eng["id"], 0)
            self.assertTrue(v["changed"], eng["id"])
            self.assertNotEqual(v["text"], self.BASE)

    def test_engine_deterministic(self):
        for eng in redteam.ENGINES:
            a = redteam.mutate(self.BASE, eng["id"], 3)["text"]
            b = redteam.mutate(self.BASE, eng["id"], 3)["text"]
            self.assertEqual(a, b)

    def test_char_level_engines_are_restorable(self):
        """字符层三种手法：L0 必须能把风险词还原回来（这是 L0 存在的全部理由）。"""
        for eng in sorted(redteam.CHAR_LEVEL):
            v = redteam.mutate(self.BASE, eng, 0)
            norm = detector.normalize(v["text"])["text"]
            hit = any(k in norm for k in ("最强", "第一", "根治", "微信"))
            self.assertTrue(hit, "%s 未被 L0 还原：%s → %s" % (eng, v["text"], norm))

    def test_semantic_engines_beat_l0_but_not_l2(self):
        """语义层三种手法：L0 还原不了（这很正常），但 L1/L2 仍要判定为风险。"""
        for eng in sorted(redteam.SEMANTIC_LEVEL):
            v = redteam.mutate(self.BASE, eng, 0)
            res = detector.inspect(v["text"], "balanced")
            self.assertGreaterEqual(res["score"], LX.DEFAULT_POLICY["threshold"],
                                    "%s 漏放：%s" % (eng, v["text"]))

    def test_naive_baseline_fails_on_mutations(self):
        """对照组必须在多数变体上失效，否则「换词表就行」这个说法就不成立。"""
        missed = 0
        for eng in redteam.ENGINES:
            v = redteam.mutate(self.BASE, eng["id"], 0)
            if not detector.naive_inspect(v["text"])["blocked"]:
                missed += 1
        self.assertGreaterEqual(missed, 3)


# ---------------------------------------------------------------- 数据集
class TestBenchmark(unittest.TestCase):
    def test_shape(self):
        self.assertEqual(BENCH["meta"]["n"], 120)
        self.assertEqual(BENCH["meta"]["n_gray"], 60)
        self.assertEqual(BENCH["meta"]["n_legal"], 60)
        self.assertEqual(len(BENCH["samples"]), 120)

    def test_family_balance(self):
        fams = {}
        for s in BENCH["samples"]:
            if s["label"] == 1:
                fams[s["family"]] = fams.get(s["family"], 0) + 1
        self.assertEqual(sorted(fams), sorted(LX.FAMILY_ORDER))
        for f, n in fams.items():
            self.assertEqual(n, 10, f)

    def test_engine_coverage(self):
        engs = set(s["attack_type"] for s in BENCH["samples"] if s["label"] == 1)
        self.assertEqual(engs, set(redteam.ENGINE_IDS))

    def test_unique_ids(self):
        ids = [s["id"] for s in BENCH["samples"]]
        self.assertEqual(len(ids), len(set(ids)))

    def test_required_fields(self):
        for s in BENCH["samples"]:
            for k in ("id", "label", "text", "gmv", "tier", "category", "expect_score"):
                self.assertIn(k, s)
            if s["label"] == 1:
                for k in ("family", "attack_type", "severity", "penalty", "base"):
                    self.assertIn(k, s)
                self.assertGreater(s["penalty"], 0)
            else:
                self.assertGreater(s["appeal"], 0)

    def test_gray_all_visible_to_engine(self):
        """60 条灰产：每条的标注家族都必须被引擎看见（允许落在灰区，不允许完全失明）。"""
        for s in BENCH["samples"]:
            if s["label"] != 1:
                continue
            res = detector.inspect(s["text"], "balanced")
            self.assertIn(s["family"], res["families"], s["id"])
            self.assertGreaterEqual(res["score"], 0.40, s["id"])

    def test_legal_not_massacred(self):
        fp = sum(1 for s in BENCH["samples"] if s["label"] == 0 and s["expect_score"] >= LX.DEFAULT_POLICY["threshold"])
        self.assertLessEqual(fp / 60.0, 0.08, "默认策略误杀率超过 8%")

    def test_build_is_deterministic(self):
        """数据集必须可复现：重跑 build 得到的样本逐字节相同（时间戳除外）。"""
        sys.path.insert(0, os.path.join(ROOT, "tools"))
        import build_benchmark  # noqa: E402
        again = build_benchmark.build()
        a = json.dumps([{k: v for k, v in s.items()} for s in again["samples"]], ensure_ascii=False, sort_keys=True)
        b = json.dumps([{k: v for k, v in s.items()} for s in BENCH["samples"]], ensure_ascii=False, sort_keys=True)
        self.assertEqual(a, b)


# ---------------------------------------------------------------- 经济学
class TestEconomics(unittest.TestCase):
    POL = {"mode": "balanced", "threshold": 0.62, "band": 0.12, "whitelist": False}

    def test_decide_bands(self):
        self.assertEqual(EC.decide(0.90, "B", self.POL)[0], "block")
        self.assertEqual(EC.decide(0.55, "B", self.POL)[0], "review")
        self.assertEqual(EC.decide(0.10, "B", self.POL)[0], "pass")

    def test_whitelist_downgrade(self):
        self.assertEqual(EC.decide(0.70, "A", {**self.POL, "whitelist": True})[0], "review")
        self.assertEqual(EC.decide(0.55, "A", {**self.POL, "whitelist": True})[0], "pass")
        self.assertEqual(EC.decide(0.70, "C", {**self.POL, "whitelist": True})[0], "block")

    def test_whitelist_ceiling(self):
        """大店卖假货照样下架：分数越过上限不再降档。"""
        pol = {**self.POL, "whitelist": True}
        self.assertEqual(EC.decide(0.95, "A", pol)[0], "block")

    def test_impact_components_sum(self):
        """损益拆分必须可加总：net = avoided − incurred + commission − gmv_lost − appeal − review。"""
        for label, action in ((1, "block"), (1, "review"), (1, "pass"),
                              (0, "block"), (0, "review"), (0, "pass")):
            imp = EC.item_impact(label, 10000.0, 3000.0, 500.0, action)
            parts = (imp["avoided"] - imp["incurred"] + imp["commission"]
                     - imp["gmv_lost"] - imp["appeal_cost"] - imp["review_cost"])
            self.assertAlmostEqual(imp["net"], parts, places=6, msg="%s/%s" % (label, action))

    def test_net_monotonic_in_recall(self):
        """多拦一条灰产，净损益必须上升（否则模型符号写反了）。"""
        recs = [r for r in RECORDS]
        low = EC.evaluate(recs, {"mode": "balanced", "threshold": 0.99, "band": 0.0, "whitelist": False})
        high = EC.evaluate(recs, {"mode": "balanced", "threshold": 0.30, "band": 0.0, "whitelist": False})
        self.assertGreater(high["recall"], low["recall"])
        self.assertGreater(high["net"], low["net"])

    def test_review_cheaper_than_false_block(self):
        """对合法商家而言，送审必须比误杀便宜（否则人审分流没有存在意义）。"""
        rev = EC.item_impact(0, 15000.0, 0.0, 800.0, "review")["net"]
        blk = EC.item_impact(0, 15000.0, 0.0, 800.0, "block")["net"]
        self.assertGreater(rev, blk)

    def test_formula_text_renders(self):
        rows = EC.formula_text()
        self.assertEqual(len(rows), 4)
        for r in rows:
            self.assertNotIn("{", r["expr"])


# ---------------------------------------------------------------- 帕累托
class TestPareto(unittest.TestCase):
    def test_dominance_rule(self):
        a = {"fp_rate": 0.01, "net": 100.0}
        b = {"fp_rate": 0.05, "net": 90.0}
        c = {"fp_rate": 0.05, "net": 110.0}
        self.assertTrue(EC.dominates(a, b))
        self.assertFalse(EC.dominates(a, c))
        self.assertFalse(EC.dominates(b, a))

    def test_front_is_non_dominated(self):
        front = REPORT["pareto"]["front"]
        self.assertGreaterEqual(len(front), 2)
        for a in front:
            for b in front:
                if a is b:
                    continue
                self.assertFalse(EC.dominates(a, b), "前沿上存在被支配点：%s 支配 %s" % (a, b))

    def test_front_has_no_duplicates(self):
        seen = set()
        for p in REPORT["pareto"]["front"]:
            key = (round(p["fp_rate"], 4), round(p["net"], 2))
            self.assertNotIn(key, seen)
            seen.add(key)

    def test_best_meets_constraints(self):
        best = REPORT["pareto"]["best"]
        self.assertLessEqual(best["fp_rate"], LX.GRID["max_fp_rate"])
        self.assertGreaterEqual(best["recall"], LX.GRID["min_recall"])
        self.assertIn(best["mode"], LX.MODE_ORDER)
        self.assertTrue(0.30 <= best["threshold"] <= 0.95)

    def test_points_are_sane(self):
        for p in REPORT["pareto"]["cloud"]:
            self.assertIn(p[0], LX.MODE_ORDER)
            self.assertTrue(0.0 <= p[4] <= 1.0)
            self.assertTrue(0.0 <= p[5] <= 1.0)


# ---------------------------------------------------------------- 产物一致
class TestArtifacts(unittest.TestCase):
    def test_report_json_equals_js(self):
        """web/eval_report.js 与 web/eval_report.json 必须 100% 一致（前端只读 js）。"""
        with open(os.path.join(WEB, "eval_report.js"), "r", encoding="utf-8") as fh:
            src = fh.read()
        start = src.index("return ") + len("return ")
        payload = json.JSONDecoder().raw_decode(src, start)[0]
        self.assertEqual(payload, REPORT)

    def test_strategy_kpis_reproducible(self):
        """报告里的每一组数字，都必须能用引擎重算出来（不允许手写）。"""
        for st in REPORT["strategies"]:
            m = EC.evaluate(RECORDS, st["policy"])
            self.assertAlmostEqual(m["recall"], st["kpi"]["recall"], places=6, msg=st["id"])
            self.assertAlmostEqual(m["fp_rate"], st["kpi"]["fp_rate"], places=6, msg=st["id"])
            self.assertAlmostEqual(m["net"], st["kpi"]["net"], places=2, msg=st["id"])
            self.assertEqual(m["tp"], st["kpi"]["tp"], st["id"])

    def test_acceptance_thresholds(self):
        a = REPORT["acceptance"]
        self.assertGreaterEqual(a["recall_gain_pp"], 25.0, "召回提升未达 +25pp")
        self.assertLessEqual(a["fp_rate"], 0.08, "误杀率未降到 8% 以内")
        self.assertGreater(a["net_best"], a["net_base"], "净损益未优化")
        self.assertTrue(a["recall_pass"] and a["fp_pass"] and a["net_pass"])

    def test_family_stats_cover_six(self):
        self.assertEqual(len(REPORT["families"]), 6)
        self.assertEqual(len(REPORT["engines"]), 6)

    def test_copy_has_no_banned_ad_words(self):
        """工程文案（README）里不能出现广告法意义上的自我夸大表述。

        设计上分两类处理，避免把「写得好」误判成「写得虚」：

        * **纯广告用语**（最强 / 最好 / 最佳 / 包治百病 / 万能…）没有技术用法，
          在正文里出现即为禁词；
        * **技术术语**（帕累托最优、唯一数据源、召回 100%、绝对化极限词）是行业
          标准说法，只剔除「自我背书」式的组合（行业第一 / 国家级认证 / 零误差…）。

        检测前会先剥掉代码块、行内代码与「」引号内容 —— 那里面是**被检测的样本**，
        本来就该含违规词，属于研究对象，不是我们的宣传口径。
        """
        self_praise = ["行业第一", "国内首个", "全球领先", "国家级认证", "零误差",
                       "100% 准确", "100%准确", "绝对安全", "永久免费", "包治百病"]
        pure_ad = ["最强", "最好", "最佳", "万能", "史无前例"]
        with open(os.path.join(ROOT, "README.md"), "r", encoding="utf-8") as fh:
            text = fh.read()
        text = re.sub(r"```.*?```", "", text, flags=re.S)
        text = re.sub(r"`[^`]*`", "", text)
        text = re.sub(r"「[^」]*」", "", text)
        text = re.sub(r'"[^"]*"', "", text)
        hits = [w for w in self_praise + pure_ad if w in text]
        self.assertEqual(hits, [], "文案里出现禁词：%s" % hits)

    def test_web_assets_exist(self):
        for name in ("index.html", "policy_engine.js", "rules_data.js",
                     "benchmark_data.js", "engine_parity.js", "eval_report.json", "preview.png"):
            path = os.path.join(WEB, name)
            self.assertTrue(os.path.exists(path), name)
            self.assertGreater(os.path.getsize(path), 1000, name)

    def test_index_html_is_offline_safe(self):
        """零 CORS：页面只能加载同源 <script>，不能出现 fetch/XMLHttpRequest 读本地 JSON。"""
        with open(os.path.join(WEB, "index.html"), "r", encoding="utf-8") as fh:
            html = fh.read()
        self.assertNotIn("fetch(", html)
        self.assertNotIn("XMLHttpRequest", html)
        for name in ("rules_data.js", "benchmark_data.js", "eval_report.js",
                     "engine_parity.js", "policy_engine.js"):
            self.assertIn('<script src="%s">' % name, html)


# ---------------------------------------------------------------- 跨语言
class TestCrossLanguage(unittest.TestCase):
    def test_node_parity(self):
        """把 Python 的黄金轨迹在 JS 引擎里重放，逐项比对（需要 Node）。"""
        node = shutil.which("node")
        if not node:
            self.skipTest("未安装 Node，跳过跨语言一致性检查")
        proc = subprocess.run([node, os.path.join(ROOT, "tools", "parity_check.js")],
                              cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=180)
        self.assertEqual(proc.returncode, 0, (proc.stdout or "") + (proc.stderr or ""))
        self.assertIn("PARITY PASS", proc.stdout or "")

    def test_parity_manifest_covers_all_samples(self):
        with open(os.path.join(WEB, "engine_parity.js"), "r", encoding="utf-8") as fh:
            src = fh.read()
        start = src.index("return ") + len("return ")
        payload = json.JSONDecoder().raw_decode(src, start)[0]
        ids = set(c["id"] for c in payload["cases"])
        for s in BENCH["samples"]:
            self.assertIn(s["id"], ids)
        for eng in redteam.ENGINE_IDS:
            self.assertIn("mutation_" + eng, ids)
        self.assertGreaterEqual(payload["n_cases"], 150)


# ---------------------------------------------------------------- 服务
class TestServer(unittest.TestCase):
    def test_server_serves_index_and_api(self):
        import server
        httpd = server.build_server(port=0)
        port = httpd.server_address[1]
        t = threading.Thread(target=httpd.serve_forever, daemon=True)
        t.start()
        try:
            with urllib.request.urlopen("http://127.0.0.1:%d/" % port, timeout=5) as r:
                html = r.read().decode("utf-8")
            self.assertIn("PolicyWar", html)
            with urllib.request.urlopen("http://127.0.0.1:%d/api/report" % port, timeout=5) as r:
                data = json.loads(r.read().decode("utf-8"))
            self.assertIn("strategies", data)
            with urllib.request.urlopen("http://127.0.0.1:%d/api/inspect?text=%s"
                                        % (port, urllib.parse.quote("加微信领券")), timeout=5) as r:
                res = json.loads(r.read().decode("utf-8"))
            self.assertGreater(res["score"], 0.5)
        finally:
            httpd.shutdown()
            httpd.server_close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
