# -*- coding: utf-8 -*-
"""把 Python 侧的规则表、预设、黄金轨迹导出成前端可直接 <script> 加载的 JS。

    python tools/build_bundle.py

产物（三个，全部由脚本生成，禁止手改）：
    web/rules_data.js    6 负向 / 6 正向 / 4 平台基准曲线 / 仿真系数 / 改装结构 / 分镜模板
    web/bundle_data.js   6 个预设脚本、垂类元数据、数据集摘要
    web/engine_parity.js 黄金轨迹：Python 算出来的标准答案，供 node 侧重放比对

为什么规则表要导出而不是在 JS 里再抄一份
--------------------------------------
抄一份的下场是「Python 说 3s 留存 87.3%、页面显示 84.1%」，然后没人说得清谁对。
这里只有一处词库与一处系数，JS 引擎只负责**执行**。跨语言一致性由
tools/parity_check.js 守门，tests.py 会直接调它，不通过整个测试套就挂。
"""

from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
WEB = os.path.join(ROOT, "web")
DATA = os.path.join(ROOT, "data")

from hooklab import analyzer as A          # noqa: E402
from hooklab import remixer as RX          # noqa: E402
from hooklab import rules as R             # noqa: E402
from hooklab import storyboard as SB       # noqa: E402


def write_js(name: str, var: str, payload, compact: bool = False) -> str:
    """UMD 形态：浏览器挂 window.<var>，Node 里 module.exports 直接拿到对象。"""
    path = os.path.join(WEB, name)
    if compact:
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    else:
        body = json.dumps(payload, ensure_ascii=False, indent=1)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("/* 由 tools/build_bundle.py 生成，请勿手改 */\n")
        fh.write("(function (root, factory) {\n")
        fh.write("  if (typeof module === 'object' && module.exports) { module.exports = factory(); }\n")
        fh.write("  else { root.%s = factory(); }\n" % var)
        fh.write("}(typeof self !== 'undefined' ? self : this, function () {\n  return ")
        fh.write(body)
        fh.write(";\n}));\n")
    return path


def rules_payload() -> dict:
    return {
        "version": "1.0.0",
        "config": {
            "cps2": R.CPS2, "sent_end": R.SENT_END, "closers": R.CLOSERS,
            "punct": R.PUNCT, "whitespace": R.WHITESPACE,
            "cn_digits": R.CN_DIGITS, "cn_units": R.CN_UNITS,
            "unit_chars": R.UNIT_CHARS, "money_units": R.MONEY_UNITS,
            "time_units": R.TIME_UNITS,
            # 字典按插入序导出成二元数组，JS 侧顺序一致地建表
            "cn_digit_val": [[k, v] for k, v in R.CN_DIGIT_VAL.items()],
            "cn_unit_val": [[k, v] for k, v in R.CN_UNIT_VAL.items()],
            "cn_big_val": [[k, v] for k, v in R.CN_BIG_VAL.items()],
            "max_body_chars": R.MAX_BODY_CHARS,
            "window_cs": R.WINDOW_CS,
            "shot_sequence": R.SHOT_SEQUENCE,
            "subject_max": R.SUBJECT_MAX,
            "clause_end": R.CLAUSE_END,
            "sim": dict(R.SIM), "score": dict(R.SCORE),
        },
        "platforms": [{
            "key": p["key"], "label": p["label"], "short": p["short"], "note": p["note"],
            "anchors": p["anchors"], "rev_per_1k": p["rev_per_1k"], "cpm": p["cpm"],
            "curve": R.build_baseline(p["anchors"]),
        } for p in R.PLATFORMS],
        "windows": R.WINDOWS,
        "negatives": R.NEGATIVES,
        "positives": R.POSITIVES,
        "lexicons": {
            "conflict": R.CONFLICT_TOKENS, "cta": R.CTA_TOKENS,
            "concrete_nouns": R.CONCRETE_NOUNS, "action_verbs": R.ACTION_VERBS,
        },
        "remix": R.REMIX,
        "metric_words": R.METRIC_WORDS,
        "twists": R.TWISTS,
        "object_nouns": R.OBJECT_NOUNS,
        "identity_pairs": R.IDENTITY_PAIRS,
        "identity_tokens": R.IDENTITY_TOKENS,
        "storyboard": {
            "templates": R.SHOT_TEMPLATES, "mood_rules": R.MOOD_RULES,
            "mood_default": R.MOOD_DEFAULT, "shot_max": R.SHOT_MAX, "shot_min": R.SHOT_MIN,
            "prompt_keys": SB.PROMPT_KEYS,
        },
        "verticals": R.VERTICALS,
    }


