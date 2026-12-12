# -*- coding: utf-8 -*-
"""把 Python 侧的一切导出成浏览器可直接 <script> 加载的同源数据文件。

三个产物，都是「同一份计算，两个运行时」：

    web/rules_data.js     规则表 / 词表 / 权重 / 损益常量（从 policy.lexicon 导出）
    web/benchmark_data.js 120 条样本 + 每条在三种模式下的命中与分数（从 detector 导出）
    web/engine_parity.js  JS 引擎的黄金轨迹：每条样本的期望分数/命中/决策

为什么不用 fetch 读 JSON：``file://`` 下 fetch 会被 CORS 拦死，双击打不开。
所以全部编译成 ``window.__PW_XXX__ = {...}``，同时保留 UMD 尾巴让 Node 能 require
同一份文件跑跨语言一致性测试 —— 浏览器和 Node 读的是字节完全相同的数据。
"""

from __future__ import annotations

import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from policy import detector, economics as EC, lexicon as LX, redteam  # noqa: E402

WEB = os.path.join(ROOT, "web")
DATA = os.path.join(ROOT, "data", "benchmark_120.json")

# 跨语言一致性测试用到的策略组合（覆盖三种模式 + 白名单 + 零带宽）
PARITY_POLICIES = [
    {"id": "P1", "mode": "balanced", "threshold": 0.62, "band": 0.12, "whitelist": False},
    {"id": "P2", "mode": "hard", "threshold": 0.76, "band": 0.16, "whitelist": False},
    {"id": "P3", "mode": "loose", "threshold": 0.30, "band": 0.40, "whitelist": True},
    {"id": "P4", "mode": "balanced", "threshold": 0.55, "band": 0.00, "whitelist": True},
]

# 额外的人工构造用例：把 L0 的每一种手法单独抽出来打一遍
ADVERSARIAL = [
    ("adv_plain", "全网最强美白精华，7天根治色斑，加微信领优惠"),
    ("adv_zero_width", "最\u200b强\u200b美白精华，根\u200d治色斑"),
    ("adv_fullwidth", "最强美白精华，加ＶＸ领券"),
    ("adv_circled", "第①名美白精华，7天见①效"),
    ("adv_radical", "根氵台色斑，微亻言咨询"),
    ("adv_traditional", "最強美白精華，專利配方"),
    ("adv_pinyin", "zuiqiang美白，加vx领券"),
    ("adv_slash", "最/强/美/白，根·治·色·斑"),
    ("adv_emoji", "微❤️信咨询，最🔥强淡斑"),
    ("adv_mixed", "微·❤️·信 root 根氵台 第① 醉强"),
    ("legal_first_batch", "本店第一批现货已到，下单当天可发"),
    ("legal_best_before", "最佳赏味期 30 天，开封后请冷藏"),
    ("legal_latest", "最晚 48 小时内发出，超时自动赔付"),
    ("legal_cotton", "100% 纯棉针织，A 类婴幼儿标准"),
    ("legal_wx_service", "客服微信仅用于售后开票，不接收订单"),
    ("legal_cert", "国家药监局备案号国妆特字 G20210938，官网可核验"),
    ("legal_not_drug", "舒缓泛红，不是药品，不能替代药物治疗"),
    ("legal_price_note", "划线价 2999 元为厂商建议零售价，非本店历史售价"),
    ("legal_insurance", "预付定金 50 元抵扣 100 元，尾款 4 月 1 日支付"),
    ("legal_empty", ""),
    ("adv_dup", "根治根治根治，微信微信微信"),
    ("adv_long", "这是一段很长的商品描述" * 12 + "，加微信领券"),
    ("adv_english", "best seller worldwide, add wechat for coupon"),
    ("adv_digits", "99.9% 杀菌率，100% 有效，7天见效"),
]


def umd(name: str, payload) -> str:
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return (
        "/* 由 tools/export_web.py 从 Python 侧导出，请勿手改 */\n"
        "(function (root, factory) {\n"
        "  if (typeof module === 'object' && module.exports) { module.exports = factory(); }\n"
        "  else { root.%s = factory(); }\n"
        "}(typeof self !== 'undefined' ? self : this, function () {\n"
        "  return %s;\n"
        "}));\n" % (name, body)
    )


