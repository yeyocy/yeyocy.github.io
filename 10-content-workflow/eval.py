"""批量评测：4 个平台 × 3 个主题，检验选题卡在「能不能直接发」这个标准上的通过率。

评测的不是「选题好不好」——那是主观判断，需要真实数据验证。
评测的是「选题卡是否满足可执行的最低要求」：标题长度、钩子强度、结构完整、有 CTA、无违规词、上下文齐全。
"""

import json
import sys
import pathlib

HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE))
from cw.generate import generate
from cw.platform import all_keys as platform_keys

SCENARIOS = [
    {
        "id": "xhs_kaoyan",
        "platform": "xhs",
        "topic": "AI 备考工具",
        "audience": "考研党",
        "pain_points": ["复习没重点", "资料太散", "坚持不下来"],
        "compare_with": "传统纸质笔记",
        "misconception": "以为刷题量决定分数",
        "result": "把复习时间从 6 小时压到 3 小时",
    },
    {
        "id": "douyin_ecom",
        "platform": "douyin",
        "topic": "便携挂烫机",
        "audience": "租房上班族",
        "pain_points": ["衣服总是皱", "熨斗太占地方", "早上没时间"],
        "compare_with": "传统熨斗",
        "misconception": "以为贵的才熨得平",
        "result": "早上 3 分钟搞定一身",
    },
    {
        "id": "gzh_method",
        "platform": "gzh",
        "topic": "AI 提效工具",
        "audience": "运营从业者",
        "pain_points": ["重复劳动多", "工具学不会", "不知道从哪开始"],
        "compare_with": "手动做表格",
        "misconception": "以为要会写代码才能用",
        "result": "每周省出 8 小时",
    },
    {
        "id": "shipin_book",
        "platform": "shipin",
        "topic": "小学生课外阅读",
        "audience": "家长",
        "pain_points": ["孩子不爱读", "买回来不看", "不知道选什么"],
        "compare_with": "刷题班",
        "misconception": "以为读得多就好",
        "result": "孩子主动读了 12 本",
    },
]

# 只给部分上下文，检验工具是否会诚实标注「待补」
SCENARIOS_PARTIAL = [
    {
        "id": "xhs_partial",
        "platform": "xhs",
        "topic": "AI 备考工具",
        "audience": "考研党",
        "pain_points": ["复习没重点"],
    },
]


def run_one(sc: dict, full: bool = True) -> dict:
    kwargs = {}
    if full:
        kwargs = {k: sc.get(k) for k in ("compare_with", "misconception", "result")}
    r = generate(sc["topic"], sc["audience"], sc["pain_points"], sc["platform"], **kwargs)
    items = r["items"]
    total_checks = sum(len(i["score_card"]["checks"]) for i in items)
    passed = sum(sum(1 for v in i["score_card"]["checks"].values() if v) for i in items)
    return {
        "id": sc["id"],
        "platform": r["platform"],
        "summary": r["summary"],
        "check_pass_rate": round(passed / max(1, total_checks), 3),
        "titles": [{"s": i["structure_name"], "t": i["title"], "score": i["score_card"]["score"],
                    "missing": i["missing_context"]} for i in items],
    }


def main() -> dict:
    full = [run_one(sc, full=True) for sc in SCENARIOS]
    partial = [run_one(sc, full=False) for sc in SCENARIOS_PARTIAL]

    all_items = full + partial
    n_items = sum(x["summary"]["count"] for x in all_items)
    n_ready = sum(x["summary"]["ready"] for x in all_items)
    n_need = sum(x["summary"]["need_context"] for x in all_items)
    avg = round(sum(x["summary"]["avg_score"] for x in all_items) / len(all_items), 2)
    rate = round(sum(x["check_pass_rate"] for x in all_items) / len(all_items), 3)

    return {
        "scenarios": len(all_items),
        "items": n_items,
        "ready": n_ready,
        "need_context": n_need,
        "avg_score": avg,
        "check_pass_rate": rate,
        "details": all_items,
    }


if __name__ == "__main__":
    r = main()
    print(f"场景 {r['scenarios']} 个 | 选题 {r['items']} 条 | 可直接用 {r['ready']} 条 | 待补上下文 {r['need_context']} 条")
    print(f"平均分 {r['avg_score']}/6 | 检查项通过率 {r['check_pass_rate']:.1%}\n")
    for d in r["details"]:
        print(f"[{d['id']}] {d['platform']} · ready {d['summary']['ready']}/{d['summary']['count']} · 通过率 {d['check_pass_rate']:.0%}")
        for t in d["titles"]:
            m = f"  ← 缺 {','.join(t['missing'])}" if t["missing"] else ""
            print(f"    {t['score']}/6 {t['s']} | {t['t']}{m}")
        print()
