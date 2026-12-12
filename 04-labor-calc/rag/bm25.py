"""BM25（Okapi）。零依赖实现。"""

from __future__ import annotations

import math
from collections import Counter

from .tokenizer import tokenize


class BM25:
    def __init__(self, docs: list[str], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.tokens = [tokenize(d) for d in docs]
        self.tfs = [Counter(t) for t in self.tokens]
        self.lens = [len(t) for t in self.tokens]
        self.avgdl = sum(self.lens) / max(1, len(self.lens))

        df: Counter = Counter()
        for tf in self.tfs:
            df.update(tf.keys())
        n = len(self.tokens)
        self.idf = {k: math.log(1 + (n - v + 0.5) / (v + 0.5)) for k, v in df.items()}

    def search(self, query: str, top_k: int = 5) -> list[tuple[int, float]]:
        q = tokenize(query)
        scored: list[tuple[int, float]] = []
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
                scored.append((i, s))
        scored.sort(key=lambda x: -x[1])
        return scored[:top_k]
