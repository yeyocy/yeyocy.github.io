"""让真模型答一个劳动纠纷问题，用来给质检器当靶子。

用 dsh 配置里实测可用的中转站（api.xiaoxuapi.com）。
产出的是**真实模型的真实回答**，不是编的靶子 —— 否则质检器的演示没有意义。
"""

from __future__ import annotations

import json
import sys
import time
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

BASE = "https://api.xiaoxuapi.com/v1"
MODEL = "gpt-5.6-sol"


def _key() -> str:
    import os
    import re

    v = os.environ.get("XIAOXV_API_KEY", "")
    if v:
        return v
    p = Path.home() / ".dsh" / ".credentials.yaml"
    for line in p.read_text(encoding="utf-8", errors="ignore").splitlines():
        m = re.match(r"\s*(XIAOXV_API_KEY)\s*:\s*(.+?)\s*$", line)
        if m:
            return m.group(2).strip().strip('"').strip("'")
    return ""


PROMPT = """你是一名劳动法律师。请针对下面的咨询，给出你的分析和可以主张的金额。

{query}

要求：
1. 说明可以主张哪些款项，每项多少钱，给出合计数。
2. 引用具体法条。
3. 用中文，像给当事人答复那样写，不要分点太多，控制在 600 字内。"""


def ask(query: str, model: str = MODEL, timeout: int = 120) -> dict:
    body = {
        "model": model,
        "messages": [{"role": "user", "content": PROMPT.format(query=query)}],
        "temperature": 0.3,
        "max_tokens": 1500,
    }
    req = urllib.request.Request(
        BASE + "/chat/completions",
        data=json.dumps(body).encode(),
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
        "usage": d.get("usage", {}),
    }


if __name__ == "__main__":
    q = sys.argv[1] if len(sys.argv) > 1 else (
        "我在一家公司干了 3 年 2 个月，月薪 12000。公司一直没签书面合同，"
        "还经常让我加班，工作日加班大约 200 小时。上周公司说我严重违纪把我辞退了，"
        "没给任何补偿。我能拿多少钱？"
    )
    out = ask(q)
    print(f"模型 {out['model']}　耗时 {out['ms']} ms")
    print("─" * 70)
    print(out["answer"])
