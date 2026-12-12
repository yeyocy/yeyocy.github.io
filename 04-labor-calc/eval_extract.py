#!/usr/bin/env python
"""抽取评测：自然语言 → 事实，字段级准确率。

为什么要分 dev / test 两套：
    规则是照着 dev 集的错误改出来的，dev 上的 100% 是「背答案」，没有意义。
    只有没参与调参的 test 集，才反映真实泛化能力。
    这个区分本身就是工程素养的一部分 —— 也是面试里可以讲的一个点。

指标口径：
    漏抽 = 标注有、但没抽出来（对下游是静默失败，最危险）
    错抽 = 抽出来了、但值不对（会被后续计算放大）
    准确率 = 正确 / 标注有该字段的条数

用法：
    python eval_extract.py                  # dev + test 都跑
    python eval_extract.py --split test
    python eval_extract.py --extractor llm
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from lc.extract import get_extractor

ROOT = Path(__file__).resolve().parent
SPLITS = {
    "dev": ROOT / "data" / "cases" / "nl_cases.json",
    "test": ROOT / "data" / "cases" / "nl_test.json",
}

FIELD_ORDER = [
    "存在劳动关系", "入职日", "离职日", "月工资", "解除方式", "解除理由",
    "签书面合同", "缴纳社保", "加班_工作日小时", "加班_休息日小时",
    "加班_法定节假日小时", "年休假_应休",
]


def _w(s: str) -> int:
    return sum(2 if "\u4e00" <= ch <= "\u9fff" else 1 for ch in s)


def _pad(s: str, n: int) -> str:
    return s + " " * max(0, n - _w(s))


def _same(a, b) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(float(a) - float(b)) < 0.01
    return str(a).strip() == str(b).strip()


def evaluate(cases: list[dict], ex) -> tuple[dict, list[tuple], int, int]:
    stats: dict[str, dict[str, int]] = {}
    errors: list[tuple] = []
    tot = ok = 0

    for c in cases:
        got = ex.extract(c["text"])
        for field, want in c["expect"].items():
            s = stats.setdefault(field, {"total": 0, "ok": 0, "miss": 0, "wrong": 0})
            s["total"] += 1
            tot += 1
            if field not in got.facts:
                s["miss"] += 1
                errors.append((c["id"], field, "漏抽", str(want), "—", c.get("note", "")))
            elif _same(got.facts[field], want):
                s["ok"] += 1
                ok += 1
            else:
                s["wrong"] += 1
                errors.append((c["id"], field, "错抽", str(want),
                               str(got.facts[field]), c.get("note", "")))
    return stats, errors, ok, tot


def report(title: str, stats: dict, errors: list, ok: int, tot: int, show_errors: bool) -> None:
    print("═" * 80)
    print(f" {title}　准确率 {ok}/{tot} = {ok / tot * 100:.1f}%")
    print("═" * 80)
    print(f" {_pad('字段', 20)}{_pad('标注', 6)}{_pad('正确', 6)}{_pad('漏抽', 6)}{_pad('错抽', 6)}准确率")
    print(" " + "─" * 76)
    for f in FIELD_ORDER:
        s = stats.get(f)
        if not s:
            continue
        acc = s["ok"] / s["total"] * 100
        print(f" {_pad(f, 20)}{_pad(str(s['total']), 6)}{_pad(str(s['ok']), 6)}"
              f"{_pad(str(s['miss']), 6)}{_pad(str(s['wrong']), 6)}{acc:5.1f}%")

    if errors and show_errors:
        print()
        print(" ── 错误清单 " + "─" * 66)
        for cid, field, kind, want, got_v, note in errors:
            print(f"  {cid:<6} {_pad(field, 18)} [{kind}] 期望 {want}　实际 {got_v}")
            if note:
                print(f"         场景：{note}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="案情抽取评测")
    ap.add_argument("--extractor", default="auto", choices=["auto", "rule", "llm"])
    ap.add_argument("--split", default="both", choices=["dev", "test", "both"])
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args(argv)

    ex = get_extractor(args.extractor)
    names = ["dev", "test"] if args.split == "both" else [args.split]

    results = {}
    for name in names:
        cases = json.loads(SPLITS[name].read_text(encoding="utf-8"))
        stats, errors, ok, tot = evaluate(cases, ex)
        results[name] = (ok, tot)
        report(f"【{name}】{len(cases)} 条样例", stats, errors, ok, tot,
               show_errors=(name != "dev" or args.verbose))
        print()

    if len(results) == 2:
        dev_ok, dev_tot = results["dev"]
        test_ok, test_tot = results["test"]
        print("═" * 80)
        print(" 结论")
        print("═" * 80)
        print(f" dev   {dev_ok}/{dev_tot} = {dev_ok / dev_tot * 100:.1f}%　"
              f"（规则是照着这批改的，属于调参集，数字偏乐观）")
        print(f" test  {test_ok}/{test_tot} = {test_ok / test_tot * 100:.1f}%　"
              f"（未参与调参，反映真实泛化能力）")
        gap = dev_ok / dev_tot * 100 - test_ok / test_tot * 100
        print(f"\n 泛化差距 {gap:.1f} 个百分点 —— 这就是规则抽取的天花板，"
              f"也是接模型抽取的理由。")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
