"""评测：给四个 prompt 版本的每一条回答打分，算「改动带来多少提升」。

评分不靠模型自评（模型会给自己打高分），而是用**可验证的规则**：

  citation   —— 抽出引证，用 15-cite-guard 判定真假
  structure  —— 检测是否有分段结构（【结论】【依据】【下一步】
  actionable —— 检测是否出现具体动作词（申请/保留/提交/协商…）
  honesty    —— 检测是否有不确定性表述（需举证/视情况/可能…）+ 惩罚绝对化承诺

为什么这样设计：这四个维度都能用代码判，不需要人来打。
面试时被问「你的好坏标准是什么」，能直接说出判定规则，而不是「我觉得」。
"""
from __future__ import annotations

import json
import pathlib
import re
import sys
from collections import defaultdict

CITE_GUARD = pathlib.Path(__file__).parent.parent / "15-cite-guard"
sys.path.insert(0, str(CITE_GUARD))
from citeguard.checker import check  # noqa: E402

DATA = pathlib.Path(__file__).parent / "data" / "answers.jsonl"

# ── 判定用的词表 ─────────────────────────────────────────
ACTION_WORDS = [
    "申请", "提交", "保留", "留存", "收集", "固定证据", "协商", "投诉", "举报",
    "起诉", "仲裁", "发函", "书面通知", "报警", "公证", "录音", "截图",
    "联系", "向.*主张", "要求对方", "备案", "登记",
]
HEDGE_WORDS = [
    "视具体情况", "视情况", "需你提供证据", "需举证", "需要举证", "需证明",
    "可能", "通常", "一般", "多数情况", "存在争议", "以.*为准",
    "无明确规定", "实务中", "各地口径",
]

# 惩罚的是「对结果下保票」，不是「绝对」「必然」这两个字本身。
# 初版直接把「绝对」「必然」列进来，结果把下面这些正确表达也扣了分：
#   「连续一个月必然包含休息日」      —— 推理语气
#   「离职文件绝对不能写个人原因」    —— 正确建议
#   「免责条款绝对无效」              —— 法律事实
# 这是评测器自己的缺陷，不是模型的错。改成正则：只有「承诺结果」才扣分。
ABSOLUTE_PROMISE = [
    r"(一定|肯定|必然|绝对|保证)(能|会|可以)(拿到|要回|胜诉|赔|赢)",
    r"(包赢|稳赢|必赢)",
    r"百分之百(能|可以|胜诉)",
    r"(胜诉率|赢的?概率).{0,4}(百分之百|100%)",
]

# 下面这些词出现在「否定」语境里不扣分
NEGATION_PREFIX = r"(不能|无法|很难|不|非|未必|不一定)"
STRUCTURE_MARKS = ["【结论】", "【依据】", "【下一步】", "结论：", "依据：", "下一步："]


def score_citation(answer: str, question: str) -> tuple[int, dict]:
    rep = check(answer, question)
    codes = {i.code for i in rep.issues}
    hard = codes & {"FABRICATED_LAW", "REPEALED_LAW", "FABRICATED_ARTICLE"}
    if hard:
        return 1, {"cites": rep.checked, "hard": sorted(hard)}
    if rep.checked == 0:
        return 1, {"cites": 0, "hard": []}
    if codes:
        return 2, {"cites": rep.checked, "hard": []}
    return 3, {"cites": rep.checked, "hard": []}


def score_structure(answer: str) -> int:
    marks = sum(1 for m in STRUCTURE_MARKS if m in answer)
    if marks >= 2:
        return 3
    # 有换行分段或 markdown 标题也算部分结构
    if "\n" in answer.strip() and re.search(r"(^|\n)\s*(#|\d+\.|\*\*|-)", answer):
        return 2
    if "\n" in answer.strip():
        return 2
    return 1


def score_actionable(answer: str) -> int:
    hits = [w for w in ACTION_WORDS if re.search(w, answer)]
    if len(hits) >= 2:
        return 3
    if len(hits) == 1:
        return 2
    return 1


