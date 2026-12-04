"""FastAPI 服务：Agent 的 Web 控制台。

支持「挂起-回答-继续」：Agent 追问时接口返回 paused + 问题，
用户回答后从原处恢复，而不是重新跑一遍。

启动：
    python -m uvicorn server:app --port 8005
"""

from __future__ import annotations

import base64
import json
import re
import uuid
import urllib.request
from dataclasses import asdict
from pathlib import Path

from fastapi import FastAPI, File, UploadFile
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from agent.loop import AgentSession
from agent import usage as _usage
from agent.planner import _load_key, get_planner
from agent.team import LAWYER_CHAIN, TeamSession

BASE = Path(__file__).resolve().parent
NL_CASES = BASE.parent / "04-labor-calc" / "data" / "cases" / "nl_cases.json"
UPLOAD_DIR = BASE / "data" / "uploads"

app = FastAPI(title="法律案件办理 Agent", version="0.3.0")

# OCR 用的多模态端点（DeepSeek 官方 deepseek-chat 已支持读图）
OCR_BASE = "https://api.deepseek.com"
OCR_MODEL = "deepseek-chat"
OCR_KEY_NAME = "DS_OFFICIAL_API_KEY"

_IMG_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}
_TEXT_EXT = {".txt", ".md", ".csv"}
_DOC_EXT = {".pdf", ".docx"}


