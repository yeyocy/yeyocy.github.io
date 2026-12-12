# -*- coding: utf-8 -*-
"""把 Python 侧的规则表、数据集、黄金轨迹导出成前端能直接 <script> 加载的 JS。

    python tools/build_bundle.py

产物（三个，全部由脚本生成，禁止手改）：
    web/rules_data.js     18 类红灯 / 硬门槛 / 5 维词库 / AI 味词库 / 改写规则
    web/bundle_data.js    Tab 1 的 5 个案例、Tab 4 的 120 条校招池、Tab 3 的 90 条样本
    web/engine_parity.js  黄金轨迹：Python 算出来的标准答案，供 node 侧重放比对

为什么规则表要导出而不是在 JS 里另抄一份
--------------------------------------
抄一份的下场是「Python 说命中 3 条、页面说命中 2 条」，然后花半天找不出谁对。
这里只有一处词库，JS 引擎只负责执行。跨语言一致性由 tools/parity_check.js 守门，
tests.py 会直接调它，不通过就整个测试套挂掉。
"""

from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
WEB = os.path.join(ROOT, "web")
DATA = os.path.join(ROOT, "data")

from radar import ai_smell, funnel as FN, jd_xray  # noqa: E402


def write_js(name: str, var: str, payload) -> str:
    """导出成 UMD 形态：浏览器里挂到 window.<var>，Node 里 module.exports 直接拿到对象。

    这一点很关键——node 侧的 parity_check.js 要 require 同一份文件，
    如果只写 `root.__OR_RULES__ = ...`，Node 拿到的是被挂过属性的空对象。
    """
    path = os.path.join(WEB, name)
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
        "xray": {
            "rules": jd_xray.RULES,
            "hard_gates": jd_xray.HARD_GATES,
            "dim_order": jd_xray.DIM_ORDER,
            "dim_label": jd_xray.DIM_LABEL,
            "dim_short": jd_xray.DIM_SHORT,
            "dim_lexicon": jd_xray.DIM_LEXICON,
            "role_families": jd_xray.ROLE_FAMILIES,
            "resume_profiles": jd_xray.RESUME_PROFILES,
            "resume_by_family": jd_xray.RESUME_BY_FAMILY,
            "positive_signals": jd_xray.POSITIVE_SIGNALS,
            "verdict_text": jd_xray.VERDICT_TEXT,
            "summary_tpl": jd_xray.SUMMARY_TPL,
            "critical_weight": jd_xray.CRITICAL_WEIGHT,
            "amber_min": jd_xray.AMBER_MIN,
            "verdict_red": jd_xray.VERDICT_RED,
        },
        "smell": {
            # 全部转成数组：JS 对象的键顺序虽然按插入序，但数组更明确，也方便前端列表渲染
            "buzzwords": [[k, v[0], v[1]] for k, v in ai_smell.BUZZWORDS.items()],
            "template_phrases": [[p, w, why] for p, w, why in ai_smell.TEMPLATE_PHRASES],
            "struct_patterns": ai_smell.STRUCT_PATTERNS,
            "jd_jargon": [[p, w, why] for p, w, why in ai_smell.JD_JARGON],
            "self_praise": [[p, w] for p, w in ai_smell.SELF_PRAISE],
            "plain_map": [[k, v] for k, v in ai_smell.PLAIN_MAP.items()],
            "rewrite_rules": [[p, r, l] for p, r, l in ai_smell.REWRITE_RULES],
            "levels": [{"lo": lo, "hi": hi, "name": n, "advice": a, "color": c}
                       for lo, hi, n, a, c in ai_smell.LEVELS],
            "concrete_tools": ai_smell.CONCRETE_TOOLS,
            "repeat_salute": ai_smell.REPEAT_SALUTE,
            "teacher": ai_smell.TEACHER,
            "quantity": ai_smell.QUANTITY.pattern,
        },
    }


def bundle_payload() -> dict:
    with open(os.path.join(DATA, "campus_top120.json"), "r", encoding="utf-8") as fh:
        campus = json.load(fh)
    with open(os.path.join(DATA, "funnel_90.json"), "r", encoding="utf-8") as fh:
        funnel = json.load(fh)
    return {
        "version": "1.0.0",
        "presets": jd_xray.PRESETS,
        "campus": {
            "meta": campus["meta"],
            "track_labels": campus["track_labels"],
            "samples": campus["samples"],
        },
        "funnel": {
            "meta": funnel["meta"],
            "samples": funnel["samples"],
            "stages": FN.STAGES,
        },
        "smell_corpus": ai_smell.SELFTEST_CORPUS,
    }


