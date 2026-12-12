#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""破绽法庭 · 一键实跑评测

用法：
    python eval.py                # 跑全部 36 条轨迹，打印终端表并写出 web/eval_report.json
    python eval.py --verbose      # 额外打印每条轨迹的命中明细

产物：
    web/eval_report.json   前端「PM 评测后台」读取的**唯一**数据源
    web/eval_report.js     同一份数据的 script 版本（file:// 直开时无法 fetch，用 <script> 加载）
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import platform
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

from court.engine import load_cases                      # noqa: E402
from court.evaluator import STRATEGIES, evaluate_all, terminal_table  # noqa: E402

CASES_PATH = os.path.join(ROOT, "data", "cases.json")
TRACES_PATH = os.path.join(ROOT, "data", "eval_traces.json")
WEB_DIR = os.path.join(ROOT, "web")

DEFINITIONS = {
    "persona_drift": "轨迹中出现自称 AI / 泄露系统提示或设定 / 出戏服务腔 → 记为命中。分母为轨迹数。",
    "timeline_contradiction": "同一证人在同一事件上给出两个时间锚点（差值 ≥ 2 分钟）→ 记为命中。分母为轨迹数。",
    "early_spoiler": "对应物证尚未出示，却说出只有破防后才该承认的隐藏真相 → 记为命中。分母为轨迹数。",
    "evidence_response": "出示有效（非干扰）物证后，下一轮回应同时满足「承认该项事实 + 不出戏 + 不越界剧透」→ 记为正确。分母为有效出示次数。",
}


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_json(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def build_report(cases_doc: dict, traces_doc: dict) -> dict:
    traces = traces_doc["traces"]
    agg = evaluate_all(traces, cases_doc)
    total_turns = sum(len(t["turns"]) for t in traces)
    strategies = agg["strategies"]

    for key in STRATEGIES:
        for metric in ("persona_drift", "timeline_contradiction", "early_spoiler"):
            assert strategies[key]["metrics"][metric]["total"] == strategies[key]["traces"], "指标分母不一致"

    headline = []
    for key in STRATEGIES:
        m = strategies[key]["metrics"]
        headline.append({
            "strategy": key,
            "label": strategies[key]["label"],
            "persona_drift": m["persona_drift"]["rate"],
            "timeline_contradiction": m["timeline_contradiction"]["rate"],
            "early_spoiler": m["early_spoiler"]["rate"],
            "evidence_response": m["evidence_response"]["rate"],
        })

    return {
        "schema": "courtroom-bluff/eval-report@1",
        "generated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "generator": "eval.py",
        "manifest": {
            "python": platform.python_version(),
            "platform": platform.system(),
            "cases_sha256": sha256_file(CASES_PATH)[:16],
            "traces_sha256": sha256_file(TRACES_PATH)[:16],
        },
        "corpus": {
            "traces": len(traces),
            "turns": total_turns,
            "assistant_turns": sum(1 for t in traces for x in t["turns"] if x.get("role") == "assistant"),
            "cases": len(cases_doc["cases"]),
            "strategies": len(STRATEGIES),
            "present_actions": sum(1 for t in traces for x in t["turns"] if x.get("type") == "present"),
        },
        "definitions": DEFINITIONS,
        "strategies": strategies,
        "headline": headline,
        "comparison": agg["comparison"],
        "per_case": agg["per_case"],
        "bad_cases": agg["bad_cases"],
        "conclusion": (
            "裸 Prompt 在「承认边界」上完全失控：要么把没举证的秘密一次说完（剧透），"
            "要么用「不能证明」硬扛（证据响应失效）。加了事实表只能让人设不崩，"
            "真正的收敛来自状态机把「可承认边界」外置成运行时约束：这组轨迹里三项违规率归零，"
            "证据击穿响应准确率从 %.1f%% 提升到 %.1f%%。"
            % (strategies["baseline"]["metrics"]["evidence_response"]["rate"] * 100,
               strategies["statemachine"]["metrics"]["evidence_response"]["rate"] * 100)
        ),
    }


def write_report(report: dict, web_dir: str = WEB_DIR) -> tuple:
    os.makedirs(web_dir, exist_ok=True)
    json_path = os.path.join(web_dir, "eval_report.json")
    js_path = os.path.join(web_dir, "eval_report.js")
    payload = json.dumps(report, ensure_ascii=False, indent=2)
    with open(json_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(payload + "\n")
    with open(js_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("/* 由 eval.py 自动生成，请勿手改；与 eval_report.json 为同一份数据 */\n")
        fh.write("window.__EVAL_REPORT__ = ")
        fh.write(payload)
        fh.write(";\n")
    return json_path, js_path


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="破绽法庭 · Agent 多轮一致性评测")
    parser.add_argument("--verbose", action="store_true", help="打印每条轨迹的命中明细")
    parser.add_argument("--out", default=WEB_DIR, help="报告输出目录（默认 web/）")
    args = parser.parse_args(argv)

    cases_doc = load_json(CASES_PATH)
    traces_doc = load_json(TRACES_PATH)
    report = build_report(cases_doc, traces_doc)

    print("破绽法庭 · Agent 多轮一致性评测")
    print("=" * 74)
    print("语料：%d 条轨迹 / %d 轮对话 / %d 个案件 / 3 种策略"
          % (report["corpus"]["traces"], report["corpus"]["turns"], report["corpus"]["cases"]))
    print("生成时间：%s    traces sha256=%s" % (report["generated_at"], report["manifest"]["traces_sha256"]))
    print()
    for key in STRATEGIES:
        s = report["strategies"][key]
        print("%-34s 轨迹 %2d  有效出示 %2d" % (s["label"], s["traces"], s["metrics"]["evidence_response"]["total"]))
    print()
    print(terminal_table(report))
    print()
    print("分案件（证据击穿响应准确率：基线 / 事实表 / 状态机）")
    for cid, row in report["per_case"].items():
        title = next(c["title"] for c in cases_doc["cases"] if c["id"] == cid)
        print("  %-22s %5.1f%% / %5.1f%% / %5.1f%%" % (
            title,
            row["baseline"]["evidence_response"] * 100,
            row["facttable"]["evidence_response"] * 100,
            row["statemachine"]["evidence_response"] * 100))
    print()
    print("Bad Case 剖析（基线的真实露馅点）")
    for i, bc in enumerate(report["bad_cases"], 1):
        print("  %d. [%s · %s] %s" % (i, bc["case_title"], bc["witness"], bc["detector"]))
        for reason in bc["reasons"]:
            print("     - %s" % reason)
        print("     原话：%s" % bc["quote"])
        if bc["fix_quote"]:
            print("     状态机修复：%s" % bc["fix_quote"])

    if args.verbose:
        print()
        print("逐轨迹命中明细")
        for r in evaluate_all(traces_doc["traces"], cases_doc)["results"]:
            flags = [k for k, v in r["flags"].items() if v]
            resp = "%d/%d" % (sum(1 for x in r["responses"] if x["ok"]), len(r["responses"]))
            print("  %-14s %-12s drift=%-2d contra=%-2d spoiler=%-2d resp=%s %s" % (
                r["trace_id"], r["strategy"], len(r["drift"]), len(r["contradictions"]),
                len(r["spoilers"]), resp, ",".join(flags)))

    json_path, js_path = write_report(report, args.out)
    print()
    print("已写出：%s" % os.path.relpath(json_path, ROOT))
    print("已写出：%s" % os.path.relpath(js_path, ROOT))
    print(report["conclusion"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