def bundle_payload() -> dict:
    with open(os.path.join(DATA, "scripts_60.json"), "r", encoding="utf-8") as fh:
        main_set = json.load(fh)
    with open(os.path.join(DATA, "holdout_12.json"), "r", encoding="utf-8") as fh:
        hold_set = json.load(fh)
    return {
        "version": "1.0.0",
        "presets": R.PRESETS,
        "verticals": R.VERTICALS,
        "datasets": {
            "main": {
                "n": len(main_set["samples"]), "high": main_set["meta"]["high"],
                "low": main_set["meta"]["low"],
                "verticals": main_set["meta"]["verticals"],
                "label_source": main_set["meta"]["label_source"],
            },
            "holdout": {"n": len(hold_set["samples"]), "note": hold_set["meta"]["note"]},
        },
        "revenue_formula": RX.revenue_formula(),
        "engine_formula": "r[t] = r[t-1] - r[t-1]×平台相对衰减(t)×窗口倍率 - 断崖额外流失",
    }


# ---------------------------------------------------------------------------
# 黄金轨迹：Python 的标准答案，Node 侧重放同一批输入逐字段比对
# ---------------------------------------------------------------------------
def parity_cases() -> dict:
    with open(os.path.join(DATA, "scripts_60.json"), "r", encoding="utf-8") as fh:
        main_set = json.load(fh)
    with open(os.path.join(DATA, "holdout_12.json"), "r", encoding="utf-8") as fh:
        hold_set = json.load(fh)

    cases: list[dict] = []
    for p in R.PRESETS:
        cases.append({"id": "preset_" + p["id"], "platform": p["platform"], "text": p["text"]})
    # 同一篇稿子换平台，检验「基准曲线」这条数据也真的同源
    for p in R.PRESETS[:3]:
        cases.append({"id": "preset_%s_xhs" % p["id"], "platform": "xhs", "text": p["text"]})
    for row in main_set["samples"][:8]:
        cases.append({"id": "main_" + row["id"], "platform": "kuaishou", "text": row["text"]})
    for row in main_set["samples"][12:16]:
        cases.append({"id": "main_" + row["id"] + "_dy", "platform": "douyin", "text": row["text"]})
    for row in hold_set["samples"][:6]:
        cases.append({"id": "hold_" + row["id"], "platform": "bilibili", "text": row["text"]})

    # 边界：空串 / 单字 / 全角 / 纯英文 / 只有标点 / 超长复读 / 数字混排
    edges = [
        ("edge_empty", ""),
        ("edge_one_char", "看"),
        ("edge_punct", "。。。！！！？？"),
        ("edge_fullwidth", "ＡＩ漫剧：第３集，３９９９元，１７分钟；９０％的人没看懂。"),
        ("edge_english", "I tested 3 phones. The cheapest one won. Watch till the end."),
        ("edge_numbers", "价格 9.9 元，续航 12 小时，第 3 次退货，差 1/1.3 档。"),
        ("edge_long", "大家好，今天我来分享一下我的想法。" * 8),
        ("edge_newlines", "\n\n第一句。\n\n\n第二句！\n"),
    ]
    for eid, text in edges:
        cases.append({"id": eid, "platform": "douyin", "text": text})

    return {"cases": cases, "generated_from": "hooklab/analyzer.py + remixer.py + storyboard.py"}


