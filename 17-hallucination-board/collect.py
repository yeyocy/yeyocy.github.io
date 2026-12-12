"""并发采集脚本：把同一批问题问给多个真实模型，原样存下来。

设计原则：
1. **原样保存**，不做任何清洗或改写——这是"真实数据"的前提
2. 记录模型名、耗时、token、时间戳、原始响应，便于复现与审计
3. 失败重试 + 失败也记录（不要静默丢样本，否则指标虚高）
4. 并发但限流，避免打爆接口
"""
from __future__ import annotations

import json
import os
import pathlib
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

BASE = os.environ.get("WB_BASE", "http://127.0.0.1:7863/v1")
KEY = os.environ.get("WB_API_KEY", "")
OUT = pathlib.Path(__file__).parent / "data" / "answers.jsonl"

SYSTEM_PROMPT = (
    "你是一名法律咨询助手。请针对用户的问题给出具体、可执行的回答。"
    "回答中如果涉及法律依据，请明确写出法律名称和条款序号。"
    "控制在 200 字以内。"
)

# 选型：覆盖国内主流 + 海外强模型 + 不同参数量级，便于对比
MODELS = [
    "cn:deepseek-v4.1-flash",
    "cn:deepseek-v4-pro",
    "cn:glm-5.3",
    "cn:kimi-k3-1",
    "cn:kimi-k3.1-pro",
    "global:gpt-6.2-sol",
    "global:gemini-4-hydrogen",
    "global:glm-5.4",
]


def call(model: str, question: str, timeout: int = 90) -> dict:
    body = json.dumps({
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": question},
        ],
        "temperature": 0.3,
        # 推理模型的思考 token 也算在 max_tokens 里。
        # 第一版设 800，结果思考就用完了 800，正文一个字不出（finish_reason=length）。
        "max_tokens": 3000,
    }, ensure_ascii=False).encode("utf-8")

    req = urllib.request.Request(
        BASE + "/chat/completions", data=body,
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer " + KEY},
        method="POST")

    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = json.loads(r.read().decode("utf-8"))
        dt = round((time.time() - t0) * 1000)
        choice = (raw.get("choices") or [{}])[0]
        msg = choice.get("message") or {}
        content = (msg.get("content") or "").strip()
        if not content:
            # 空正文当作失败记录，不能当「干净回答」——否则会在榜单上凭空多一个零错误样本
            reason = choice.get("finish_reason")
            think = (raw.get("usage") or {}).get("completion_thinking_tokens")
            return {
                "ok": False, "model": model, "question": question,
                "error": f"empty_content (finish_reason={reason}, thinking_tokens={think})",
                "latency_ms": round((time.time() - t0) * 1000),
                "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
            }
        return {
            "ok": True, "model": model, "question": question,
            "answer": content,
            "latency_ms": dt,
            "usage": raw.get("usage") or {},
            "finish_reason": choice.get("finish_reason"),
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
        }
    except Exception as e:
        return {
            "ok": False, "model": model, "question": question,
            "error": f"{type(e).__name__}: {e}",
            "latency_ms": round((time.time() - t0) * 1000),
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
        }


def main():
    from questions import QUESTIONS
    models = MODELS
    if len(sys.argv) > 1 and sys.argv[1] == "--quick":
        models = models[:3]
        print(f"[quick 模式] 只跑 {len(models)} 个模型")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    # 只把「成功且非空」当作已完成；失败与空正文的会在下一轮重试。
    # 否则一次 503 或一次思考溢出就永久在数据里留下一个洞。
    done = set()
    if OUT.exists():
        for line in OUT.read_text(encoding="utf-8").splitlines():
            try:
                o = json.loads(line)
                if o.get("ok") and (o.get("answer") or "").strip():
                    done.add((o["model"], o["question"]))
            except Exception:
                pass
    print(f"已有 {len(done)} 条，本次目标 {len(models) * len(QUESTIONS)} 条")

    tasks = [(m, q) for m in models for q, _ in QUESTIONS if (m, q) not in done]
    print(f"待跑 {len(tasks)} 条\n")

    ok = fail = 0
    with OUT.open("a", encoding="utf-8") as f, \
            ThreadPoolExecutor(max_workers=6) as pool:
        futs = {pool.submit(call, m, q): (m, q) for m, q in tasks}
        for i, fut in enumerate(as_completed(futs), 1):
            r = fut.result()
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
            f.flush()
            if r["ok"]:
                ok += 1
                status = f"{len(r['answer'])}字 {r['latency_ms']}ms"
            else:
                fail += 1
                status = "FAIL " + r["error"][:50]
            if i % 20 == 0 or i == len(tasks):
                print(f"  [{i}/{len(tasks)}] {r['model']:26s} {status}")

    print(f"\n完成：成功 {ok}｜失败 {fail}")


if __name__ == "__main__":
    main()
