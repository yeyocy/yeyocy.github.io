"""真·无检索基线：让模型凭记忆答「适用哪几条」，不看任何法条。

这才是 RAG 要对比的基线 —— 不是"字面匹配 0%"，而是"模型记忆里有没有"。
如果模型本来就能答对，RAG 的价值就要重新论证。
"""

from __future__ import annotations

import json
import re
import sys
import time
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
GOLD = ROOT / "data" / "gold.json"
OUT = ROOT / "data" / "model_baseline_colloquial.json"
BASE = "https://api.xiaoxuapi.com/v1"
MODEL = "gpt-5.6-sol"

PROMPT = """下面是一个劳动法问题。请只依据你的知识，列出最直接适用的《劳动合同法》条文号（最多 5 条）。

问题：{q}

只输出 JSON：{{"articles": [87, 48, 47]}}"""


def key() -> str:
    p = Path.home() / ".dsh" / ".credentials.yaml"
    for line in p.read_text(encoding="utf-8", errors="ignore").splitlines():
        m = re.match(r"\s*(XIAOXV_API_KEY)\s*:\s*(.+?)\s*$", line)
        if m:
            return m.group(2).strip().strip('"').strip("'")
    return ""


def ask(q: str, timeout: int = 90) -> list[int]:
    body = {
        "model": MODEL,
        "messages": [{"role": "user", "content": PROMPT.format(q=q)}],
        "temperature": 0,
        "max_tokens": 120,
    }
    req = urllib.request.Request(
        BASE + "/chat/completions", data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer " + key()},
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        d = json.loads(r.read().decode())
    raw = d["choices"][0]["message"]["content"]
    m = re.search(r"\{.*\}", raw, flags=re.S)
    try:
        obj = json.loads(m.group(0) if m else raw)
        return [int(x) for x in obj.get("articles", [])][:5]
    except Exception:
        return [int(x) for x in re.findall(r"\d+", raw)][:5]


def main() -> int:
    gold = json.loads(GOLD.read_text(encoding="utf-8"))
    out: dict[str, list[int]] = {}
    if OUT.exists():
        out = json.loads(OUT.read_text(encoding="utf-8"))

    for g in gold:
        if g["id"] in out:
            continue
        for attempt in range(3):
            try:
                arts = ask(g["colloquial"])
                out[g["id"]] = arts
                print(f"✓ {g['id']}  {arts}")
                OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2),
                               encoding="utf-8")
                break
            except Exception as e:
                print(f"… {g['id']} 重试 {attempt+1}：{type(e).__name__} {str(e)[:40]}")
                time.sleep(5)
        time.sleep(1)

    print(f"\n已存 {len(out)}/{len(gold)} 条 → {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

