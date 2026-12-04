"""按同一套指标算模型在大白话表述上的表现。"""

import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
gold = json.loads((ROOT / "data" / "gold.json").read_text(encoding="utf-8"))
base = json.loads((ROOT / "data" / "model_baseline_colloquial.json").read_text(encoding="utf-8"))

ks = (1, 3, 5)
hit = {k: 0 for k in ks}
rec = {k: 0.0 for k in ks}
rr = 0.0
n = 0
wrong = []

for g in gold:
    if g["id"] not in base:
        continue
    n += 1
    rel = set(g["relevant"])
    got = [f"劳动合同法:{x}" for x in base[g["id"]]]
    first = next((i for i, k in enumerate(got, 1) if k in rel), None)
    if first:
        rr += 1.0 / first
    else:
        wrong.append((g["id"], g["colloquial"], sorted(rel), got))
    for k in ks:
        top = set(got[:k])
        if top & rel:
            hit[k] += 1
        rec[k] += len(top & rel) / len(rel)

print(f"样本 {n} 条（仍在跑，当前完成度 {n}/20）")
print(f" {'':<12}{'Hit@1':>8}{'Hit@3':>8}{'Hit@5':>8}{'R@3':>8}{'MRR':>8}")
print(f" {'模型·大白话':<12}{hit[1]/n*100:>7.1f}%{hit[3]/n*100:>7.1f}%"
      f"{hit[5]/n*100:>7.1f}%{rec[3]/n*100:>7.1f}%{rr/n:>8.3f}")

if wrong:
    print(f"\n 没命中的 {len(wrong)} 条：")
    for i, q, rel, got in wrong:
        print(f"  {i}  {q}")
        print(f"      应 {rel}　给 {got}")