def golden(cases: list[dict]) -> list[dict]:
    out = []
    for c in cases:
        r = A.analyze(c["text"], c["platform"])
        rmx = RX.remix_all(c["text"], c["platform"])
        board = SB.compile_storyboard(c["text"], c["platform"])
        out.append({
            "id": c["id"],
            "platform": c["platform"],
            "expect": {
                "label": r["scores"]["label"], "quality": r["scores"]["quality"],
                "hook": r["scores"]["hook"], "idx": r["scores"]["retention_index"],
                "pen": r["scores"]["pen_total"], "bo": r["scores"]["bo_total"],
                "net": r["scores"]["net"],
                "retention_pm": r["retention_pm"],
                "baseline_pm": r["baseline_pm"],
                "metrics": {
                    "r3": r["retention_pm"][3], "r8": r["retention_pm"][8],
                    "r15": r["retention_pm"][15], "r30": r["retention_pm"][30],
                    "sum_pm": r["metrics"]["sum_pm"],
                    "avg_watch_sec": r["metrics"]["avg_watch_sec"],
                    "eff_vv_rate": r["metrics"]["eff_vv_rate"],
                },
                "revenue": {"eff_vv": r["revenue"]["eff_vv"], "rev": r["revenue"]["rev"],
                            "ad_rev": r["revenue"]["ad_rev"]},
                "negatives": [{"code": h["code"], "window": h["window"], "spans": h["spans"]}
                              for h in r["negatives"]],
                "positives": [{"code": h["code"], "window": h["window"], "spans": h["spans"]}
                              for h in r["positives"]],
                "cliffs": [{"t": c2["t"], "code": c2["code"], "drop_pm": c2["drop_pm"]}
                           for c2 in r["cliffs"]],
                "windows": [{"key": w["key"], "mult": w["mult"], "pen": w["pen"],
                             "bo": w["bo"], "abs_start": w["abs_start"], "abs_end": w["abs_end"],
                             "text": w["text"], "cliff_extra": w["cliff_extra"]}
                            for w in r["windows"]],
                "marks": len(r["marks"]),
                "segments": [[s["s"], s["e"], s["chars"], s["dur_cs"], s["window"]]
                             for s in r["segments"]],
                "summary": r["summary"],
                "remix": {
                    "best": rmx["best"],
                    "variants": [{
                        "code": v["code"], "hook": v["hook"], "text": v["text"],
                        "d3": v["gains"]["d3_pp"], "d15": v["gains"]["d15_pp"],
                        "d30": v["gains"]["d30_pp"], "d_eff_vv": v["gains"]["d_eff_vv"],
                        "d_rev": v["gains"]["d_rev"],
                        "after_retention": v["after"]["retention_pm"],
                        "after_label": v["after"]["label"],
                    } for v in rmx["variants"]],
                },
                "storyboard": {
                    "n": board["n"],
                    "shots": [{"idx": s["idx"], "t0": s["t0"], "t1": s["t1"],
                               "dur": s["dur"], "size": s["size"], "camera": s["camera"],
                               "subject": s["subject"], "line": s["line"],
                               "prompt_zh": s["prompt_zh"], "prompt_en": s["prompt_en"]}
                              for s in board["shots"]],
                    "prompt_zh": board["prompt_zh"], "prompt_en": board["prompt_en"],
                },
            },
        })
    return out


def main() -> int:
    os.makedirs(WEB, exist_ok=True)
    p1 = write_js("rules_data.js", "__HL_RULES__", rules_payload())
    p2 = write_js("bundle_data.js", "__HL_DATA__", bundle_payload())

    parity = parity_cases()
    parity["golden"] = golden(parity["cases"])
    p3 = write_js("engine_parity.js", "__HL_PARITY__", parity, compact=True)

    for p in (p1, p2, p3):
        print("  %7.1f KB  %s" % (os.path.getsize(p) / 1024.0, os.path.relpath(p, ROOT)))
    print("  用例数：%d（含 %d 条边界）" % (len(parity["cases"]), 8))
    return 0


if __name__ == "__main__":
    sys.exit(main())
