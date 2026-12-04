"""探测可用的大模型凭据：只报告是否可用，不打印密钥。"""

import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

CRED = Path.home() / ".dsh" / ".credentials.yaml"


def load_keys() -> dict[str, str]:
    text = CRED.read_text(encoding="utf-8", errors="ignore")
    keys: dict[str, str] = {}
    for line in text.splitlines():
        m = re.match(r"\s*([A-Z0-9_]+_API_KEY)\s*:\s*(.+?)\s*$", line)
        if not m:
            continue
        val = m.group(2).strip().strip('"').strip("'")
        if val and not val.startswith("${"):
            keys[m.group(1)] = val
    return keys


ENDPOINTS = [
    ("deepseek", "https://api.deepseek.com", "deepseek-chat"),
    ("deepseek-v3", "https://api.deepseek.com/v1", "deepseek-chat"),
    ("siliconflow", "https://api.siliconflow.cn/v1", "Qwen/Qwen2.5-7B-Instruct"),
    ("moonshot", "https://api.moonshot.cn/v1", "moonshot-v1-8k"),
    ("zhipu", "https://open.bigmodel.cn/api/paas/v4", "glm-4-flash"),
]


def probe(base: str, model: str, key: str) -> tuple[bool, str]:
    payload = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": "回复两个字：可用"}],
        "max_tokens": 8,
        "temperature": 0,
    }).encode()
    req = urllib.request.Request(
        base.rstrip("/") + "/chat/completions",
        data=payload,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            d = json.loads(r.read().decode())
        txt = d["choices"][0]["message"]["content"].strip()
        return True, txt[:20]
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "ignore")
        try:
            err = json.loads(body)
            msg = err.get("error", {}).get("message") or err.get("message") or body[:80]
        except Exception:
            msg = body[:80]
        return False, f"HTTP {e.code}: {msg[:70]}"
    except Exception as e:
        return False, f"{type(e).__name__}: {str(e)[:70]}"


def main() -> int:
    keys = load_keys()
    print(f"发现 {len(keys)} 个 *_API_KEY：{', '.join(keys)}\n")

    hits: list[tuple[str, str, str]] = []
    for name, key in keys.items():
        for label, base, model in ENDPOINTS:
            ok, info = probe(base, model, key)
            mark = "✓" if ok else "✗"
            print(f" {mark} {name:<20} → {label:<12} {info}")
            if ok:
                hits.append((name, base, model))
                break

    print()
    if hits:
        name, base, model = hits[0]
        print(f"可用：{name} @ {base} / {model}")
        Path("llm_endpoint.json").write_text(
            json.dumps({"key_name": name, "base_url": base, "model": model},
                       ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return 0
    print("没有可用端点")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
