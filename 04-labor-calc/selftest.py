#!/usr/bin/env python
"""自测：案件断言 + 计算单元测试。

两层验证：
    ① 案件层：每个案例的结论与金额是否符合预期
    ② 公式层：金额函数的边界（封顶、半年折算、加班倍率、11 个月上限）

为什么计算必须有单元测试：
    钱算错是事故，不是 bug。而且法条有大量边界（月工资超社平三倍、年限超 12 年、
    不满六个月按半个月），这些边界如果不测，平时跑对了、一遇到高薪长工龄的案子就错。

用法：
    python selftest.py
    python selftest.py --verbose
"""

from __future__ import annotations

import argparse
import json
import sys
from decimal import Decimal
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from lc import calc
from lc.engine import analyze

ROOT = Path(__file__).resolve().parent
CASES = ROOT / "data" / "cases" / "cases.json"

SEV = {"成立": "✓", "不成立": "✗", "待补证": "?"}


def _w(s: str) -> int:
    return sum(2 if "\u4e00" <= ch <= "\u9fff" else 1 for ch in s)


def _pad(s: str, n: int) -> str:
    return s + " " * max(0, n - _w(s))


# ---------------------------------------------------------------- 公式层

def formula_tests() -> list[tuple[str, bool, str]]:
    out: list[tuple[str, bool, str]] = []

    def check(name: str, got, want):
        ok = abs(float(got) - float(want)) < 0.01
        out.append((name, ok, f"期望 {want}　实际 {got}"))

    # 47 条：年限折算
    check("3年整 → N=3", calc.severance_months("2020-01-01", "2023-01-01"), 3)
    check("3年2个月 → N=3.5", calc.severance_months("2020-01-01", "2023-03-01"), Decimal("3.5"))
    check("3年7个月 → N=4", calc.severance_months("2020-01-01", "2023-08-01"), 4)
    check("不满6个月 → N=0.5", calc.severance_months("2023-01-01", "2023-04-01"), Decimal("0.5"))

    # 47 条第 2 款：三倍封顶
    base, capped = calc.compensation_base(50000, 11761)
    check("月薪5万 vs 社平3倍35283 → 基数封顶", base, Decimal("35283.00"))
    out.append(("封顶标记", capped is True, f"capped={capped}"))
    base2, capped2 = calc.compensation_base(30000, 11761)
    check("月薪3万未超三倍 → 不封顶", base2, Decimal("30000.00"))
    out.append(("未封顶标记", capped2 is False, f"capped={capped2}"))

    # 封顶后年限最高 12 年
    r = calc.severance(50000, "2000-01-01", "2026-01-01", 11761)
    check("封顶后年限压到 12 年", r["months"], 12)
    check("封顶金额 = 35283 × 12", r["amount"], Decimal("423396.00"))

    # 82 条：二倍工资上限 11 个月
    check("未签 14 个月 → 只算 11 个月", calc.double_wage_unsigned(8000, 14)["months"], 11)
    check("二倍工资金额 = 8000 × 11", calc.double_wage_unsigned(8000, 14)["amount"], Decimal("88000.00"))

    # 44 条：加班倍率
    o = calc.overtime(8000, weekday_h=10, restday_h=10, holiday_h=10)
    h = calc.hourly_wage(8000)
    check("工作日 10h × 150%", o["items"][0]["amount"], (h * Decimal("1.5") * 10).quantize(Decimal("0.01")))
    check("休息日 10h × 200%", o["items"][1]["amount"], (h * Decimal("2") * 10).quantize(Decimal("0.01")))
    check("节假日 10h × 300%", o["items"][2]["amount"], (h * Decimal("3") * 10).quantize(Decimal("0.01")))

    # 日工资按 21.75 折算
    check("日工资 = 8000 / 21.75", calc.daily_wage(8000), Decimal("367.82"))

    # 87 条：2N
    d = calc.illegal_termination_damages(12000, "2023-03-01", "2026-05-15")
    check("2N = N × 2", d["amount"], Decimal("84000.00"))

    return out


# ---------------------------------------------------------------- 案件层

def case_tests(verbose: bool = False) -> tuple[int, int]:
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    passed = 0
    for c in cases:
        a = analyze(c["facts"])
        exp = c["expect"]
        got = next((x for x in a.claims if x.id == exp["claim"]), None)
        ok = bool(got) and got.status == exp["status"] and abs(got.amount - exp["amount"]) < 0.01
        passed += 1 if ok else 0

        print(
            f" {'✓' if ok else '✗'} {_pad(c['title'][:24], 26)}"
            f"{_pad(exp['claim'], 20)}"
            f"期望 {exp['status']}/{exp['amount']:>10,.2f}　"
            f"实际 {(got.status if got else '-'):<4}/{got.amount if got else 0:>10,.2f}"
        )
        if not ok or verbose:
            for x in a.claims:
                if x.status == "不成立":
                    continue
                print(f"      {SEV.get(x.status, '·')} {x.name:<24} {x.status:<4} {x.amount:>12,.2f}")
    return passed, len(cases)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="劳动争议计算 · 自测")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args(argv)

    print("═" * 84)
    print(" 一、公式层（边界与倍率）")
    print("═" * 84)
    ft = formula_tests()
    fpass = sum(1 for _, ok, _ in ft if ok)
    for name, ok, detail in ft:
        print(f" {'✓' if ok else '✗'} {_pad(name, 40)}{'' if ok else detail}")
    print(f"\n {fpass}/{len(ft)} 通过")

    print()
    print("═" * 84)
    print(" 二、案件层（结论与金额）")
    print("═" * 84)
    cpass, ctotal = case_tests(args.verbose)
    print(f"\n {cpass}/{ctotal} 通过")

    total_ok = fpass == len(ft) and cpass == ctotal
    print()
    print("═" * 84)
    print(f" 总体 {'全部通过' if total_ok else '存在失败'}"
          f"（{fpass + cpass}/{len(ft) + ctotal}）")
    print("═" * 84)
    return 0 if total_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
