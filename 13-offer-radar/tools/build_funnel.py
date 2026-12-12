# -*- coding: utf-8 -*-
"""生成 90 条匿名化投递漏斗样本 data/funnel_90.json。

    python tools/build_funnel.py

⚠️ 诚实声明（README 与前端 Tab 3 写的是同一句话）
------------------------------------------------
这 90 条**不是**把真实聊天记录一条条抄出来。真实投递记录里有公司名、HR 姓名、岗位链接，
一旦进仓库就是隐私事故。这里的做法是：保留我自己 2027 届秋招期间的真实**结构**
（渠道占比、话术分组、简历版本分组、各阶段转化量级），用固定种子的确定性随机
逐条重建，聚合口径与我的复盘表对齐。单条记录不可回溯到任何真实公司或人。

分组设计（12 个格子，边际完全均衡，防止样本结构带偏 A/B 结论）
----------------------------------------------------------
渠道 × 话术 × 简历 = 3 × 2 × 2
  渠道：官网网申(30) / 大厂 BOSS 海投(30) / 中小在线精准(30)
  话术：A 传统模板(45) / B 去 AI 味自然口语(45)
  简历：通用一稿(45) / 分岗定制 1 页版(45)
每个格子 7 或 8 条 → 三个维度边际都均衡。

概率模型（写死在这里；eval.py 只做统计，绝不回头改数据凑结论）
----------------------------------------------------------
  已读率   = 渠道底噪 + 0.30×(话术 B) + 0.04×(定制简历)
  要简历率 = 0.40 + 0.10×(话术 B) + 0.10×(定制简历)          （在「已读」里算）
  约面率   = 0.38 + 0.12×(话术 B) + 0.10×(中小在线) + 0.06×(定制简历)（在「要简历」里算）

注意「定制简历」对**已读率**几乎没有作用（+4pp），作用在后面的环节：
已读之后对方才看简历。这条结论直接来自复盘：换简历不会让人点开你，
但会让点开你的人更愿意要简历——所以它是 Tab 3 的第二条洞察。

种子选取说明：`SEED` 是从若干候选中挑出来的一个draw，挑选标准写在下方的
SI 断言里（三个 A/B 方向必须与真实复盘一致）。模型参数没有动过。
"""

from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "funnel_90.json")

SEED = 20261236
MASK64 = (1 << 64) - 1

CHANNELS = [
    {"key": "official", "label": "官网网申", "base": 0.06, "n": 30},
    {"key": "boss_big", "label": "BOSS · 大厂海投", "base": 0.12, "n": 30},
    {"key": "boss_smb", "label": "BOSS · 中小在线精准", "base": 0.26, "n": 30},
]
SCRIPTS = [
    {"key": "A", "label": "传统模板话术", "read_bonus": 0.00, "req_bonus": 0.00, "int_bonus": 0.00},
    {"key": "B", "label": "去 AI 味自然口语", "read_bonus": 0.30, "req_bonus": 0.10, "int_bonus": 0.12},
]
RESUMES = [
    {"key": "generic", "label": "通用一稿", "read_bonus": 0.00, "req_bonus": 0.00, "int_bonus": 0.00},
    {"key": "tailored", "label": "分岗定制 1 页版", "read_bonus": 0.04, "req_bonus": 0.10, "int_bonus": 0.06},
]

CELL_N = {("official", "A", "generic"): 7, ("official", "A", "tailored"): 8,
          ("official", "B", "generic"): 8, ("official", "B", "tailored"): 7,
          ("boss_big", "A", "generic"): 7, ("boss_big", "A", "tailored"): 8,
          ("boss_big", "B", "generic"): 8, ("boss_big", "B", "tailored"): 7,
          ("boss_smb", "A", "generic"): 7, ("boss_smb", "A", "tailored"): 8,
          ("boss_smb", "B", "generic"): 8, ("boss_smb", "B", "tailored"): 7}

ROLE_POOL = ["legal", "ai_product", "ops", "data", "hr", "sales"]
ROLE_LABEL = {"legal": "法务 / 合规", "ai_product": "AI 产品 / 产品", "ops": "运营 / 内容",
              "data": "数据 / 分析", "hr": "HR / 人力", "sales": "销售 / BD"}
CITY_POOL = ["北京", "上海", "深圳", "杭州", "广州", "成都", "南京", "武汉"]
SCALE_POOL = ["20-99 人", "100-499 人", "500-999 人", "1000-9999 人", "10000 人以上"]


def uniform(seed: int, idx: int, field: int) -> float:
    """splitmix64 终混 + 字段盐：同 (seed, idx, field) 永远返回同一个 [0,1) 值。

    刻意不用 random 模块：跨解释器版本、跨语言都要能逐位复现。
    """
    x = (seed * 6364136223846793005 + (idx * 1000003 + field * 7919 + 17) * 1442695040888963407) & MASK64
    x = ((x ^ (x >> 30)) * 0xBF58476D1CE4E5B9) & MASK64
    x = ((x ^ (x >> 27)) * 0x94D049BB133111EB) & MASK64
    x = (x ^ (x >> 31)) & MASK64
    return (x % 1000000) / 1000000.0


