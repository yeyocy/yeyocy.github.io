"""给语料库补「每部法律共有多少条」。

为什么必须补：
    只有 43 条正文时，模型引用《劳动法》第 41 条（真实存在）会被判「无法核验」，
    榜单上全是 UNVERIFIABLE，区分度为零。

补了总条数之后可以分开两种完全不同的情况：
    条号 > 总条数      → 确定不存在（FABRICATED_ARTICLE）
    条号 ≤ 总条数      → 真实存在，但本地无正文（UNVERIFIABLE）

注意：总条数按现行版本人工核对录入，属于**缓存数据**，随法律修订会变。
所以判"不存在"时留了安全余量（见 checker 里的 STRICT 逻辑），
宁可漏判编造，也不能冤枉一条正确引证——评测工具自己诬告比不评测更糟。
"""
from __future__ import annotations

import json
import pathlib

# 现行有效版本的总条数（人工核对，标注版本年份）
TOTALS = {
    "民法典": {"total": 1260, "version": "2020", "note": "共七编1260条"},
    "劳动合同法": {"total": 98, "version": "2012修正", "note": ""},
    "劳动法": {"total": 107, "version": "2018修正", "note": ""},
    "消费者权益保护法": {"total": 63, "version": "2013修正", "note": ""},
    "广告法": {"total": 75, "version": "2021修正", "note": ""},
    "个人信息保护法": {"total": 74, "version": "2021", "note": ""},
    "反不正当竞争法": {"total": 33, "version": "2019修正", "note": ""},
    "刑法": {"total": 452, "version": "2023修正", "note": "含修正案，条号至452"},
    "民事诉讼法": {"total": 284, "version": "2023修正", "note": ""},

    # 以下为"真实但本地无正文"的常用法，补总条数以便判断条号是否越界
    "网络安全法": {"total": 79, "version": "2016", "note": ""},
    "数据安全法": {"total": 55, "version": "2021", "note": ""},
    "电子商务法": {"total": 89, "version": "2018", "note": ""},
    "劳动争议调解仲裁法": {"total": 54, "version": "2007", "note": ""},
    "社会保险法": {"total": 98, "version": "2018修正", "note": ""},
    "就业促进法": {"total": 69, "version": "2015修正", "note": ""},
    "食品安全法": {"total": 154, "version": "2021修正", "note": ""},
    "产品质量法": {"total": 74, "version": "2018修正", "note": ""},
    "公司法": {"total": 266, "version": "2023修订", "note": ""},
    "著作权法": {"total": 67, "version": "2020修正", "note": ""},
    "专利法": {"total": 82, "version": "2020修正", "note": ""},
    "商标法": {"total": 73, "version": "2019修正", "note": ""},
    "婚姻法": {"total": 51, "version": "2001修正", "note": "已废止，2021-01-01被民法典取代"},
    "合同法": {"total": 428, "version": "1999", "note": "已废止"},
    "物权法": {"total": 247, "version": "2007", "note": "已废止"},
    "侵权责任法": {"total": 92, "version": "2009", "note": "已废止"},
    "民法通则": {"total": 156, "version": "2009修正", "note": "已废止"},
    "担保法": {"total": 96, "version": "1995", "note": "已废止"},

    # 行政法规 / 部门规章（真实存在，常见于模型引用）
    "生成式人工智能服务管理暂行办法": {"total": 24, "version": "2023", "note": ""},
    "互联网信息服务管理办法": {"total": 28, "version": "2011修订", "note": ""},
    "网络交易监督管理办法": {"total": 56, "version": "2021", "note": ""},
    "未成年人网络保护条例": {"total": 85, "version": "2024", "note": ""},
    "劳动保障监察条例": {"total": 36, "version": "2004", "note": ""},
    "工伤保险条例": {"total": 67, "version": "2010修订", "note": ""},
    "职工带薪年休假条例": {"total": 10, "version": "2008", "note": ""},
    "住房公积金管理条例": {"total": 47, "version": "2019修订", "note": ""},
    "不动产登记暂行条例": {"total": 35, "version": "2019修订", "note": ""},
    "诉讼费用交纳办法": {"total": 56, "version": "2007", "note": ""},
    "广告管理条例": {"total": 22, "version": "1987", "note": ""},
    "网络购买商品七日无理由退货暂行办法": {"total": 24, "version": "2020修订", "note": ""},
    "互联网广告管理办法": {"total": 30, "version": "2023", "note": ""},
    "个人信息出境标准合同办法": {"total": 13, "version": "2023", "note": ""},
    "App违法违规收集使用个人信息行为认定方法": {"total": 6, "version": "2019", "note": ""},
    "常见类型移动互联网应用程序必要个人信息范围规定": {"total": 6, "version": "2021", "note": ""},

    # 司法解释
    "民法典合同编通则司法解释": {"total": 69, "version": "2023", "note": ""},
    "最高人民法院关于审理劳动争议案件适用法律问题的解释（一）": {"total": 55, "version": "2020", "note": ""},
    "最高人民法院关于适用中华人民共和国民法典婚姻家庭编的解释（一）": {"total": 92, "version": "2020", "note": ""},
    "最高人民法院关于审理人身损害赔偿案件适用法律若干问题的解释": {"total": 36, "version": "2022修正", "note": ""},
    "最高人民法院关于审理道路交通事故损害赔偿案件适用法律若干问题的解释": {"total": 26, "version": "2020修正", "note": ""},
    "最高人民法院关于审理民间借贷案件适用法律若干问题的规定": {"total": 31, "version": "2020修正", "note": ""},
}


def main():
    p = pathlib.Path(__file__).parent / "corpus" / "laws.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    d["totals"] = TOTALS

    # 同时把它们加进 known_laws，避免真实行政法规被判"编造"
    known = set(d.get("known_laws", []))
    known |= set(TOTALS)
    d["known_laws"] = sorted(known)

    p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")

    n_with_total = sum(1 for law in d["laws"] if law["law"] in TOTALS)
    print(f"收录总条数 {len(TOTALS)} 部法律/法规")
    print(f"其中有正文的 {n_with_total} 部｜仅名录 {len(TOTALS) - n_with_total} 部")
    print(f"known_laws 共 {len(d['known_laws'])} 条")


if __name__ == "__main__":
    main()
