"""FastAPI 服务：律所办案工作台。

启动：
    python -m uvicorn server:app --port 8006
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))

from firm import documents, store                      # noqa: E402
from firm.deadlines import LEVEL_CN, alerts, compute    # noqa: E402

app = FastAPI(title="律所办案工作台", version="0.1.0")


def _dl(d, today: date) -> dict:
    return {
        "name": d.name,
        "date": d.date.isoformat(),
        "basis": d.basis,
        "critical": d.critical,
        "estimated": d.estimated,
        "days": d.days_left(today),
        "level": d.level(today),
        "level_cn": LEVEL_CN[d.level(today)],
    }


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return (BASE / "web" / "index.html").read_text(encoding="utf-8")


@app.get("/api/cases")
def cases() -> dict:
    today = date.today()
    cs = store.load()
    rows = []
    for c in cs:
        live = [d for d in compute(c) if d.active(c.stage) and d.ours(c)]
        row_alerts = [_dl(d, today) for d in live
                      if d.level(today) in ("overdue", "urgent", "warn")]
        rows.append({
            "id": c.id, "title": c.title, "procedure": c.procedure,
            "stage": c.stage, "court": c.court, "case_no": c.case_no,
            "amount": c.amount, "fee": c.fee, "source": c.source,
            "archived": c.archived,
            "client": c.client.name if c.client else "",
            "opposing": c.opposing.name if c.opposing else "",
            "alerts": row_alerts,
            "next": _dl(live[0], today) if live else None,
        })
    live_cases = [r for r in rows if not r["archived"]]
    return {
        "today": today.isoformat(),
        "rows": rows,
        "stats": {
            "total": len(rows),
            "live": len(live_cases),
            "amount": round(sum(r["amount"] for r in live_cases), 2),
            "fee": round(sum(r["fee"] for r in live_cases), 2),
            "alerts": sum(len(r["alerts"]) for r in live_cases),
        },
    }


@app.get("/api/alerts")
def all_alerts() -> list[dict]:
    today = date.today()
    out = []
    for c, d in alerts(store.load(), today):
        out.append({"case": c.id, "title": c.title, **_dl(d, today)})
    return out


@app.get("/api/case/{cid}")
def case_detail(cid: str) -> dict:
    today = date.today()
    c = store.find(store.load(), cid)
    if not c:
        return {"error": "not found"}
    dls = [_dl(d, today) for d in compute(c)]
    for d, raw in zip(dls, compute(c)):
        d["active"] = raw.active(c.stage) and raw.ours(c)
    return {
        "id": c.id, "title": c.title, "procedure": c.procedure, "stage": c.stage,
        "court": c.court, "case_no": c.case_no, "amount": c.amount, "fee": c.fee,
        "fee_mode": c.fee_mode, "source": c.source, "note": c.note,
        "client": c.client.__dict__ if c.client else None,
        "opposing": c.opposing.__dict__ if c.opposing else None,
        "deadlines": dls,
    }


@app.get("/api/doc/{kind}/{cid}")
def doc(kind: str, cid: str) -> dict:
    c = store.find(store.load(), cid)
    if not c:
        return {"error": "not found"}
    try:
        return {"kind": kind, "text": documents.generate(kind, c)}
    except ValueError as e:
        return {"error": str(e)}


@app.get("/api/doc-types")
def doc_types() -> list[str]:
    return list(documents.DOC_TYPES)
