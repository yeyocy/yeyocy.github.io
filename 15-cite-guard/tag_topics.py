"""给语料库每条条文标注领域。一次性生成，写回 laws.json 的 topic 字段。"""
from __future__ import annotations

import json
import pathlib

# 按 (法名, 条文号) 精确标注；未标注的按法名默认领域
DEFAULT_BY_LAW = {
    "民法典": None,          # 民法典跨编，必须逐条标
    "劳动合同法": "劳动",
    "劳动法": "劳动",
    "消费者权益保护法": "消费",
    "广告法": "广告",
    "个人信息保护法": "个人信息",
    "反不正当竞争法": "竞争",
    "刑法": "刑事",
    "民事诉讼法": "诉讼",
}

ARTICLE_TOPIC = {
    # 民法典
    ("民法典", 143): "总则",
    ("民法典", 153): "总则",
    ("民法典", 154): "总则",
    ("民法典", 188): "诉讼",
    ("民法典", 465): "合同",
    ("民法典", 490): "合同",
    ("民法典", 496): "合同",
    ("民法典", 497): "合同",
    ("民法典", 509): "合同",
    ("民法典", 563): "合同",
    ("民法典", 577): "合同",
    ("民法典", 584): "合同",
    ("民法典", 585): "合同",
    ("民法典", 1079): "婚姻家庭",
    ("民法典", 1084): "婚姻家庭",
    ("民法典", 1165): "侵权",
    ("民法典", 1179): "侵权",
    ("民法典", 1191): "侵权",
    ("民法典", 1213): "侵权",
}


def main():
    p = pathlib.Path(__file__).parent / "corpus" / "laws.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    n = 0
    for law in d["laws"]:
        name = law["law"]
        for art in law["articles"]:
            topic = ARTICLE_TOPIC.get((name, art["article"])) or DEFAULT_BY_LAW.get(name) or "总则"
            art["topic"] = topic
            n += 1
    p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    from collections import Counter
    print("tagged", n, Counter(a["topic"] for law in d["laws"] for a in law["articles"]))


if __name__ == "__main__":
    main()
