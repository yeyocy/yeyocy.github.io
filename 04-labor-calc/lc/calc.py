"""金额计算：纯函数，全部可单元测试。

为什么计算必须由代码做、不能交给模型：
    钱不能算错。模型的输出不确定，同一个案情问两次可能差几百块；
    而经济补偿的公式是《劳动合同法》第 47 条明文规定的，没有任何裁量空间。
    模型该做的是「从自然语言里抽出参数」，不是「算」。

所有金额用 Decimal，精确到分，不用 float —— 0.1 + 0.2 != 0.3 在钱上是事故。
"""

from __future__ import annotations

from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

CENT = Decimal("0.01")

# 《关于职工全年月平均工作时间和工资折算问题的通知》（劳社部发〔2008〕3号）
MONTHLY_WORK_DAYS = Decimal("21.75")
DAILY_HOURS = Decimal("8")


def money(x) -> Decimal:
    if x is None or x == "":
        raise ValueError("金额为空")
    return Decimal(str(x)).quantize(CENT, rounding=ROUND_HALF_UP)


def _num(x) -> Decimal | None:
    """安全取数：空值返回 None，不抛异常。"""
    if x is None or x == "":
        return None
    try:
        return Decimal(str(x))
    except (InvalidOperation, ValueError):
        return None


def _missing(*vals) -> bool:
    return any(v is None or v == "" for v in vals)


# ---------------------------------------------------------------- 日期


def parse_date(s: str | date | None) -> date | None:
    if s is None or s == "":
        return None
    if isinstance(s, date):
        return s
    s = str(s).strip().replace("/", "-").replace(".", "-")
    parts = s.split("-")
    if len(parts) != 3:
        return None
    try:
        return date(int(parts[0]), int(parts[1]), int(parts[2]))
    except ValueError:
        return None