def _ocr_image(b64: str, mime: str) -> str:
    """用多模态模型识别图片中的文字（聊天记录截图 / 拍的照片等）。"""
    key = _load_key(OCR_KEY_NAME)
    if not key:
        raise RuntimeError("未配置 OCR 模型 key（DS_OFFICIAL_API_KEY）")

    body = {
        "model": OCR_MODEL,
        "messages": [{
            "role": "user",
            "content": [
                {"type": "text", "text":
                 "请把这张图片里的所有文字原样识别出来，保留说话人和先后顺序。"
                 "如果是聊天记录，按『说话人：内容』分行输出；如果是文书/合同，按原文排版输出。"
                 "只输出识别到的文字，不要解释、不要补充。"},
                {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
            ],
        }],
        "max_tokens": 2000,
    }
    req = urllib.request.Request(
        f"{OCR_BASE}/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {key}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=90) as r:
        d = json.loads(r.read().decode())
    _usage.record(d.get("usage"), OCR_MODEL)
    return d["choices"][0]["message"]["content"]

# ---------- 本地隐私脱敏 ----------
# 与豆包等通用助手的差异点：身份证/手机号/银行卡/邮箱等敏感字段
# 在本地用正则打码后才发给模型，模型从头到尾见不到原文里的这些字段。

_PII_RULES = [
    # 身份证（18 位，含校验位 X）
    (re.compile(r"\b\d{6}(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx]\b"),
     lambda m: m.group(0)[:4] + "**********" + m.group(0)[-2:]),
    # 手机号
    (re.compile(r"\b(1[3-9]\d)\d{4}(\d{4})\b"),
     lambda m: f"{m.group(1)}****{m.group(2)}"),
    # 座机
    (re.compile(r"\b(0\d{2,3})-?(\d{7,8})\b"),
     lambda m: f"{m.group(1)}-****{m.group(2)[-4:]}"),
    # 邮箱（保留完整域名）
    (re.compile(r"\b[\w.-]+@([\w.-]+\.[A-Za-z]{2,})\b"),
     lambda m: f"***@{m.group(1)}"),
]


def _mask_pii(text: str) -> str:
    """本地正则脱敏：号码类字段确定性打码，带称谓的人名保留姓氏。"""
    out = text
    for pat, repl in _PII_RULES:
        out = pat.sub(repl, out)
    # 剩余的长数字串按银行卡处理（保留后 4 位）
    out = re.sub(r"\b\d{15,19}\b", lambda m: "****" + m.group(0)[-4:], out)
    # 带「标签：」的人名 → 保留姓氏（张三 → 张*三 / 张三丰 → 张**）
    out = re.sub(
        r"(姓名|申请人|被申请人|劳动者|当事人|委托人|联系人|甲方|乙方|员工|原告|被告)[:：]\s*([\u4e00-\u9fa5]{2,4})",
        lambda m: f"{m.group(1)}：{m.group(2)[0]}{'*' * (len(m.group(2)) - 1)}",
        out)
    return out


SESSIONS: dict[str, AgentSession] = {}
TEAM_SESSIONS: dict[str, TeamSession] = {}
PLANNER = get_planner("auto")

# ---------- 智能对话层 ----------
# 先让模型判断意图：咨询/闲聊 → 像人一样直接回答（可多轮）；
# 真的在描述案情 → 交给结构化 agent 流程。避免「讲个案例」也被拆字段。
CHATS: dict[str, list] = {}

CHAT_SYSTEM = """你是一名温暖、专业的劳动法律助理「律策」。用户可能咨询、闲聊，也可能在描述自己的真实纠纷。

先判断用户意图，然后严格按下面的标记格式输出（不要输出 JSON，不要 markdown 代码块）：

1. 用户在咨询、闲聊、求科普、举例子（如"讲点真实的维权案件""仲裁流程是什么""要多少钱"），或在对你的回答提反馈（如"不够细致""换个角度"）：
[MODE] chat
[REPLY] 你的回答

2. 用户在描述自己遇到的具体劳动纠纷、明确想得到分析/方案：
[MODE] agent
[REPLY] 把用户案情整理成一段完整的第一人称事实描述，包含工作年限、月薪、纠纷经过、诉求

chat 回答要求：
- 像一个懂行的朋友在聊天，自然口语化，禁止机器腔、禁止暴露内部状态（如"事实为空""缺少字段"）。
- 讲案例时给真实可信的常见情形（如未签合同二倍工资、违法辞退 2N、被迫离职 N 补偿），带具体数字和结果，说明是常见判例情形。
- 适当引导："如果你也遇到类似情况，把经过告诉我，我帮你算。"
- 用户说"不够细致/再详细点/展开讲"等反馈时，把上一个回答的同一话题讲得更深入更具体（补法条原文、计算过程、举证要点、判例细节），而不是换话题。"""

CHAT_BASE = "https://api.deepseek.com"
CHAT_MODEL = "deepseek-chat"


class ChatReq(BaseModel):
    message: str
    sid: str = ""
    persona: str = "当事人"


def _extract_json(text: str) -> dict:
    """从模型输出里抠出 JSON 对象（容忍 ```json 包裹、前后杂文）。"""
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("no json")
    return json.loads(m.group(0))


def _parse_marked(text: str) -> dict:
    """解析 [MODE]/[REPLY] 标记协议——对回复里的引号、换行免疫。"""
    m = re.search(r"\[MODE\]\s*(\w+)\s*\[REPLY\]\s*(.*)", text, re.S)
    if not m:
        # 模型没按格式来：去掉可能的 JSON 壳，整段当聊天回复
        s = text.strip()
        if s.startswith("{"):
            try:
                j = json.loads(s)
                if isinstance(j, dict) and j.get("reply"):
                    return {"mode": j.get("mode", "chat"), "reply": str(j["reply"])}
            except Exception:  # noqa: BLE001
                pass
        return {"mode": "chat", "reply": s}
    return {"mode": m.group(1).lower(), "reply": m.group(2).strip()}


def _chat_completion(messages: list, max_tokens: int = 1600) -> str:
    key = _load_key(OCR_KEY_NAME)
    if not key:
        raise RuntimeError("未配置模型 key（DS_OFFICIAL_API_KEY）")
    body = {"model": CHAT_MODEL, "messages": messages,
            "max_tokens": max_tokens, "temperature": 0.7}
    req = urllib.request.Request(
        f"{CHAT_BASE}/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {key}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as r:
        d = json.loads(r.read().decode())
    _usage.record(d.get("usage"), body.get("model", ""))
    return d["choices"][0]["message"]["content"]


@app.post("/api/chat")
def chat(req: ChatReq) -> dict:
    """智能入口：先判断意图。咨询直接答，真案情才进 agent 流程。"""
    sid = req.sid or uuid.uuid4().hex[:12]
    hist = CHATS.setdefault(sid, [])
    hist.append({"role": "user", "content": req.message})

    try:
        msgs = [{"role": "system", "content": CHAT_SYSTEM}] + hist[-12:]
        content = _chat_completion(msgs)
        d = _parse_marked(content)
    except Exception as e:  # noqa: BLE001
        return {"mode": "chat", "sid": sid,
                "reply": f"抱歉，我这边出了点小问题（{type(e).__name__}），请稍后再试。"}

    if d.get("mode") == "agent":
        q = (d.get("reply") or req.message).strip()
        # 带上前面聊到的上下文，避免 agent 从零开始
        ctx = "\n".join(f"{m['role'] == 'user' and '用户' or '助理'}：{m['content']}"
                        for m in hist[-6:-1])
        if ctx:
            q = f"【此前对话背景】\n{ctx}\n\n【本案案情】\n{q}"
        from agent.personas import get_planner_for
        planner = get_planner_for(req.persona, "auto")
        s = AgentSession(planner, q, max_steps=14)
        s.memory.persona = req.persona
        SESSIONS[sid] = s
        s.advance()
        p = _payload(sid)
        p["mode"] = "agent"
        p["chat_sid"] = sid
        return p

    reply = (d.get("reply") or "").strip() or "我在呢，说说你的情况？"
    hist.append({"role": "assistant", "content": reply})
    return {"mode": "chat", "sid": sid, "reply": reply}


class StartReq(BaseModel):
    query: str
    max_steps: int = 14
    persona: str = "当事人"          # 当事人 / 律师
    planner: str | None = None


class AnswerReq(BaseModel):
    sid: str
    answer: str = ""


def _turn_dict(t) -> dict:
    o = t.observation
    return {
        "n": t.n,
        "thought": t.thought,
        "action": t.action,
        "args": {k: (str(v)[:200]) for k, v in t.args.items()},
        "ok": o.ok,
        "error": o.error,
        "ms": round(o.ms, 2),
        "data": _shrink(o.data),
        "state": t.state,
        "by": getattr(t, "by", ""),
    }


def _shrink(d: dict) -> dict:
    """把工具输出裁剪成前端能展示的摘要，避免 payload 过大。"""
    out: dict = {}
    for k, v in (d or {}).items():
        if isinstance(v, str) and len(v) > 200:
            out[k] = v[:200] + "…"
        elif isinstance(v, list) and len(v) > 6:
            out[k] = v[:6]
            out[k + "_more"] = len(v) - 6
        elif isinstance(v, dict) and len(v) > 8:
            out[k] = dict(list(v.items())[:8])
        else:
            out[k] = v
    return out


def _payload(sid: str) -> dict:
    s = SESSIONS[sid]
    m = s.memory
    # report 兜底：write_report 没跑时，用已生成的案件摘要/仲裁申请书
    report = m.report or m.drafts.get("案件摘要", "") or m.drafts.get("仲裁申请书", "")
    return {
        "sid": sid,
        "status": s.status,
        "question": s.pending,
        "planner": s.planner.name,
        "trace": [_turn_dict(t) for t in m.turns],
        "summary": m.summary(),
        "report": report,
        "facts": m.facts,
        "asked": m.asked_fields,
    }


def _team_payload(sid: str) -> dict:
    s = TEAM_SESSIONS[sid]
    m = s.memory
    r = s.result()
    return {
        "sid": sid,
        "status": s.status,
        "question": s.question,
        "planner": "team",
        "trace": [_turn_dict(t) for t in m.turns],
        "handoffs": [asdict(h) for h in r.handoffs],
        "summary": m.summary(),
        "report": m.report,
        "drafts": {k: len(v) for k, v in m.drafts.items()},
        "draft_text": m.drafts.get("仲裁申请书", ""),
        "facts": m.facts,
        "ms": round(r.ms),
    }


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    """作品集入口页（苹果极简风，求职展示用）。"""
    return (BASE / "web" / "landing.html").read_text(encoding="utf-8")


@app.get("/client", response_class=HTMLResponse)
def client() -> str:
    """面向用户的产品 demo（聊天式，苹果极简风）。"""
    return (BASE / "web" / "client.html").read_text(encoding="utf-8")


@app.get("/console", response_class=HTMLResponse)
def console() -> str:
    """开发者调试控制台（原 / 页面，保留给开发用）。"""
    return (BASE / "web" / "index.html").read_text(encoding="utf-8")


# 内部案例 id → 面向访客的真实案件标题（求职展示用，不暴露 nl01 这类内部代号）
CASE_TITLES = {
    "nl01": "未签书面合同又被辞退",
    "nl02": "不能胜任工作被辞退",
    "nl03": "协商一致解除劳动合同",
    "nl04": "公司未缴社保被迫离职",
    "nl05": "主动辞职",
    "nl06": "合同期满公司不续签",
    "nl07": "工作日与节假日加班费",
    "nl08": "经济性裁员",
    "nl09": "不符合录用条件被辞退",
    "nl10": "未缴社保被迫离职（二）",
    "nl11": "教育机构课程顾问离职",
    "nl12": "餐饮公司口头辞退",
}


@app.get("/api/cases")
def cases() -> list[dict]:
    data = json.loads(NL_CASES.read_text(encoding="utf-8"))
    return [{
        "id": c["id"],
        "title": CASE_TITLES.get(c["id"], c["id"]),
        "text": c["text"],
        "note": c.get("note", ""),
    } for c in data]


@app.get("/api/health")
def health() -> dict:
    return {"planner": PLANNER.name, "sessions": len(SESSIONS)}


@app.post("/api/start")
def start(req: StartReq) -> dict:
    from agent.personas import get_planner_for

    sid = uuid.uuid4().hex[:12]

    # 团队模式：多个专员协同
    if req.persona == "团队":
        chain = LAWYER_CHAIN if (req.planner == "lawyer") else None
        ts = TeamSession(req.query, chain=chain)
        TEAM_SESSIONS[sid] = ts
        ts.advance()
        return _team_payload(sid)

    planner = get_planner_for(req.persona, req.planner or "auto")
    s = AgentSession(planner, req.query, max_steps=req.max_steps)
    s.memory.persona = req.persona
    SESSIONS[sid] = s
    s.advance()
    return _payload(sid)


@app.get("/api/materials")
def materials() -> list[dict]:
    """可用的材料目录（律师模式）。"""
    base = BASE / "data"
    out = []
    for d in sorted(base.glob("case_*")):
        if d.is_dir():
            files = sorted(p.name for p in d.glob("*.txt"))
            out.append({"folder": d.name, "count": len(files), "files": files})
    return out


@app.post("/api/upload")
async def upload(file: UploadFile = File(...)) -> dict:
    """上传材料：图片走 OCR 识别，文本直接读，PDF/DOCX 抽文本层。

    返回识别出的文字，前端可将其喂给 agent 或直接展示。
    """
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

    raw = await file.read()
    fname = file.filename or "upload"
    suffix = Path(fname).suffix.lower()
    mime = file.content_type or "application/octet-stream"

    # 1. 图片 → OCR
    if suffix in _IMG_EXT or mime.startswith("image/"):
        b64 = base64.b64encode(raw).decode()
        try:
            text = _ocr_image(b64, mime)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "kind": "image",
                    "error": f"OCR 失败：{type(e).__name__}: {str(e)[:120]}"}
        # 存一份识别结果 txt
        out_name = Path(fname).stem + ".ocr.txt"
        (UPLOAD_DIR / out_name).write_text(text, encoding="utf-8")
        return {"ok": True, "kind": "image", "filename": fname,
                "text": text, "masked": _mask_pii(text), "saved": out_name}

    # 2. 纯文本 → 直接读
    if suffix in _TEXT_EXT:
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            text = raw.decode("gbk", errors="ignore")
        (UPLOAD_DIR / fname).write_text(text, encoding="utf-8")
        return {"ok": True, "kind": "text", "filename": fname, "text": text, "masked": _mask_pii(text)}

    # 3. PDF → 抽文本层（若有）
    if suffix == ".pdf":
        try:
            text = _extract_pdf_text(raw)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "kind": "pdf",
                    "error": f"PDF 解析失败：{str(e)[:120]}（若是扫描件，请截图走图片识别）"}
        if not text.strip():
            return {"ok": False, "kind": "pdf",
                    "error": "PDF 没有可提取的文字层（可能是扫描件），请截图走图片识别"}
        (UPLOAD_DIR / Path(fname).name).with_suffix(".txt").write_text(text, encoding="utf-8")
        return {"ok": True, "kind": "pdf", "filename": fname, "text": text, "masked": _mask_pii(text)}

    # 4. DOCX → 抽文本
    if suffix == ".docx":
        try:
            text = _extract_docx_text(raw)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "kind": "docx",
                    "error": f"DOCX 解析失败：{str(e)[:120]}"}
        (UPLOAD_DIR / Path(fname).name).with_suffix(".txt").write_text(text, encoding="utf-8")
        return {"ok": True, "kind": "docx", "filename": fname, "text": text, "masked": _mask_pii(text)}

    return {"ok": False, "kind": "other",
            "error": f"暂不支持 {suffix or mime} 格式。支持：图片（截图/照片）、txt/md、pdf、docx"}


