"""测中转站单次调用延迟，决定 Agent 的步数预算和超时设置。"""

import json
import sys
import time
import urllib.request

sys.stdout.reconfigure(encoding="utf-8")

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent))
from agent.planner import _load_key  # noqa: E402

KEY = _load_key("XIAOXV_API_KEY")
BASE = "https://api.xiaoxuapi.com/v1"

CASES = [
    ("gpt-5.6-sol", True),
    ("gpt-5.6-sol", False),
    ("gpt-6.2-sol", False),
    ("gpt-6-astra", False),
]

for model, js in CASES:
    body = {
        "model": model,
        "messages": [{"role": "user", "content": "回一个字：好"}],
        "max_tokens": 5,
        "temperature": 0,
    }
    if js:
        body["response_format"] = {"type": "json_object"}
    t = time.perf_counter()
    try:
        r = urllib.request.Request(
            BASE + "/chat/completions",
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json",
                     "Authorization": "Bearer " + KEY},
        )
        d = json.loads(urllib.request.urlopen(r, timeout=45).read().decode())
        txt = d["choices"][0]["message"]["content"]
        print(f"{model:<14} json={str(js):<5} {time.perf_counter()-t:6.1f}s  ok  {txt[:20]!r}")
    except Exception as e:
        print(f"{model:<14} json={str(js):<5} {time.perf_counter()-t:6.1f}s  FAIL {type(e).__name__}: {str(e)[:60]}")
