"""FastAPI 服务：Web demo 入口。

启动：
    python -m uvicorn server:app --reload --port 8001
然后打开 http://127.0.0.1:8001
"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from lev.score import DEFAULT_DATA, evaluate, to_dict

BASE = Path(__file__).resolve().parent
SAMPLES = DEFAULT_DATA / "samples" / "samples.json"

app = FastAPI(title="法律 AI 回答评测器", version="0.1.0")


class EvalRequest(BaseModel):
    question: str = ""
    answer: str
    persona: str = "当事人"


def _samples() -> list[dict]:
    return json.loads(SAMPLES.read_text(encoding="utf-8"))


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return (BASE / "web" / "index.html").read_text(encoding="utf-8")


@app.get("/api/samples")
def list_samples() -> list[dict]:
    return [{"id": s["id"], "title": s["title"]} for s in _samples()]


@app.get("/api/sample/{sid}")
def get_sample(sid: str) -> dict:
    s = next((x for x in _samples() if x["id"] == sid), None)
    if not s:
        return {"error": "not found"}
    return {
        "id": s["id"],
        "title": s["title"],
        "question": s["question"],
        "answer": s["answer"],
        "persona": s.get("persona", "当事人"),
    }


@app.post("/api/evaluate")
def do_evaluate(req: EvalRequest) -> dict:
    return to_dict(evaluate(req.question, req.answer, req.persona))


@app.get("/api/selftest")
def selftest() -> dict:
    """跑一遍样例回归，给前端展示「评测器本身是否可信」。"""
    passed = 0
    total = 0
    rows = []
    for s in _samples():
        total += 1
        ev = evaluate(s["question"], s["answer"], s.get("persona", "当事人"))
        codes = {i.code for i in ev.issues}
        exp = s["expect"]
        ok = exp["min"] <= ev.total <= exp["max"] and all(
            c in codes for c in exp["must_flag"]
        )
        passed += 1 if ok else 0
        rows.append({"id": s["id"], "title": s["title"], "score": ev.total,
                     "grade": ev.grade, "ok": ok})
    return {"passed": passed, "total": total, "rows": rows}
