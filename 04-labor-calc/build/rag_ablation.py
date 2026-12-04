"""对照：术语映射开 / 关，各子集的 Recall 变化。"""

import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rag.eval import load_gold, score
from rag.retriever import Retriever, load_articles

arts = load_articles()
gold = load_gold()
KIND = {"formal": "法律术语", "colloquial": "口语化", "hard": "难例"}

print("═" * 70)
print(" 术语映射的效果（Recall@5）")
print("═" * 70)
print(f" {'子集':<12}{'关闭映射':>12}{'开启映射':>12}{'提升':>10}")
print(" " + "─" * 66)

rows = []
for kind in ("formal", "colloquial", "hard"):
    sub = [g for g in gold if g["kind"] == kind]
    off = score(Retriever(arts, expand=False), sub)["recall"][5]
    on = score(Retriever(arts, expand=True), sub)["recall"][5]
    rows.append((KIND[kind], off, on))
    print(f" {KIND[kind]:<12}{off*100:>11.1f}%{on*100:>11.1f}%{(on-off)*100:>+9.1f}pp")

off_all = score(Retriever(arts, expand=False), gold)["recall"][5]
on_all = score(Retriever(arts, expand=True), gold)["recall"][5]
print(" " + "─" * 66)
print(f" {'合计':<12}{off_all*100:>11.1f}%{on_all*100:>11.1f}%{(on_all-off_all)*100:>+9.1f}pp")
