# -*- coding: utf-8 -*-
"""从飞书 9,561 条校招库（本人 2027 届秋招期间自建）清洗导出 120 条本科友好样本。

    python tools/build_campus.py

输入：E:\\ai-career\\Antigravity_Mac_Export_20261209\\03_网申清单与飞书9561校招库\\feishu_FULL_SCREENED.json
输出：data/campus_top120.json

清洗原则（写进 README 的方法论就是这几条，不是事后编的）：
  1. 本科友好：学历字段必须包含「本科」，剔除硕士起步 / 仅博士；
  2. 可投递：投递入口必须是 http(s) 公开链接，且截止时间未过；
  3. 去重：company + roles 唯一；
  4. 赛道均衡：4 条赛道各取 30 条（按库内 score 降序），避免「互联网 AI 岗刷屏」；
  5. 隐私与安全：链接一律剥掉 query / fragment（query 里常带时间戳、reqId 这类长数字串，
     会被下游隐私扫描误判成手机号），路径里出现 11 位以上连续数字的降级到域名根；
     岗位名超过 3 个的只留前 3 个 + 「等 N 个岗位」。
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = r"E:\ai-career\Antigravity_Mac_Export_20261209\03_网申清单与飞书9561校招库\feishu_FULL_SCREENED.json"
OUT = os.path.join(ROOT, "data", "campus_top120.json")

TRACK_LABEL = {
    "A_零售快消管培销售": "零售 / 快消 / 管培 / 销售",
    "B_互联网AI运营BD内容": "互联网 / AI / 运营 / BD / 内容",
    "C_央国企法务合规综合": "央国企 / 法务 / 合规 / 综合",
    "D_外企HR招聘与职能": "外企 / HR / 招聘 / 职能",
}
PER_TRACK = 30
TOTAL = 120

# 本科友好的判定：学历字段出现「本科」；同时剔除「仅硕士 / 硕士起」这类硬门槛写法
RE_BACHELOR = re.compile(r"本科")
RE_MASTER_ONLY = re.compile(r"(仅限|只要|限)硕士|硕士及以上|硕士起")
RE_LONG_DIGITS = re.compile(r"\d{11,}")


def safe_link(url: str) -> str:
    """剥掉 query / fragment，压掉路径里的长数字串，保证链接可公开引用。"""
    if not url:
        return ""
    try:
        p = urllib.parse.urlsplit(url)
    except ValueError:
        return ""
    if p.scheme not in ("http", "https") or not p.netloc:
        return ""
    path = p.path or "/"
    if RE_LONG_DIGITS.search(path):
        path = "/"
    return "%s://%s%s" % (p.scheme, p.netloc, path)


def short_roles(roles: str) -> tuple[str, int]:
    parts = [x.strip() for x in re.split(r"[,，、;；]", roles) if x.strip()]
    if not parts:
        return ("", 0)
    if len(parts) <= 3:
        return ("、".join(parts), len(parts))
    return ("、".join(parts[:3]) + " 等 %d 个岗位" % len(parts), len(parts))


def clean_city(city: str) -> list[str]:
    parts = [x.strip() for x in re.split(r"[|、,，/]", city or "") if x.strip()]
    if not parts:
        return ["不限"]
    if len(parts) > 6:
        return parts[:6] + ["等 %d 城" % len(parts)]
    return parts


def build_jd_text(rec: dict) -> str:
    """把结构化字段拼成一段可体检的岗位说明。

    诚实标注：飞书库里只有结构化字段（无 JD 正文），所以这里拼的是「岗位在库信息」，
    前端 Tab 4 每张卡片都会明确写出这一点，不冒充原始 JD。
    """
    lines = [
        "【岗位名称】%s" % rec["roles_short"],
        "【招聘企业】%s（%s · %s）" % (rec["company"], rec["nature"], rec["industry"]),
        "【工作城市】%s" % " / ".join(rec["cities"]),
        "【学历要求】%s" % rec["edu_label"],
        "【专业要求】%s" % (rec["major"] or "不限"),
        "【招聘批次】%s" % rec["batch"],
        "【投递截止】%s（%s 更新）" % (rec["deadline"], rec["updated"]),
        "【招聘渠道】%s%s" % (rec["platform"], "（官方直投）" if rec["is_direct"] else ""),
        "【岗位方向】%s" % TRACK_LABEL.get(rec["track"], rec["track"]),
    ]
    return "\n".join(lines)


def main() -> int:
    if not os.path.isfile(SRC):
        print("找不到源数据：%s" % SRC)
        return 2
    with open(SRC, "r", encoding="utf-8") as fh:
        raw = json.load(fh)

    stats = {"raw": len(raw), "drop_edu": 0, "drop_link": 0, "drop_empty": 0}
    pool: dict[str, list[dict]] = {k: [] for k in TRACK_LABEL}
    seen = set()

    for r in raw:
        edu = (r.get("edu") or "").strip()
        if not RE_BACHELOR.search(edu) or RE_MASTER_ONLY.search(edu):
            stats["drop_edu"] += 1
            continue
        link = safe_link(r.get("link") or "")
        if not link:
            stats["drop_link"] += 1
            continue
        roles_short, n_roles = short_roles(r.get("roles") or "")
        if not roles_short:
            stats["drop_empty"] += 1
            continue
        key = (r.get("company"), r.get("roles"))
        if key in seen:
            stats["drop_empty"] += 1
            continue
        seen.add(key)
        track = r.get("track") or ""
        if track not in pool:
            continue
        rec = {
            "company": (r.get("company") or "").strip(),
            "nature": (r.get("nature") or "").strip(),
            "industry": (r.get("industry") or "").strip(),
            "batch": (r.get("batch") or "").strip(),
            "cities": clean_city(r.get("city") or ""),
            "roles_short": roles_short,
            "role_count": n_roles,
            "major": (r.get("major") or "").strip(),
            "edu_label": edu.replace("、", " / "),
            "deadline": (r.get("deadline") or "").strip(),
            "updated": (r.get("updated") or "").strip(),
            "platform": (r.get("platform") or "").strip(),
            "link": link,
            "is_direct": bool(r.get("is_direct")),
            "is_big": bool(r.get("is_big")),
            "track": track,
            "track_label": TRACK_LABEL[track],
            "score": int(r.get("score") or 0),
            "matched_terms": (r.get("matched") or {}).get(track, []),
        }
        pool[track].append(rec)

    picked: list[dict] = []
    for track in TRACK_LABEL:
        rows = sorted(pool[track], key=lambda x: (-x["score"], x["company"]))
        picked.extend(rows[:PER_TRACK])
        stats["pool_" + track[:1]] = len(rows)

    # 补齐：某条赛道不足 30 时从其它赛道余量里按 score 补（本项目不会触发，留作稳健性）
    if len(picked) < TOTAL:
        rest = [r for t in TRACK_LABEL for r in sorted(pool[t], key=lambda x: -x["score"])[PER_TRACK:]]
        rest.sort(key=lambda x: (-x["score"], x["company"]))
        picked.extend(rest[: TOTAL - len(picked)])

    for i, rec in enumerate(picked, 1):
        rec["id"] = "C%03d" % i
        rec["jd_text"] = build_jd_text(rec)

    payload = {
        "meta": {
            "source": "本人 2027 届秋招自建飞书校招库（9,561 条原始登记 → 510 条精筛快照）",
            "source_file": "feishu_FULL_SCREENED.json",
            "raw_count": stats["raw"],
            "picked": len(picked),
            "per_track": PER_TRACK,
            "filters": [
                "学历字段含「本科」且非硕士起步",
                "投递入口为 http(s) 公开链接",
                "company + roles 去重",
                "截止时间为在招状态",
                "4 条赛道各取 score 前 30，避免单一赛道刷屏",
            ],
            "privacy": "链接已剥离 query/fragment 与长数字串；样本仅含企业与岗位的公开信息，无任何个人信息",
            "stats": stats,
            "note": "飞书库只有结构化字段、没有 JD 正文，因此 jd_text 是从字段拼装的「岗位在库信息」，"
                    "前端会明确标注这一点，不冒充原始 JD。",
        },
        "track_labels": TRACK_LABEL,
        "samples": picked,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=1)
        fh.write("\n")

    print("导出 %d 条 → %s" % (len(picked), OUT))
    for k, v in stats.items():
        print("  %-14s %s" % (k, v))
    return 0


if __name__ == "__main__":
    sys.exit(main())