def parity_cases() -> dict:
    with open(os.path.join(DATA, "jd_eval_40.json"), "r", encoding="utf-8") as fh:
        bench = json.load(fh)
    with open(os.path.join(DATA, "campus_top120.json"), "r", encoding="utf-8") as fh:
        campus = json.load(fh)

    xray_cases = []
    for p in jd_xray.PRESETS:
        xray_cases.append({"id": "preset_" + p["id"], "text": p["text"]})
    for row in bench["samples"][:8]:
        xray_cases.append({"id": "eval_" + row["id"], "text": row["text"]})
    for row in bench["holdout2"][:2]:
        xray_cases.append({"id": "hold2_" + row["id"], "text": row["text"]})
    for row in campus["samples"][:3]:
        xray_cases.append({"id": "campus_" + row["id"], "text": row["jd_text"]})
    # 边界：空串 / 极短 / 全角 / 纯英文 / 超长复读
    xray_cases.append({"id": "edge_empty", "text": ""})
    xray_cases.append({"id": "edge_short", "text": "招人"})
    xray_cases.append({"id": "edge_fullwidth", "text": "ＡＩ产品经理：熟悉Ｐｙｔｈｏｎ，周末双休，９６５；９８５院校优先。"})
    xray_cases.append({"id": "edge_english", "text": "AI Product Intern. 985 preferred. Work 5 days a week."})
    xray_cases.append({"id": "edge_long", "text": "岗位职责：负责内容运营。\n" + "单休，能接受高强度加班。" * 40})

    smell_cases = []
    for row in ai_smell.SELFTEST_CORPUS[:6]:
        smell_cases.append({"id": "corpus_" + row["id"], "text": row["text"], "jd": ""})
    for row in ai_smell.HOLDOUT_CORPUS[:4]:
        smell_cases.append({"id": "hold_" + row["id"], "text": row["text"], "jd": ""})
    jd_sample = bench["samples"][0]["text"]
    smell_cases.append({"id": "echo_high", "jd": jd_sample,
                        "text": "岗位职责：负责逾期案件的电话沟通与案件回款跟进，对重点客户需现场等候、上门走访，协助整理诉讼材料。"})
    smell_cases.append({"id": "echo_low", "jd": jd_sample,
                        "text": "您好，我在律所实习时整理过一批合同，主要做条款比对，一天八份。想问问这个岗位审哪类文本？"})
    smell_cases.append({"id": "smell_empty", "text": "", "jd": ""})
    smell_cases.append({"id": "smell_short", "text": "你好", "jd": ""})
    smell_cases.append({"id": "smell_numbered", "jd": "",
                        "text": "1. 我具备扎实的数据分析能力；2. 我拥有良好的跨部门协同经验；3. 我对贵司的业务有深入理解。期待与您进一步沟通！"})
    smell_cases.append({"id": "smell_repeat", "jd": "",
                        "text": "老师好，我是应聘运营岗的同学。老师好，我的优势是执行力强、抗压能力强。老师好，希望老师能看一下我的简历。"})
    smell_cases.append({"id": "smell_long", "jd": "",
                        "text": "尊敬的HR您好，非常荣幸能与您沟通。" * 20})

    return {"xray_cases": xray_cases, "smell_cases": smell_cases,
            "generated_from": "radar/jd_xray.py + radar/ai_smell.py"}


def golden(parity: dict) -> dict:
    xray = []
    for c in parity["xray_cases"]:
        r = jd_xray.inspect(c["text"])
        xray.append({
            "id": c["id"],
            "expect": {
                "verdict": r["verdict"], "score": r["score"],
                "red_weight": r["red_weight"], "amber_weight": r["amber_weight"],
                "gate_weight": r["gate_weight"], "red_count": r["red_count"],
                "hits": [{"code": h["code"], "spans": h["spans"]} for h in r["hits"]],
                "gates": [{"code": g["code"], "spans": g["spans"]} for g in r["gates"]],
                "marks": len(r["marks"]),
                "positives": [p["code"] for p in r["positives"]],
                "dims_raw": r["dims"]["raw"], "dims_pct": r["dims"]["pct"], "dims_top": r["dims"]["top"],
                "family": r["dims"]["family"]["key"],
                "resume": r["resume"]["code"],
                "summary": r["summary"],
                "openings": [o["tag"] for o in r["openings"]],
                "opening_scores": r["opening_scores"],
            },
        })
    smell = []
    for c in parity["smell_cases"]:
        d = ai_smell.diagnose(c["text"], c["jd"])
        smell.append({
            "id": c["id"],
            "jd": c["jd"],
            "expect": {
                "score": d["score"], "raw_score": d["raw_score"], "boost": d["boost"],
                "level": d["level"], "parts": d["parts"], "chars": d["chars"],
                "hits": [{"part": h["part"], "term": h["term"], "penalty": h["penalty"],
                          "spans": h["spans"]} for h in d["hits"]],
                "rewrite_text": d["rewrite"]["text"],
                "rewrite_skeleton": d["rewrite"]["skeleton"],
                "facts": d["rewrite"]["facts"],
            },
        })
    return {"xray": xray, "smell": smell}


def main() -> int:
    os.makedirs(WEB, exist_ok=True)
    p1 = write_js("rules_data.js", "__OR_RULES__", rules_payload())
    p2 = write_js("bundle_data.js", "__OR_DATA__", bundle_payload())

    parity = parity_cases()
    parity["golden"] = golden(parity)
    p3 = write_js("engine_parity.js", "__OR_PARITY__", parity)

    for p in (p1, p2, p3):
        print("  %6.1f KB  %s" % (os.path.getsize(p) / 1024.0, p))
    print("  用例数：xray %d / smell %d" % (len(parity["xray_cases"]), len(parity["smell_cases"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
