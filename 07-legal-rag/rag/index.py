"""法条检索：BM25 基线 + 同义词扩展。

为什么从 BM25 起步而不是直接上向量：
    本地跑不了 embedding 模型（没 GPU、没 API 额度），BM25 是零依赖的可用基线。
    更重要的是 —— **基线必须存在，否则你无法证明向量检索到底带来了多少提升**。
    「我用了向量检索」不是能力，「向量比 BM25 高 X 个点、成本高 Y 倍」才是。
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LAWS = ROOT / "04-labor-calc" / "data" / "laws_full.json"

# 法律术语的同义词表。手工维护，覆盖不了长尾 —— 这正是它的局限
SYNONYMS: dict[str, list[str]] = {
    "违法解除": ["非法辞退", "无故开除", "违法辞退", "单方辞退", "炒鱿鱼",
                 "开了", "辞了", "让走", "赶走", "无缘无故"],
    "经济补偿": ["补偿金", "经济补偿金", "离职补偿", "补偿"],
    "赔偿金": ["赔偿", "2N", "二倍赔偿", "赔多少", "赔钱"],
    "二倍工资": ["双倍工资", "两倍工资", "未签合同赔偿", "多要钱", "没签合同"],
    "加班费": ["加班工资", "延时工资", "超时工资", "加班"],
    "试用期": ["见习期", "试岗期"],
    "竞业限制": ["竞业禁止", "竞业协议", "不让我去同行", "同行"],
    "社会保险": ["社保", "五险", "交社保"],
    "无固定期限": ["长期合同", "永久合同", "签长期的", "第三次"],
    "经济性裁员": ["裁员", "批量辞退", "裁一批"],
    "代通知金": ["代通知", "一个月工资代通知", "明天就别来"],
    "年休假": ["年假", "带薪休假"],
    "规章制度": ["员工手册", "公司制度", "管理办法", "违纪"],
    "劳务派遣": ["派遣", "外包工"],
    "非全日制": ["兼职", "小时工"],
    "医疗期": ["病假", "患病休假", "生病请假"],
    "孕期": ["怀孕", "孕妇", "产期", "哺乳期"],
}


@dataclass
class Article:
    law: str
    short: str
    num: int
    label: str
    chapter: str
    text: str

    @property
    def key(self) -> str:
        return f"{self.short}:{self.num}"


def load_articles() -> list[Article]:
    data = json.loads(LAWS.read_text(encoding="utf-8"))
    out: list[Article] = []
    for law in data["laws"]:
        short = law["full_name"].replace("中华人民共和国", "")
        for a in law["articles"]:
            out.append(Article(
                law=law["full_name"], short=short, num=a["num"],
                label=a["label"], chapter=a["chapter"], text=a["text"],
            ))
    return out


def tokenize(text: str) -> list[str]:
    """中文：单字 + 相邻二字。单字保召回，二字保精度。"""
    out: list[str] = []
    for seg in re.findall(r"[\u4e00-\u9fff]+|[a-z0-9]+", text.lower()):
        if "\u4e00" <= seg[0] <= "\u9fff":
            out.extend(seg)
            out.extend(seg[i:i + 2] for i in range(len(seg) - 1))
        else:
            out.append(seg)
    return out


def expand(query: str) -> str:
    """同义词扩展：把大白话映射到法律术语。

    这是「混合检索」的廉价版本 —— 用一张手工词表弥补 BM25 的语义盲区。
    它能救回一部分近义表达，但覆盖不了长尾，也做不了真正的语义匹配。
    """
    extra: list[str] = []
    for term, alts in SYNONYMS.items():
        if term in query:
            extra.extend(alts)
        for alt in alts:
            if alt in query:
                extra.append(term)
    return query + " " + " ".join(extra) if extra else query


class BM25:
    def __init__(self, articles: list[Article], k1: float = 1.5, b: float = 0.75):
        self.articles = articles
        self.k1, self.b = k1, b
        # 检索单元 = 条名 + 章节 + 正文
        self.docs = [tokenize(f"{a.short} {a.label} {a.chapter} {a.text}") for a in articles]
        self.tfs = [Counter(d) for d in self.docs]
        self.lens = [len(d) for d in self.docs]
        self.avgdl = sum(self.lens) / max(1, len(self.lens))
        df: Counter = Counter()
        for tf in self.tfs:
            df.update(tf.keys())
        n = len(self.docs)
        self.idf = {k: math.log(1 + (n - v + 0.5) / (v + 0.5)) for k, v in df.items()}

    def search(self, query: str, top_k: int = 5) -> list[tuple[Article, float]]:
        q = tokenize(query)
        scores: list[tuple[int, float]] = []
        for i, tf in enumerate(self.tfs):
            dl = self.lens[i]
            s = 0.0
            for t in q:
                f = tf.get(t)
                if not f:
                    continue
                s += self.idf.get(t, 0.0) * f * (self.k1 + 1) / (
                    f + self.k1 * (1 - self.b + self.b * dl / self.avgdl))
            if s > 0:
                scores.append((i, s))
        scores.sort(key=lambda x: -x[1])
        return [(self.articles[i], s) for i, s in scores[:top_k]]


# ---------------------------------------------------------------- 三种检索器


class NoRetrieval:
    """基线：不检索，只用关键词字面命中（模拟「模型凭记忆答法条」）。"""

    name = "无检索（字面匹配）"

    def __init__(self, articles: list[Article]):
        self.articles = articles

    def search(self, query: str, top_k: int = 5) -> list[tuple[Article, float]]:
        hits = []
        for a in self.articles:
            if a.label and a.label in query:
                hits.append((a, 1.0))
        return hits[:top_k]


class BM25Retriever:
    name = "BM25"

    def __init__(self, index: BM25):
        self.index = index

    def search(self, query: str, top_k: int = 5):
        return self.index.search(query, top_k)


class HybridRetriever:
    """BM25 + 同义词扩展。"""

    name = "BM25 + 同义词扩展"

    def __init__(self, index: BM25):
        self.index = index

    def search(self, query: str, top_k: int = 5):
        return self.index.search(expand(query), top_k)
