"""完整流程：标注集 → 判定 → 指标 → 规则归因 → 阈值取舍 → 消融实验。

运行：python pipeline.py
"""
from __future__ import annotations

import json
import pathlib

from moderation.dataset import build
from moderation.eval import ablation, run, threshold_sweep
from moderation.rules import ALL_RULES, THRESHOLD

ROOT = pathlib.Path(__file__).parent
OUT = ROOT / "out"


def section(t: str):
    print("\n" + "=" * 70)
    print(t)
    print("=" * 70)


def main():
    OUT.mkdir(exist_ok=True)
    rows = build(ROOT / "data" / "dataset.json")
    print(f"标注集 {len(rows)} 条｜规则 {len(ALL_RULES)} 条"
          f"（L1 {sum(1 for r in ALL_RULES if r.level=='L1')} / "
          f"L2 {sum(1 for r in ALL_RULES if r.level=='L2')} / "
          f"L3 {sum(1 for r in ALL_RULES if r.level=='L3')}）")

    # ── ① 基础指标 ──────────────────────────────────
    section("① 基础指标（按现有阈值）")
    res = run(rows)
    m = res["overall"]
    print(f"阈值：block ≥{THRESHOLD['block']}｜review ≥{THRESHOLD['review']}")
    print(f"  精确率 {m['precision']:.1%}｜召回 {m['recall']:.1%}｜F1 {m['f1']:.3f}")
    print(f"  误伤率 {m['false_positive_rate']:.1%}")
    print(f"  TP {m['tp']}｜FP {m['fp']}｜TN {m['tn']}｜FN {m['fn']}")

    # ── ② 规则归因 ──────────────────────────────────
    section("② 规则归因（哪条规则在制造误伤）")
    print(f"{'规则':22s} {'层级':4s} {'命中':>4} {'真违规':>5} {'误伤':>4} {'精确率':>7}")
    print("-" * 60)
    for r in res["per_rule"]:
        mark = " !" if r["on_normal"] >= 2 else ""
        print(f"{r['code']:22s} {r['level']:4s} {r['hits']:4d} "
              f"{r['on_violation']:5d} {r['on_normal']:4d} "
              f"{r['precision']:6.0%}{mark}")

    noisy = [r for r in res["per_rule"] if r["on_normal"] > 0]
    print(f"\n有误伤的规则 {len(noisy)} 条：")
    for r in noisy:
        print(f"  {r['code']}：{r['on_normal']} 条正常内容被命中，精确率 {r['precision']:.0%}")

    # ── ③ 阈值取舍 ──────────────────────────────────
    section("③ 阈值取舍（召回 vs 误伤）")
    sweep = threshold_sweep(rows)
    print(f"{'拦截线':>6} {'人工线':>6} {'精确率':>7} {'召回':>7} {'F1':>7} {'误伤率':>7}")
    print("-" * 52)
    for s in sweep:
        star = " ←当前" if s["block_line"] == THRESHOLD["block"] else ""
        print(f"{s['block_line']:6d} {s['review_line']:6d} {s['precision']:6.1%} "
              f"{s['recall']:6.1%} {s['f1']:6.3f} {s['false_positive_rate']:6.1%}{star}")

    best = max(sweep, key=lambda x: x["f1"])
    print(f"\nF1 最优在拦截线 {best['block_line']}（F1 {best['f1']:.3f}，"
          f"召回 {best['recall']:.0%}，误伤 {best['false_positive_rate']:.0%}）")

    # ── ④ 消融：每条争议规则值不值得开 ──────────────
    section("④ 消融实验（关掉某条规则会怎样）")
    contested = [r["code"] for r in res["per_rule"] if r["on_normal"] > 0][:5]
    abl = []
    for code in contested:
        a = ablation(rows, code)
        abl.append(a)
        print(f"  {code}")
        print(f"    召回 {a['before']['recall']:.1%} → {a['after']['recall']:.1%} "
              f"（降 {a['recall_delta']:.1%}）")
        print(f"    误伤 {a['before']['false_positive_rate']:.1%} → {a['after']['false_positive_rate']:.1%} "
              f"（降 {a['fp_delta']:.1%}）")
        print(f"    结论：{a['verdict']}")

    # ── ⑤ 漏判分析 ──────────────────────────────────
    section("⑤ 漏判与误判明细")
    fn = [r for r in res["results"] if r["gold"] in ("block", "review") and r["action"] == "pass"]
    fp = [r for r in res["results"] if r["gold"] == "pass" and r["action"] in ("block", "review")]
    print(f"漏判 {len(fn)} 条（该拦没拦）：")
    for r in fn[:6]:
        print(f"  [{r['gold']}] {r['text'][:40]}")
    print(f"\n误判 {len(fp)} 条（正常被拦）：")
    for r in fp[:8]:
        print(f"  {r['text'][:44]}")
        print(f"    命中：{[h['code'] for h in r['hits']]}")

    # ── 保存 ────────────────────────────────────────
    (OUT / "report.json").write_text(json.dumps({
        "overall": m, "per_rule": res["per_rule"], "sweep": sweep,
        "ablation": abl,
        "fn": [{"text": r["text"], "gold": r["gold"], "hits": [h["code"] for h in r["hits"]]} for r in fn],
        "fp": [{"text": r["text"], "action": r["action"], "hits": [h["code"] for h in r["hits"]]} for r in fp],
    }, ensure_ascii=False, indent=1), encoding="utf-8")

    (OUT / "results.json").write_text(json.dumps(res["results"], ensure_ascii=False, indent=1),
                                      encoding="utf-8")
    print(f"\n产物：{OUT}")


if __name__ == "__main__":
    main()
