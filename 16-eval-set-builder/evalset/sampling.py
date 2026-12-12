"""样本分配与去重：真实数据集的坑都在这里。

三个必须做的事：
1. 去重 —— 重复样本会虚高内部一致性，也会让模型对同一句话过拟合
2. 分层抽样 —— 按标签/难度分层，避免某一类占 90%
3. 训练/验证/测试切分 —— 且测试集必须锁住，标注时不可见
"""
from __future__ import annotations

import hashlib
import random
import re
from collections import Counter, defaultdict


def normalize_text(s: str) -> str:
    """归一化后再哈希：去掉空白、标点、全半角差异，避免"几乎相同"被当成两条。"""
    s = s.strip().lower()
    s = re.sub(r"[\s\u3000]+", "", s)
    s = re.sub(r"[，。！？；：、,\.!\?;:'\"“”‘’（）()\[\]【】]", "", s)
    return s


def fingerprint(s: str) -> str:
    return hashlib.sha1(normalize_text(s).encode("utf-8")).hexdigest()[:16]


def dedupe(items: list[dict], key: str = "text") -> dict:
    seen: dict[str, dict] = {}
    dropped = []
    for it in items:
        fp = fingerprint(it[key])
        if fp in seen:
            dropped.append({"dup_of": seen[fp].get("id", fp), "text": it[key][:60]})
            continue
        seen[fp] = it
    return {"kept": list(seen.values()), "dropped": dropped,
            "before": len(items), "after": len(seen),
            "dedupe_rate": round(len(dropped) / len(items), 4) if items else 0.0}


def near_duplicate_groups(items: list[dict], key: str = "text",
                          threshold: float = 0.85) -> list[list[int]]:
    """近似重复：用 3-gram Jaccard 找同义改写。线性复杂度，适合几千条规模。"""
    def grams(s: str) -> set[str]:
        t = normalize_text(s)
        return {t[i:i + 3] for i in range(max(0, len(t) - 2))}

    gs = [grams(it[key]) for it in items]
    groups, used = [], set()
    for i in range(len(items)):
        if i in used or not gs[i]:
            continue
        grp = [i]
        for j in range(i + 1, len(items)):
            if j in used or not gs[j]:
                continue
            inter = len(gs[i] & gs[j])
            union = len(gs[i] | gs[j])
            if union and inter / union >= threshold:
                grp.append(j)
                used.add(j)
        if len(grp) > 1:
            groups.append(grp)
            used.add(i)
    return groups


def stratified_sample(items: list[dict], label_key: str, n: int,
                       seed: int = 20261211) -> list[dict]:
    """按标签分层抽样。每层至少留 1 条，余量按比例分配。"""
    rnd = random.Random(seed)
    buckets: dict[str, list[dict]] = defaultdict(list)
    for it in items:
        buckets[str(it.get(label_key))].append(it)

    total = len(items)
    if total <= n:
        out = list(items)
        rnd.shuffle(out)
        return out

    alloc = {}
    for lab, bucket in buckets.items():
        alloc[lab] = max(1, round(len(bucket) / total * n))

    # 修正到恰好 n
    while sum(alloc.values()) > n:
        lab = max(alloc, key=lambda k: alloc[k] if alloc[k] > 1 else -1)
        if alloc[lab] <= 1:
            break
        alloc[lab] -= 1
    while sum(alloc.values()) < n:
        lab = max(buckets, key=lambda k: len(buckets[k]) - alloc.get(k, 0))
        if alloc[lab] >= len(buckets[lab]):
            break
        alloc[lab] += 1

    out = []
    for lab, bucket in buckets.items():
        pick = bucket[:]
        rnd.shuffle(pick)
        out.extend(pick[:alloc[lab]])
    rnd.shuffle(out)
    return out


def split(items: list[dict], ratios=(0.7, 0.15, 0.15), seed: int = 20261211,
          stratify_by: str | None = None) -> dict:
    """分层切分 train/dev/test。返回的 test 应锁定，不参与任何调参。"""
    rnd = random.Random(seed)
    if stratify_by:
        buckets: dict[str, list[dict]] = defaultdict(list)
        for it in items:
            buckets[str(it.get(stratify_by))].append(it)
    else:
        buckets = {"_": list(items)}

    out = {"train": [], "dev": [], "test": []}
    for _, bucket in buckets.items():
        b = bucket[:]
        rnd.shuffle(b)
        n = len(b)
        n_train = int(round(n * ratios[0]))
        n_dev = int(round(n * ratios[1]))
        out["train"].extend(b[:n_train])
        out["dev"].extend(b[n_train:n_train + n_dev])
        out["test"].extend(b[n_train + n_dev:])

    for k in out:
        rnd.shuffle(out[k])

    return {
        "train": out["train"], "dev": out["dev"], "test": out["test"],
        "sizes": {k: len(v) for k, v in out.items()},
        "label_dist": {k: dict(Counter(str(x.get(stratify_by)) for x in v))
                       for k, v in out.items()} if stratify_by else {},
    }


def balance_report(items: list[dict], label_key: str) -> dict:
    c = Counter(str(it.get(label_key)) for it in items)
    n = len(items)
    dist = {k: v for k, v in c.most_common()}
    share = {k: round(v / n, 3) for k, v in dist.items()} if n else {}
    top = max(share.values()) if share else 0.0
    return {"n": n, "distribution": dist, "share": share,
            "max_share": top,
            "imbalance_warning": top > 0.7 and len(dist) > 1,
            "missing_labels": n == 0}
