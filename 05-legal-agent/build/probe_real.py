"""探测 DSH 配置里真实在用的模型端点。

之前只测了 api.deepseek.com 等官方域名，全部失败——但 dsh 实际走的是中转站。
正确做法是：从 cordis.patch.yml 里读出 (apiKeyEnv, baseURL) 配对，逐个探测。
"""

import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

CFG = Path.home() / ".dsh" / "cordis.patch.yml"
CRED = Path.home() / ".dsh" / ".credentials.yaml"


def load_keys() -> dict[str, str]:
    text = CRED.read_text(encoding="utf-8", errors="ignore")
    keys = {}
    for line in text.splitlines():
        m = re.match(r"\s*([A-Z0-9_]+_API_KEY)\s*:\s*(.+?)\s*$", line)
        if m:
            v = m.group(2).strip().strip('"').strip("'")
            if v and not v.startswith("${"):
                keys[m.group(1)] = v
    return keys


def load_pairs() -> list[tuple[str, str]]:
    """从配置里抽 (apiKeyEnv, baseURL) 配对。"""
    text = CFG.read_text(encoding="utf-8", errors="ignore")
    pairs, cur_env = [], None
    for line in text.splitlines():
        s = line.strip()
        m = re.match(r"apiKeyEnv:\s*(\S+)", s)
        if m:
            cur_env = m.group(1)
            continue
        m = re.match(r"baseURL:\s*(\S+)", s)
        if m and cur_env:
            pairs.append((cur_env, m.group(1).strip('"\'')))
            cur_env = None
    return pairs


def req(url: str, key: str, payload=None, timeout=20):
    data = json.dumps(payload).encode() if payload else None
    r = urllib.request.Request(
        url, data=data,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
        method="POST" if data else "GET",
    )
    with urllib.request.urlopen(r, timeout=timeout) as resp:
        return json.loads(resp.read().decode())


def main() -> int:
    keys = load_keys()
    pairs = load_pairs()
    print(f"配置里 {len(pairs)} 个端点，凭据库 {len(keys)} 个 key\n")

    working = []
    for env, base in pairs:
        key = keys.get(env, "")
        if not key:
            print(f" ✗ {env:<16} {base}　（无 key）")
            continue
        try:
            d = req(base.rstrip("/") + "/models", key)
            models = [m.get("id") for m in d.get("data", [])][:6]
            print(f" ✓ {env:<16} {base}")
            print(f"     模型：{', '.join(models) or '(空)'}")
            if models:
                working.append((env, base, models[0]))
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "ignore")[:80]
            print(f" ✗ {env:<16} {base}　HTTP {e.code}: {body}")
        except Exception as e:
            print(f" ✗ {env:<16} {base}　{type(e).__name__}: {str(e)[:60]}")

    print()
    if not working:
        print("没有可用端点")
        return 1

    print("=" * 60)
    print(" 实测对话")
    print("=" * 60)
    for env, base, model in working:
        try:
            d = req(base.rstrip("/") + "/chat/completions", keys[env], {
                "model": model,
                "messages": [{"role": "user", "content": "只回两个字：可用"}],
                "max_tokens": 10, "temperature": 0,
            })
            txt = d["choices"][0]["message"]["content"].strip()
            print(f" ✓ {env:<16} {model:<28} → {txt}")
            Path("llm_endpoint.json").write_text(json.dumps({
                "key_name": env, "base_url": base, "model": model,
            }, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"\n 已写入 llm_endpoint.json：{env} @ {base} / {model}")
            return 0
        except Exception as e:
            print(f" ✗ {env:<16} {model:<28} {type(e).__name__}: {str(e)[:60]}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
