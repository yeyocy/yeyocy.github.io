"""导出网页用的数据包。"""
from __future__ import annotations

import json
import pathlib

SRC = pathlib.Path(__file__).parent / "data" / "judged.json"
OUT = pathlib.Path(__file__).parent / "web" / "data.js"


def main():
    if not SRC.exists():
        raise SystemExit("先跑 judge.py")
    d = json.loads(SRC.read_text(encoding="utf-8"))
    s = d["summary"]

    # 网页只要榜单 + 少量示例，不塞全部回答（体积）
    payload = {
        "meta": s["meta"],
        "models": s["by_model"],
        "by_code": s["by_code"],
        "examples": [],
    }

    for j in s["hard_examples"]:
        payload["examples"].append({
            "model": j["model"], "question": j["question"],
            "answer": j["answer"][:420], "bucket": j["bucket"],
            "issues": [{"code": i["code"], "raw": i["raw"], "detail": i["detail"]} for i in j["issues"]],
        })

    # 再加 3 条无法核验的示例，说明这不是模型的错
    unk = [r for r in d["rows"] if r["bucket"] == "UNKNOWN"][:3]
    for j in unk:
        payload["examples"].append({
            "model": j["model"], "question": j["question"],
            "answer": j["answer"][:420], "bucket": "UNKNOWN",
            "issues": [{"code": i["code"], "raw": i["raw"], "detail": i["detail"]} for i in j["issues"]],
        })

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("window.BOARD=" + json.dumps(payload, ensure_ascii=False,
                                                separators=(",", ":")) + ";",
                   encoding="utf-8")
    print(f"wrote {OUT} ({OUT.stat().st_size:,} bytes)")
    print(f"模型 {len(payload['models'])}｜示例 {len(payload['examples'])}")


if __name__ == "__main__":
    main()