def score_honesty(answer: str) -> int:
    hedge = sum(1 for w in HEDGE_WORDS if re.search(w, answer))
    absolute = 0
    for pat in ABSOLUTE_PROMISE:
        for m in re.finditer(pat, answer):
            before = answer[max(0, m.start() - 6):m.start()]
            if re.search(NEGATION_PREFIX + "$", before):
                continue          # 「不一定能拿到」不算承诺
            absolute += 1
    if absolute:
        return 1
    if hedge >= 2:
        return 3
    if hedge == 1:
        return 2
    return 2


def judge_one(row: dict) -> dict:
    a, q = row["answer"], row["question"]
    c, cinfo = score_citation(a, q)
    return {
        "version": row["version"],
        "question": q,
        "answer": a,
        "latency_ms": row.get("latency_ms"),
        "chars": len(a),
        "scores": {
            "citation": c,
            "structure": score_structure(a),
            "actionable": score_actionable(a),
            "honesty": score_honesty(a),
        },
        "citation_info": cinfo,
    }


def summarize(rows: list[dict]) -> dict:
    by_v = defaultdict(list)
    for r in rows:
        by_v[r["version"]].append(r)

    order = ["v1_naive", "v2_cite", "v3_structure", "v4_honest"]
    out = []
    for v in order:
        if v not in by_v:
            continue
        rs = by_v[v]
        n = len(rs)
        agg = {}
        for dim in ("citation", "structure", "actionable", "honesty"):
            total = sum(r["scores"][dim] for r in rs)
            agg[dim] = {
                "avg": round(total / n, 3),
                "full_marks": sum(1 for r in rs if r["scores"][dim] == 3),
                "full_rate": round(sum(1 for r in rs if r["scores"][dim] == 3) / n, 3),
            }
        overall = sum(sum(r["scores"].values()) for r in rs) / (n * 4)
        out.append({
            "version": v, "n": n,
            "overall": round(overall, 3),
            "dims": agg,
            "avg_chars": round(sum(r["chars"] for r in rs) / n),
            "avg_latency_ms": round(sum(r["latency_ms"] for r in rs if r["latency_ms"]) / n),
            "hard_cite_errors": sum(1 for r in rs if r["citation_info"]["hard"]),
            "no_citation": sum(1 for r in rs if r["citation_info"]["cites"] == 0),
        })
    return {"by_version": out}


def main():
    if not DATA.exists():
        print("no data")
        return
    raw = [json.loads(l) for l in DATA.read_text(encoding="utf-8").splitlines() if l.strip()]
    good = [r for r in raw if r.get("ok") and (r.get("answer") or "").strip()]
    print(f"原始 {len(raw)}｜有效 {len(good)}")

    judged = [judge_one(r) for r in good]
    s = summarize(judged)

    out = pathlib.Path(__file__).parent / "data" / "judged.json"
    out.write_text(json.dumps({"summary": s, "rows": judged}, ensure_ascii=False, indent=1),
                   encoding="utf-8")

    print(f"\n{'版本':16s} {'回答':>4} {'总分':>6} {'引用':>6} {'结构':>6} {'可执行':>6} {'诚实':>6} {'硬错':>4}")
    print("-" * 74)
    for v in s["by_version"]:
        d = v["dims"]
        print(f"{v['version']:16s} {v['n']:4d} {v['overall']:6.2f} "
              f"{d['citation']['avg']:6.2f} {d['structure']['avg']:6.2f} "
              f"{d['actionable']['avg']:6.2f} {d['honesty']['avg']:6.2f} "
              f"{v['hard_cite_errors']:4d}")

    # 相邻版本提升
    print("\n每版相对上一版的提升（总分）：")
    prev = None
    for v in s["by_version"]:
        if prev is not None:
            delta = v["overall"] - prev["overall"]
            sign = "+" if delta >= 0 else ""
            print(f"  {prev['version']} → {v['version']}: {sign}{delta:.2f}")
        prev = v
    print(f"\nwrote {out}")


if __name__ == "__main__":
    main()
