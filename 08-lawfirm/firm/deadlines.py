"""期限引擎：从事实日期推算法定期间，并给出临期告警。

为什么这是律所最该自动化的东西：
    答辩期 15 日、上诉期 15 日、仲裁审限 45 日、仲裁时效 1 年——
    这些数字**错一天就是实体权利受损**，而上诉期一过判决就生效，没有补救。

设计原则：
    1. 只推算，不存储。存下来的期限会过期，过期的期限表比没有更危险。
    2. 每条期限都带法条依据。律师要能一眼核对你算得对不对。
    3. 推算不确定的（如送达日在途）明确标注「推定」，不假装精确。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from .models import STAGES, Case

# 告警阈值（天）
ALERT_WARN = 7
ALERT_URGENT = 3


@dataclass
class Deadline:
    name: str
    date: date
    basis: str                 # 法条依据
    critical: bool = False     # 错过即不可补救
    estimated: bool = False    # 含推定成分
    until_stage: str = "结案"  # 案件推进到这个阶段后，本期限不再需要盯

    def days_left(self, today: date | None = None) -> int:
        return (self.date - (today or date.today())).days

    def level(self, today: date | None = None) -> str:
        d = self.days_left(today)
        if d < 0:
            return "overdue"
        if d <= ALERT_URGENT:
            return "urgent"
        if d <= ALERT_WARN:
            return "warn"
        return "ok"

    def active(self, stage: str) -> bool:
        """案件阶段是否已经越过这个期限。

        用严格小于：stage 推进到 until_stage 本身时，这条期限就算完成了。
        比如「审限届满」的 until_stage 是「判决」——案子已经判了，
        再去提醒「审限还有 25 天」就是噪音。
        """
        try:
            return STAGES.index(stage) < STAGES.index(self.until_stage)
        except ValueError:
            return True

    def ours(self, case: Case) -> bool:
        """这条期限是不是「我方」要履行的。

        答辩期是被告 / 被申请人的义务。代理原告时它只影响对方，
        不该出现在我的待办里 —— 否则律师每天看到的都是别人的期限。
        """
        if "答辩" in self.name:
            role = case.client.role if case.client else ""
            return role in ("被告", "被申请人")
        return True


LEVEL_CN = {"overdue": "已逾期", "urgent": "紧急", "warn": "临期", "ok": "正常"}


def _add(d: date, days: int) -> date:
    return d + timedelta(days=days)


def compute(case: Case) -> list[Deadline]:
    """按程序类型推算全部期限。缺日期就跳过，不瞎猜。

    每条期限都带 until_stage：案件推进过这个阶段后，它就不再需要盯。
    """
    out: list[Deadline] = []
    proc = case.procedure

    # 开庭日对所有程序都是硬提醒
    if (hd := case.d("hearing_date")):
        out.append(Deadline(
            "开庭日", hd, "开庭传票载明时间", critical=True, until_stage="判决",
        ))

    # ---------- 劳动仲裁 ----------
    if proc == "劳动仲裁":
        if (base := case.d("consult_date")):
            out.append(Deadline(
                "仲裁时效届满（自咨询/知情日推算）", _add(base, 365),
                "《劳动争议调解仲裁法》第 27 条",
                critical=True, estimated=True, until_stage="结案",
            ))

        if (fd := case.d("file_date")):
            out.append(Deadline(
                "受理决定届满", _add(fd, 5),
                "《劳动争议调解仲裁法》第 29 条", until_stage="立案",
            ))
            out.append(Deadline(
                "答辩期届满", _add(fd, 5 + 10),
                "《劳动争议调解仲裁法》第 30 条（受理后 5 日送达，被申请人 10 日内答辩）",
                estimated=True, until_stage="举证",
            ))
            out.append(Deadline(
                "仲裁审限届满", _add(fd, 45),
                "《劳动争议调解仲裁法》第 43 条（45 日，复杂可延 15 日）",
                until_stage="判决",
            ))
            out.append(Deadline(
                "审限延长后届满", _add(fd, 60),
                "《劳动争议调解仲裁法》第 43 条第 2 款",
                estimated=True, until_stage="判决",
            ))

        jd = case.d("judgment_date") or case.d("service_date")
        if jd:
            out.append(Deadline(
                "起诉期届满（不服裁决）", _add(jd, 15),
                "《劳动争议调解仲裁法》第 50 条", critical=True, until_stage="结案",
            ))

    # ---------- 民事诉讼一审 ----------
    elif proc == "民一":
        if (fd := case.d("file_date")):
            out.append(Deadline(
                "立案决定届满", _add(fd, 7),
                "《民事诉讼法》第 126 条", until_stage="立案",
            ))
            out.append(Deadline(
                "答辩期届满", _add(fd, 15),
                "《民事诉讼法》第 128 条（被告收到起诉状副本之日起 15 日）",
                estimated=True, until_stage="举证",
            ))
            out.append(Deadline(
                "举证期限届满（不早于）", _add(fd, 15),
                "《民诉证据规定》第 51 条（一审普通程序不少于 15 日）",
                until_stage="开庭",
            ))
            out.append(Deadline(
                "一审审限届满（普通程序）", _add(fd, 180),
                "《民事诉讼法》第 152 条（6 个月）", until_stage="判决",
            ))

        sd = case.d("service_date") or case.d("judgment_date")
        if sd:
            out.append(Deadline(
                "上诉期届满（判决，15 日）", _add(sd, 15),
                "《民事诉讼法》第 171 条", critical=True, until_stage="结案",
            ))
            out.append(Deadline(
                "上诉期届满（裁定，10 日）", _add(sd, 10),
                "《民事诉讼法》第 171 条", critical=True, estimated=True, until_stage="结案",
            ))

    # ---------- 民事诉讼二审 ----------
    elif proc == "民二":
        if (fd := case.d("file_date")):
            out.append(Deadline(
                "二审审限届满", _add(fd, 90),
                "《民事诉讼法》第 183 条（3 个月）", until_stage="判决",
            ))
        if (jd := case.d("judgment_date")):
            out.append(Deadline(
                "再审申请期届满", _add(jd, 180),
                "《民事诉讼法》第 212 条（6 个月）", until_stage="结案",
            ))

    # ---------- 刑事一审 ----------
    elif proc == "刑事":
        if (fd := case.d("file_date")):
            out.append(Deadline(
                "一审审限届满", _add(fd, 60),
                "《刑事诉讼法》第 208 条（2 个月，至迟不超过 3 个月）",
                until_stage="判决",
            ))
        sd = case.d("service_date") or case.d("judgment_date")
        if sd:
            out.append(Deadline(
                "上诉期届满（判决，10 日）", _add(sd, 10),
                "《刑事诉讼法》第 230 条", critical=True, until_stage="结案",
            ))
            out.append(Deadline(
                "上诉期届满（裁定，5 日）", _add(sd, 5),
                "《刑事诉讼法》第 230 条", critical=True, estimated=True, until_stage="结案",
            ))

    out.sort(key=lambda x: x.date)
    return out


def alerts(cases: list[Case], today: date | None = None) -> list[tuple[Case, Deadline]]:
    """全部案件里需要关注的期限，按紧急程度排序。

    只报「当前阶段仍然有效」的期限 —— 已经办完的节点不再打扰。
    """
    today = today or date.today()
    out: list[tuple[Case, Deadline]] = []
    for c in cases:
        if c.archived:
            continue
        for dl in compute(c):
            if not dl.active(c.stage) or not dl.ours(c):
                continue
            if dl.level(today) in ("overdue", "urgent", "warn"):
                out.append((c, dl))
    order = {"overdue": 0, "urgent": 1, "warn": 2}
    out.sort(key=lambda x: (order[x[1].level(today)], x[1].date))
    return out


def checklist(case: Case, today: date | None = None) -> str:
    """渲染成一个可读的期限表。只列当前阶段仍需盯的。"""
    today = today or date.today()
    all_dls = compute(case)
    if not all_dls:
        return f"「{case.title}」暂无法推算期限（缺关键日期）。"

    dls = [d for d in all_dls if d.active(case.stage) and d.ours(case)]
    done = len(all_dls) - len(dls)

    lines = [f"{case.id}｜{case.title}（{case.procedure}·{case.stage}）", ""]
    for d in dls:
        lv = d.level(today)
        n = d.days_left(today)
        mark = {"overdue": "✗", "urgent": "!", "warn": "·", "ok": " "}[lv]
        tail = f"剩 {n} 天" if n >= 0 else f"已逾期 {-n} 天"
        flag = "【关键】" if d.critical else ""
        est = "（推定）" if d.estimated else ""
        lines.append(f" {mark} {d.date.isoformat()}  {d.name}{flag}{est}")
        lines.append(f"     {tail}　{d.basis}")
    if done:
        lines.append("")
        lines.append(f" 另有 {done} 项已随阶段推进完成，不再提醒。")
    return "\n".join(lines)