def add_months(d: date, n: int) -> date:
    """日期往后推 n 个月（月末自动取当月最后一天）。"""
    y, m = d.year, d.month + n
    while m > 12:
        m -= 12
        y += 1
    while m <= 0:
        m += 12
        y -= 1
    days = [31, 29 if (y % 4 == 0 and y % 100 != 0) or y % 400 == 0 else 28,
            31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    return date(y, m, min(d.day, days[m - 1]))


def sub_months(d: date, n: int) -> date:
    """日期往前推 n 个月（月末自动取当月最后一天）。"""
    y, m = d.year, d.month - n
    while m <= 0:
        m += 12
        y -= 1
    days = [31, 29 if (y % 4 == 0 and y % 100 != 0) or y % 400 == 0 else 28,
            31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    return date(y, m, min(d.day, days[m - 1]))


def service_months(start: str | date, end: str | date) -> int | None:
    """工作月数（整月，不足一月按实际天数折算不算整月）。"""
    a, b = parse_date(start), parse_date(end)
    if not a or not b or b < a:
        return None
    months = (b.year - a.year) * 12 + (b.month - a.month)
    if b.day < a.day:
        months -= 1
    return max(0, months)


def severance_months(start, end) -> Decimal | None:
    """第 47 条：每满一年一个月；六个月以上不满一年按一年；不满六个月按半个月。

    返回「补偿月数」N。
    """
    m = service_months(start, end)
    if m is None:
        return None
    years, rem = divmod(m, 12)
    if rem >= 6:
        years += 1
    half = Decimal("0.5") if 0 < rem < 6 else Decimal("0")
    return Decimal(years) + half


# ---------------------------------------------------------------- 基数


def compensation_base(monthly_wage, local_avg_wage) -> tuple[Decimal, bool]:
    """第 47 条第 2 款：月工资高于当地上年度职工月平均工资三倍的，按三倍计。

    返回 (计发基数, 是否封顶)。
    """
    wage = money(monthly_wage)
    if not local_avg_wage:
        return wage, False
    cap = money(Decimal(str(local_avg_wage)) * 3)
    if wage > cap:
        return cap, True
    return wage, False


def daily_wage(monthly_wage) -> Decimal:
    """日工资 = 月工资 / 21.75。

    刻意**不在中间步骤舍入**：先舍入再乘小时数，200 小时会累积出 1 块多的误差，
    而这个误差会被当成「模型算错了」。精度只在最终金额上体现一次。
    """
    return Decimal(str(monthly_wage)) / MONTHLY_WORK_DAYS


def hourly_wage(monthly_wage) -> Decimal:
    """小时工资 = 日工资 / 8（同样不舍入）。"""
    return daily_wage(monthly_wage) / DAILY_HOURS


# ---------------------------------------------------------------- 各项金额


def severance(monthly_wage, start, end, local_avg_wage=None) -> dict:
    """经济补偿 N（第 47 条）。"""
    if _missing(monthly_wage, start, end):
        return {"ok": False, "reason": "缺少月工资或入职/离职日期，无法计算"}
    n = severance_months(start, end)
    if n is None:
        return {"ok": False, "reason": "无法计算工作年限"}
    base, capped = compensation_base(monthly_wage, local_avg_wage)
    months = n
    capped_years = False
    if capped and months > 12:
        months = Decimal(12)
        capped_years = True
    amount = money(base * months)
    return {
        "ok": True,
        "months": months,
        "base": base,
        "capped": capped,
        "capped_years": capped_years,
        "amount": amount,
        "formula": f"{base} × {months} 个月",
        "statute": "《劳动合同法》第 47 条",
    }


def illegal_termination_damages(monthly_wage, start, end, local_avg_wage=None) -> dict:
    """违法解除赔偿金 2N（第 87 条）。"""
    s = severance(monthly_wage, start, end, local_avg_wage)
    if not s.get("ok"):
        return s
    return {
        **s,
        "amount": money(s["amount"] * 2),
        "formula": f"{s['base']} × {s['months']} 个月 × 2",
        "statute": "《劳动合同法》第 87 条（按第 47 条标准的二倍）",
        "label": "赔偿金 2N",
    }


def notice_pay(monthly_wage) -> dict:
    """代通知金：1 个月工资（第 40 条，未提前 30 日书面通知）。"""
    if _missing(monthly_wage):
        return {"ok": False, "reason": "缺少月工资，无法计算"}
    return {
        "ok": True,
        "amount": money(monthly_wage),
        "formula": f"{money(monthly_wage)} × 1 个月",
        "statute": "《劳动合同法》第 40 条",
        "label": "代通知金",
        "note": "按劳动者上一个月的工资标准确定。",
    }


def double_wage_unsigned(monthly_wage, months_unsigned: int) -> dict:
    """未签书面劳动合同二倍工资（第 82 条）。

    自用工之日起满一个月的次日至满一年的前一日，最多 11 个月。
    """
    months = max(0, min(int(months_unsigned), 11))
    if _missing(monthly_wage):
        return {"ok": False, "reason": "缺少月工资，无法计算"}
    return {
        "ok": months > 0,
        "months": months,
        "amount": money(Decimal(str(monthly_wage)) * months),
        "formula": f"{money(monthly_wage)} × {months} 个月（上限 11 个月）",
        "statute": "《劳动合同法》第 82 条",
        "label": "未签书面合同二倍工资",
        "note": "该部分性质为惩罚性赔偿，仲裁时效 1 年，自应当订立书面合同之日起算。",
    }


def overtime(monthly_wage, weekday_h=0, restday_h=0, holiday_h=0) -> dict:
    """加班费（第 44 条）：工作日 150%、休息日 200%、法定节假日 300%。"""
    if _missing(monthly_wage):
        return {"ok": False, "reason": "缺少月工资，无法计算"}
    h = hourly_wage(monthly_wage)
    d = daily_wage(monthly_wage)
    hd = money(h)          # 仅用于公式展示
    dd = money(d)
    parts = []
    total = Decimal("0")

    if weekday_h:
        v = money(h * Decimal("1.5") * Decimal(str(weekday_h)))
        total += v
        parts.append({"type": "工作日延时", "hours": weekday_h, "rate": "150%",
                      "amount": v, "formula": f"{hd} × 1.5 × {weekday_h}h"})
    if restday_h:
        v = money(h * Decimal("2") * Decimal(str(restday_h)))
        total += v
        parts.append({"type": "休息日", "hours": restday_h, "rate": "200%",
                      "amount": v, "formula": f"{hd} × 2 × {restday_h}h"})
    if holiday_h:
        v = money(h * Decimal("3") * Decimal(str(holiday_h)))
        total += v
        parts.append({"type": "法定节假日", "hours": holiday_h, "rate": "300%",
                      "amount": v, "formula": f"{hd} × 3 × {holiday_h}h"})

    return {
        "ok": total > 0,
        "amount": money(total),
        "hourly": hd,
        "daily": dd,
        "items": parts,
        "formula": "　".join(f"{p['type']} {p['formula']}" for p in parts) if parts else "",
        "statute": "《劳动合同法》第 44 条",
        "label": "加班费",
        "note": "计算基数为正常工作时间工资，不含加班费本身；日工资按 21.75 天折算，中间不舍入。",
    }


def unused_annual_leave(monthly_wage, days_owed: int, days_taken: int = 0) -> dict:
    """未休年休假折算（《职工带薪年休假条例》第 5 条）。

    应按日工资收入的 300% 支付，其中含正常工作期间工资，故另需支付 200%。
    """
    remain = max(0, int(days_owed) - int(days_taken))
    if _missing(monthly_wage):
        return {"ok": False, "reason": "缺少月工资，无法计算"}
    d = daily_wage(monthly_wage)
    return {
        "ok": remain > 0,
        "days": remain,
        "amount": money(d * Decimal(str(remain)) * Decimal("2")),
        "formula": f"{d} × {remain} 天 × 200%",
        "statute": "《职工带薪年休假条例》第 5 条",
        "label": "未休年休假工资",
        "note": "300% 中已包含正常工资，故另行支付 200%；折算后不足 1 整天的部分不支付。",
    }
