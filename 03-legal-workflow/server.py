"""FastAPI 服务：工作流编排器的 Web 界面。

启动：
    python -m uvicorn server:app --reload --port 8002
"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from wf.engine import run, validate
from wf.workflows import WORKFLOWS, build_registry

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent
CONTRACTS = ROOT / "01-contract-risk" / "data" / "samples"
ANSWERS = ROOT / "02-legal-eval" / "data" / "samples" / "samples.json"

app = FastAPI(title="法律 AI 工作流编排器", version="0.1.0")
REG = build_registry()


class RunRequest(BaseModel):
    workflow: str
    text: str = ""
    question: str = ""
    answer: str = ""
    persona: str = "当事人"


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return (BASE / "web" / "index.html").read_text(encoding="utf-8")


@app.get("/api/workflows")
def list_workflows() -> list[dict]:
    out = []
    for w in WORKFLOWS.values():
        errs = validate(w, REG)
        out.append({
            "id": w.id,
            "title": w.title,
            "description": w.description,
            "seed": list(w.seed),
            "note": w.note,
            "valid": not errs,
            "errors": errs,
            "steps": [
                {
                    "id": s.id,
                    "skill": s.skill,
                    "title": REG.get(s.skill).title if REG.get(s.skill) else s.skill,
                    "needs": list(s.needs),
                    "optional": s.optional,
                }
                for s in w.steps
            ],
        })
    return out


@app.get("/api/skills")
def list_skills() -> list[dict]:
    return [
        {"name": s.name, "title": s.title, "description": s.description,
         "inputs": list(s.inputs), "outputs": list(s.outputs)}
        for s in REG.all()
    ]


@app.get("/api/contracts")
def list_contracts() -> list[dict]:
    return [{"name": p.stem} for p in sorted(CONTRACTS.glob("*.txt"))]


@app.get("/api/contract/{name}")
def get_contract(name: str) -> dict:
    p = CONTRACTS / f"{name}.txt"
    if not p.exists():
        return {"error": "not found"}
    return {"name": name, "text": p.read_text(encoding="utf-8")}


@app.get("/api/answers")
def list_answers() -> list[dict]:
    data = json.loads(ANSWERS.read_text(encoding="utf-8"))
    return [{"id": s["id"], "title": s["title"]} for s in data]


@app.get("/api/answer/{sid}")
def get_answer(sid: str) -> dict:
    data = json.loads(ANSWERS.read_text(encoding="utf-8"))
    s = next((x for x in data if x["id"] == sid), None)
    if not s:
        return {"error": "not found"}
    return {"id": s["id"], "title": s["title"], "question": s["question"],
            "answer": s["answer"], "persona": s.get("persona", "当事人")}


@app.post("/api/run")
def do_run(req: RunRequest) -> dict:
    wf = WORKFLOWS.get(req.workflow)
    if not wf:
        return {"error": f"未知工作流：{req.workflow}"}

    seed: dict = {}
    if "text" in wf.seed:
        seed["text"] = req.text
    if "question" in wf.seed:
        seed["question"] = req.question
    if "answer" in wf.seed:
        seed["answer"] = req.answer

    ex = run(wf, REG, seed)
    return {
        "workflow": ex.workflow,
        "title": ex.title,
        "status": ex.status,
        "ms": round(ex.ms, 2),
        "error": ex.error,
        "summary": ex.context.get("summary", ""),
        "steps": [
            {
                "id": s.id,
                "skill": s.skill,
                "title": s.title,
                "status": s.status,
                "ms": round(s.ms, 2),
                "error": s.error,
                "note": s.note,
                "outputs": s.outputs,
            }
            for s in ex.steps
        ],
    }
