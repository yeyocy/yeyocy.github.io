"""用一个小模型答难题，看审计器能不能抓到它的错。"""

import json
import re
import sys
import time
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent


def key(name: str) -> str:
    p = Path.home() / ".dsh" / ".credentials.yaml"
    for line in p.read_text(encoding="utf-8", errors="ignore").splitlines():
        m = re.match(r"\s*(" + name + r")\s*:\s*(.+?)\s*$", line)
        if m:
            return m.group(2).strip().strip('"').strip("'")
    return ""


q = (ROOT / "data" / "query_hard.txt").read_text(encoding="utf-8")
body = {
    "model": "deepseek-v4.1-flash-1017",
    "messages": [{"role": "user",
                  "content": "你是一名劳动法律师。" + q + " 请给出计算过程和最终金额，400字内。"}],
    "temperature": 0.2,
    "max_tokens": 900,
}
t = time.perf_counter()
r = urllib.request.Request(
    "https://api.codepin.cloud/v1/chat/completions",
    data=json.dumps(body).encode(),
    headers={"Content-Type": "application/json",
             "Authorization": "Bearer " + key("DS1_API_KEY")},
)
try:
    d = json.loads(urllib.request.urlopen(r, timeout=150).read().decode())
    ans = d["choices"][0]["message"]["content"].strip()
    print(f"耗时 {time.perf_counter()-t:.0f}s　{len(ans)} 字")
    print("─" * 62)
    print(ans)
    (ROOT / "data" / "answer_hard_deepseek-flash.txt").write_text(ans, encoding="utf-8")
except Exception as e:
    print("FAIL", type(e).__name__, str(e)[:100])