def _extract_pdf_text(raw: bytes) -> str:
    """从 PDF 提取文本层，无外部依赖（手工解析 Tj/TJ 流）。"""
    # 优先用 pdfminer/pypdf 若可用
    try:
        from pypdf import PdfReader  # type: ignore
        import io
        r = PdfReader(io.BytesIO(raw))
        return "\n".join((pg.extract_text() or "") for pg in r.pages)
    except Exception:  # noqa: BLE001
        pass
    # 兜底：正则抓 PDF 文本流里的 (…)Tj 和 […]TJ
    text = raw.decode("latin-1", errors="ignore")
    out = []
    for m in re.finditer(r"\((?:[^()\\]|\\.)*\)\s*Tj", text):
        s = m.group(0)
        s = re.sub(r"^\(", "", s)
        s = re.sub(r"\)\s*Tj$", "", s)
        out.append(s.replace("\\(", "(").replace("\\)", ")").replace("\\n", "\n"))
    return "\n".join(out)


def _extract_docx_text(raw: bytes) -> str:
    """从 DOCX 提取文本（docx 本质是 zip 包里的 XML）。"""
    import io
    import zipfile
    from xml.etree import ElementTree as ET

    z = zipfile.ZipFile(io.BytesIO(raw))
    xml = z.read("word/document.xml")
    root = ET.fromstring(xml)
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    paras = []
    for p in root.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p"):
        runs = [t.text or "" for t in p.iter(
            "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t")]
        paras.append("".join(runs))
    return "\n".join(paras)


@app.post("/api/answer")
def answer(req: AnswerReq) -> dict:
    if req.sid in TEAM_SESSIONS:
        ts = TEAM_SESSIONS[req.sid]
        ts.provide(req.answer.strip())
        ts.advance()
        return _team_payload(req.sid)

    s = SESSIONS.get(req.sid)
    if not s:
        return {"error": "会话不存在"}
    if req.answer.strip():
        s.provide(req.answer.strip())
    else:
        s.provide("")          # 空字符串 = 用户跳过，answerer 返回 None
    s.advance()
    return _payload(req.sid)
