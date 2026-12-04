"""FastAPI 服务：Web demo 入口。

启动：
    python -m uvicorn server:app --reload --port 8000
然后打开 http://127.0.0.1:8000
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from crr.llm import get_llm
from crr.metrics import compute_metrics
from crr.review import DOC_TYPE_LABEL, DEFAULT_DATA_DIR, report_to_dict, review_text

BASE = Path(__file__).resolve().parent
SAMPLES = DEFAULT_DATA_DIR / "samples"

app = FastAPI(title="合同风险审查助手", version="0.1.0")


class ReviewRequest(BaseModel):
    text: str
    source: str = "<paste>"
    use_llm: bool = False


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return (BASE / "web" / "index.html").read_text(encoding="utf-8")


@app.get("/api/samples")
def list_samples() -> list[dict]:
    return [
        {"name": p.stem, "bytes": p.stat().st_size}
        for p in sorted(SAMPLES.glob("*.txt"))
    ]


@app.get("/api/sample/{name}")
def get_sample(name: str) -> dict:
    p = SAMPLES / f"{name}.txt"
    if not p.exists():
        return {"error": "not found"}
    return {"name": name, "text": p.read_text(encoding="utf-8")}


@app.post("/api/review")
def do_review(req: ReviewRequest) -> dict:
    llm = get_llm("auto") if req.use_llm else None
    report = review_text(req.text, source=req.source, llm=llm, use_llm=req.use_llm)
    data = report_to_dict(report)
    data["doc_type_label"] = DOC_TYPE_LABEL.get(report.doc_type, report.doc_type)
    return data


@app.get("/api/metrics")
def metrics() -> dict:
    return compute_metrics()