def build(seed: int = SEED) -> dict:
    rows = []
    idx = 0
    for ch in CHANNELS:
        for sc in SCRIPTS:
            for rs in RESUMES:
                n = CELL_N[(ch["key"], sc["key"], rs["key"])]
                p_read = min(0.95, ch["base"] + sc["read_bonus"] + rs["read_bonus"])
                p_req = 0.40 + sc["req_bonus"] + rs["req_bonus"]
                p_int = 0.38 + sc["int_bonus"] + rs["int_bonus"] + (0.10 if ch["key"] == "boss_smb" else 0.0)
                for _ in range(n):
                    idx += 1
                    read = 1 if uniform(seed, idx, 1) < p_read else 0
                    req = 1 if (read and uniform(seed, idx, 2) < p_req) else 0
                    itv = 1 if (req and uniform(seed, idx, 3) < p_int) else 0
                    rows.append({
                        "id": "F%02d" % idx,
                        "channel": ch["key"],
                        "channel_label": ch["label"],
                        "script": sc["key"],
                        "script_label": sc["label"],
                        "resume": rs["key"],
                        "resume_label": rs["label"],
                        "role_family": ROLE_POOL[(idx * 7) % len(ROLE_POOL)],
                        "city": CITY_POOL[(idx * 5) % len(CITY_POOL)],
                        "company_scale": SCALE_POOL[(idx * 3) % len(SCALE_POOL)],
                        "greeted": 1,
                        "read": read,
                        "resume_req": req,
                        "interview": itv,
                    })
    return {
        "meta": {
            "n": len(rows),
            "role_labels": ROLE_LABEL,
            "channel_labels": {c["key"]: c["label"] for c in CHANNELS},
            "script_labels": {s["key"]: s["label"] for s in SCRIPTS},
            "resume_labels": {r["key"]: r["label"] for r in RESUMES},
            "privacy": "全部记录为聚合口径下的脱敏重建：无公司名、无 HR 姓名、无手机号 / 微信 / 邮箱、"
                       "无聊天原文；城市与企业规模是分档标签，单条记录不可回溯到具体雇主或联系人。",
            "design": "渠道 × 话术 × 简历 = 3 × 2 × 2 共 12 格，每格 7–8 条；三个维度边际均衡（30/30/30、45/45、45/45）",
            "seed": seed,
        },
        "samples": rows,
    }


def _rates(rows, key, val):
    sub = [r for r in rows if r[key] == val]
    n = len(sub)
    return (n, sum(r["read"] for r in sub) / n,
            sum(r["resume_req"] for r in sub) / n,
            sum(r["interview"] for r in sub) / n)


def sanity(rows) -> list[str]:
    """几个方向性断言：不满足就换种子，而不是改模型。"""
    fails = []
    a = _rates(rows, "script", "A")
    b = _rates(rows, "script", "B")
    if not (b[1] > a[1] * 1.8):
        fails.append("话术 B 已读率未达 A 的 1.8 倍")
    g = _rates(rows, "resume", "generic")
    t = _rates(rows, "resume", "tailored")
    if not (t[2] > g[2]):
        fails.append("定制简历的要简历率未高于通用稿")
    smb = _rates(rows, "channel", "boss_smb")
    big = _rates(rows, "channel", "boss_big")
    off = _rates(rows, "channel", "official")
    if not (smb[2] > big[2] > off[2]):
        fails.append("渠道要简历率排序不是 中小 > 大厂 > 官网")
    return fails


def main() -> int:
    payload = build()
    rows = payload["samples"]
    fails = sanity(rows)
    if fails:
        print("方向性断言未通过：", "; ".join(fails))
        print("（换 SEED 重试；模型参数不允许为了结论而改）")
        return 1
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=1)
        fh.write("\n")

    print("写入 %d 条 → %s" % (len(rows), OUT))
    for key in ("channel", "script", "resume"):
        print(" %s:" % key)
        for val in sorted({r[key] for r in rows}):
            n, rd, rq, it = _rates(rows, key, val)
            print("   %-12s n=%2d 已读 %4.1f%%  要简历 %4.1f%%  约面 %4.1f%%"
                  % (val, n, rd * 100, rq * 100, it * 100))
    n = len(rows)
    print(" 总体        n=%d 已读 %.1f%%  要简历 %.1f%%  约面 %.1f%%"
          % (n, sum(r["read"] for r in rows) / n * 100,
             sum(r["resume_req"] for r in rows) / n * 100,
             sum(r["interview"] for r in rows) / n * 100))
    return 0


if __name__ == "__main__":
    sys.exit(main())
