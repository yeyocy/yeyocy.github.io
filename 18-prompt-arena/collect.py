"""跑四个 prompt 版本 × 20 个问题，原始回答落盘。

和 17 号项目一样的采集规范：
- 原样保存，不清洗
- 空正文当失败（推理模型思考 token 会吃满）
- 断点续跑：只有成功且非空才算完成
"""
from __future__ import annotations

import json
import os
import pathlib
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

BASE = os.environ.get("WB_BASE", "http://127.0.0.1:7863/v1")
KEY = os.environ.get("WB_API_KEY", "")
OUT = pathlib.Path(__file__).parent / "data" / "answers.jsonl"

# 固定用一个模型跑四个版本：变量只留 prompt，才能证明「改进来自 prompt」
MODEL = "cn:deepseek-v4.1-flash"


def call(version: str, system: str, question: str, timeout: int = 120) -> dict:
    body = json.dumps({
        "model": MODEL,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": question},
        ],
        "temperature": 0.3,
        "max_tokens": 3000,      # 给推理过程留余量，否则正文可能为空
    }, ensure_ascii=False).encode("utf-8")

    req = urllib.request.Request(
        BASE + "/chat/completions", data=body,
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + KEY},
        method="POST")

    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = json.loads(r.read().decode("utf-8"))
        dt = round((time.time() - t0) * 1000)
        ch = (raw.get("choices") or [{}])[0]
        content = ((ch.get("message") or {}).get("content") or "").strip()
        if not content:
            return {"ok": False, "version": version, "question": question,
                    "error": f"empty_content(finish={ch.get('finish_reason')})",
                    "latency_ms": dt, "ts": time.strftime("%Y-%m-%dT%H:%M:%S")}
        return {"ok": True, "version": version, "model": MODEL, "question": question,
                "answer": content, "latency_ms": dt,
                "finish_reason": ch.get("finish_reason"),
                "usage": raw.get("usage") or {},
                "ts": time.strftime("%Y-%m-%dT%H:%M:%S")}
    except Exception as e:
        return {"ok": False, "version": version, "question": question,
                "error": f"{type(e).__name__}: {e}",
                "latency_ms": round((time.time() - t0) * 1000),
                "ts": time.strftime("%Y-%m-%dT%H:%M:%S")}


def main():
    from prompts import PROMPTS, QUESTIONS

    OUT.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if OUT.exists():
        for line in OUT.read_text(encoding="utf-8").splitlines():
            try:
                o = json.loads(line)
                if o.get("ok") and (o.get("answer") or "").strip():
                    done.add((o["version"], o["question"]))
            except Exception:
                pass

    tasks = [(v, cfg["system"], q)
             for v, cfg in PROMPTS.items()
             for q, _ in QUESTIONS
             if (v, q) not in done]
    total = len(PROMPTS) * len(QUESTIONS)
    print(f"目标 {total} 条｜已有 {len(done)}｜待跑 {len(tasks)}")

    ok = fail = 0
    with OUT.open("a", encoding="utf-8") as f, ThreadPoolExecutor(max_workers=5) as pool:
        futs = {pool.submit(call, v, s, q): (v, q) for v, s, q in tasks}
        for i, fut in enumerate(as_completed(futs), 1):
            r = fut.result()
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
            f.flush()
            if r["ok"]:
                ok += 1
            else:
                fail += 1
                print(f"  FAIL {r['version']} {r['question'][:18]} {r['error'][:50]}")
            if i % 20 == 0 or i == len(tasks):
                print(f"  [{i}/{len(tasks)}] ok={ok} fail={fail}")

    print(f"\n完成：成功 {ok}｜失败 {fail}")


if __name__ == "__main__":
    main()