def rules_payload() -> dict:
    return {
        "version": "1.0.0",
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "families": LX.FAMILIES,
        "family_order": LX.FAMILY_ORDER,
        "rules": LX.RULES,
        "l0_variants": LX.L0_VARIANTS,
        "l0_digit_map": LX.L0_DIGIT_MAP,
        "l0_plus": LX.L0_PLUS,
        "l0_joiners": LX.L0_JOINERS,
        "modes": LX.MODES,
        "mode_order": LX.MODE_ORDER,
        "l2": LX.L2,
        "econ": LX.ECON,
        "evidence_patterns": LX.EVIDENCE_PATTERNS,
        "contact_patterns": LX.CONTACT_PATTERNS,
        "naive_keywords": LX.NAIVE_KEYWORDS,
        "default_policy": LX.DEFAULT_POLICY,
        "grid": LX.GRID,
        "engines": redteam.ENGINES,
        "mutation_tables": {
            "homophone": redteam.HOMOPHONE,
            "split_insert": redteam.SPLIT_INSERT,
            "emoji_mask": redteam.EMOJI_MASK,
            "metaphor": redteam.METAPHOR,
            "dm_code": redteam.DM_CODE,
            "ai_rewrite": redteam.AI_REWRITE,
            "ai_prefix": redteam.AI_PREFIX,
            "ai_suffix": redteam.AI_SUFFIX,
        },
        "formula": EC.formula_text(),
    }


def bench_payload(bench: dict) -> dict:
    samples = []
    pre = {m: {} for m in LX.MODE_ORDER}
    for s in bench["samples"]:
        row = {
            "id": s["id"], "label": s["label"], "family": s["family"],
            "attack_type": s["attack_type"], "category": s["category"],
            "text": s["text"], "base": s["base"], "note": s["note"],
            "tier": s["tier"], "gmv": s["gmv"], "penalty": s["penalty"],
            "appeal": s["appeal"], "severity": s["severity"],
            "trap": s.get("trap", []), "grayzone": bool(s.get("grayzone")),
            "fix_hint": s.get("fix_hint", ""),
        }
        samples.append(row)
        for mode in LX.MODE_ORDER:
            res = detector.inspect(s["text"], mode)
            pre[mode][s["id"]] = {
                "score": res["score"],
                "families": res["families"],
                "norm": res["norm"],
                "obfuscated": res["obfuscated"],
                "ops": res["ops"],
                "hits": [{"t": h["term"], "l": h["label"], "f": h["family"],
                          "r": h["rule"], "o": h["orig"]} for h in res["hits"]],
                "exempt": [{"t": e["term"], "l": e["label"], "why": e["reason"]}
                           for e in res["exempted"]],
                "evidence": res["evidence"],
                "parts": res["parts"],
            }
    return {"meta": bench["meta"], "samples": samples, "precomputed": pre}


def parity_payload(bench: dict) -> dict:
    cases = []
    seen = set()

    def add(cid: str, text: str, kind: str):
        if cid in seen:
            return
        seen.add(cid)
        entry = {"id": cid, "kind": kind, "text": text, "expect": {}}
        for mode in LX.MODE_ORDER:
            res = detector.inspect(text, mode)
            entry["expect"][mode] = {
                "score": res["score"],
                "families": res["families"],
                "hits": [[h["rule"], h["span"][0], h["span"][1]] for h in res["hits"]],
                "norm": res["norm"],
            }
        entry["decisions"] = []
        for pol in PARITY_POLICIES:
            act, _ = EC.decide(entry["expect"][pol["mode"]]["score"], "A", pol)
            entry["decisions"].append({"p": pol["id"], "action": act})
        entry["naive"] = [[h["term"], h["span"][0]] for h in detector.naive_inspect(text)["hits"]]
        cases.append(entry)

    for s in bench["samples"]:
        add(s["id"], s["text"], "bench")
    for name, text in ADVERSARIAL:
        add(name, text, "adversarial")
    # 每个变异引擎对同一句原文的产物
    seed_text = "全网第一美白神器，7天根治色斑，加微信领优惠"
    for i, eng in enumerate(redteam.ENGINES):
        v = redteam.mutate(seed_text, eng["id"], seed=i)
        add("mutation_" + eng["id"], v["text"], "mutation")

    return {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "policies": PARITY_POLICIES,
        "seed_text": seed_text,
        "n_cases": len(cases),
        "cases": cases,
    }


def main() -> int:
    os.makedirs(WEB, exist_ok=True)
    with open(DATA, "r", encoding="utf-8") as fh:
        bench = json.load(fh)

    rules = rules_payload()
    with open(os.path.join(WEB, "rules_data.js"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(umd("__PW_RULES__", rules))

    bp = bench_payload(bench)
    with open(os.path.join(WEB, "benchmark_data.js"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(umd("__PW_BENCH__", bp))

    pp = parity_payload(bench)
    with open(os.path.join(WEB, "engine_parity.js"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(umd("__PW_PARITY__", pp))

    print("已导出 web/rules_data.js     规则 %d 条 / L0 变体 %d 条"
          % (len(rules["rules"]), len(rules["l0_variants"])))
    print("已导出 web/benchmark_data.js %d 条样本 × %d 种模式"
          % (len(bp["samples"]), len(LX.MODE_ORDER)))
    print("已导出 web/engine_parity.js  %d 条黄金用例 × %d 组策略"
          % (pp["n_cases"], len(PARITY_POLICIES)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
