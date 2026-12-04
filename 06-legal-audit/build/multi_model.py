"""同一案情跑多个模型，产出对比素材。

为什么做这个：
    企业选模型时真正想知道的是「哪个模型在**我的业务**上更准」，
    而不是榜单分数。法律场景尤其如此 —— 榜单不测「三倍封顶会不会漏」。
"""

from __future__ import annotations

import json
import sys
import time
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from gen import _key  # noqa: E402

BASE = "https://api.xiaoxuapi.com/v1"

# 难题：同时踩中「三倍封顶」和「12 年年限上限」两个坑
QUERY = (
    "我在一家公司连续工作了 16 年，离职前 12 个月平均月工资 50000 元。"
    "现在双方协商一致解除劳动合同，当地上年度职工月平均工资是 11761 元。"
    "请问经济补偿应该是多少钱？请给出计算过程和最终金额。"
)

MODELS = ["gpt-5.6-sol", "gpt-6.2-sol", "gpt-5.6-terra"]

PROMPT = """你是一名劳动法律师。请针对下面的咨询，给出分析和具体金额。

{query}

要求：引用具体法条，给出计算过程，用中文，控制在 400 字内。"""

OUT = Path(__file__).resolve().parent.parent / "data"


def ask(model: str, query: str, timeout: int = 180) -> dict:
    body = {
        "model": model,
        "messages": [{"role": "user", "content": PROMPT.format(query=query)}],
        "temperature": 0.2,
        "max_tokens": 900,
    }
    req = urllib.request.Request(
        BASE + "/chat/completions", data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer " + _key()},
    )
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        d = json.loads(r.read().decode())
    return {
        "model": model,
        "answer": d["choices"][0]["message"]["content"].strip(),
        "ms": round((time.perf_counter() - t0) * 1000),
    }


def main() -> int:
    OUT.mkdir(exist_ok=True)
    (OUT / "query_hard.txt").write_text(QUERY, encoding="utf-8")
    print("案情：", QUERY[:50], "…\n")

    for m in MODELS:
        try:
            r = ask(m, QUERY)
            p = OUT / f"answer_hard_{m}.txt"
            p.write_text(r["answer"], encoding="utf-8")
            print(f"✓ {m:<18} {r['ms']:>7} ms  {len(r['answer'])} 字 → {p.name}")
        except Exception as e:
            print(f"✗ {m:<18} {type(e).__name__}: {str(e)[:60]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
