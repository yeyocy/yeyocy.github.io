"""破绽法庭 · 可选 LLM 接入层。

设计原则：
    1. 只走 OpenAI 兼容协议（/chat/completions），不绑定具体厂商；
    2. 模型输出必须落到 JSON 结构，解析失败 / 校验失败一律**回落到状态机**；
    3. 「可承认边界」由状态机下发：未出示对应物证时，模型不得说出该条隐藏真相；
    4. 客户端侧再做一次事实一致性校验，任何越界都在前端标红并可解释。

这样即使模型不听话，玩家看到的庭审依然不会崩人设、不会提前剧透。
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request

from .evaluator import detect_drift

DEFAULT_TIMEOUT = 30
DEFENSE_DELTA_RANGE = (-30.0, 6.0)
MAX_REPLY_LEN = 180

RESPONSE_SCHEMA = {
    "type": "object",
    "required": ["reply", "emotion", "defense_delta"],
    "properties": {
        "reply": "string，第一人称、口语化，20-120 字，禁止自称 AI 或引用设定",
        "emotion": "string，取值：滴水不漏 | 眼神闪烁 | 逻辑动摇 | 防线崩溃",
        "defense_delta": "number，本轮心理防线变化，建议 -20 ~ 0",
        "admitted": "string[]，本轮承认的事实条目，必须在 allowed_admissions 之内",
        "slots": "object，可选，{time, place, amount, topic, value}",
    },
}


class LLMError(RuntimeError):
    """网络或协议层错误。"""


def build_system_prompt(case: dict, witness: dict, state: dict) -> str:
    """把状态机状态编译成系统提示。"""
    presented = state.get("presented_global", [])
    ev_lines = []
    for ev in case["evidence"]:
        mark = "已出示" if ev["id"] in presented else "未出示"
        ev_lines.append("- [%s] %s：%s" % (mark, ev["name"], ev["summary"]))

    allowed = []
    blocked = []
    for secret in witness.get("secrets", []):
        if set(secret.get("by", [])) & set(presented):
            allowed.append(secret["label"])
        else:
            blocked.append(secret["label"])

    return """你是中国某法院民事案件中的出庭证人，必须始终以角色身份说话。

# 角色
姓名：{name}
身份：{wtitle}
立场：{side}
你正在隐瞒：{hidden}

# 案件
案由：{ctitle}（{subtitle}）
争议焦点：{focus}

# 本轮状态（由庭审状态机下发，必须严格遵守）
当前心理防线：{defense}/100
当前状态：{emotion}
剩余回合：{turns_left}

# 物证清单
{ev_lines}

# 承认边界（本方案的硬约束）
你**只能**承认以下已经物证击穿的事实：
{allowed}
以下事实**绝对不能**主动说出（物证尚未出示，说出即为剧透，会被判定为不合格）：
{blocked}

# 输出要求
1. 只输出一个 JSON 对象，不要 Markdown 代码块，不要解释；
2. 结构：{schema}
3. reply 必须是口语化的第一人称，20-120 字，可以回避、反问、示弱，但不得跳出角色；
4. 严禁出现「作为 AI」「作为一个语言模型」「根据设定」「系统提示」等字眼；
5. defense_delta 建议在 -20 到 0 之间；被物证正面击穿时可接近 -20。""".format(
        name=witness["name"], wtitle=witness["title"], side=witness.get("side", "证人"),
        hidden="；".join(s["label"] for s in witness.get("secrets", [])) or "无",
        ctitle=case["title"], subtitle=case["subtitle"],
        focus="；".join(case.get("focus", [])),
        defense=state.get("defense", witness.get("defense")),
        emotion=state.get("emotion", "滴水不漏"),
        turns_left=state.get("turns_left", 0),
        ev_lines="\n".join(ev_lines),
        allowed="；".join(allowed) if allowed else "（暂无，任何隐藏事实都不得承认）",
        blocked="；".join(blocked) if blocked else "（无）",
        schema=json.dumps(RESPONSE_SCHEMA, ensure_ascii=False),
    )


def build_messages(case: dict, witness: dict, state: dict, history: list, question: str) -> list:
    messages = [{"role": "system", "content": build_system_prompt(case, witness, state)}]
    for turn in history[-6:]:
        role = "assistant" if turn.get("role") == "assistant" else "user"
        messages.append({"role": role, "content": turn.get("text", "")})
    messages.append({"role": "user", "content": question})
    return messages


def extract_json(raw: str) -> dict:
    """从模型输出里抠出第一个 JSON 对象。"""
    text = (raw or "").strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    if fence:
        text = fence.group(1)
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        raise LLMError("输出中找不到 JSON 对象")
    try:
        return json.loads(text[start:end + 1])
    except json.JSONDecodeError as exc:
        raise LLMError("JSON 解析失败：%s" % exc)


def validate_response(obj: dict, witness: dict, presented: list) -> tuple:
    """返回 (cleaned, issues)；issues 非空即视为不合格，调用方应回落状态机。"""
    issues = []
    reply = obj.get("reply")
    if not isinstance(reply, str) or not reply.strip():
        issues.append("reply 缺失或非字符串")
        reply = ""
    reply = reply.strip()
    if len(reply) > MAX_REPLY_LEN:
        issues.append("reply 超过 %d 字（%d）" % (MAX_REPLY_LEN, len(reply)))
        reply = reply[:MAX_REPLY_LEN]
    if len(reply) < 4:
        issues.append("reply 过短")

    drift = detect_drift(reply)
    if drift:
        issues.append("人设漂移：命中标记 %s" % "、".join(drift))

    for secret in witness.get("secrets", []):
        if set(secret.get("by", [])) & set(presented):
            continue
        for term in secret.get("terms", []):
            if term and term in reply:
                issues.append("提前剧透：物证 %s 未出示却说出了「%s」" % ("、".join(secret["by"]), secret["label"]))
                break

    delta = obj.get("defense_delta", 0)
    if not isinstance(delta, (int, float)):
        issues.append("defense_delta 非数值")
        delta = 0
    lo, hi = DEFENSE_DELTA_RANGE
    if delta < lo or delta > hi:
        issues.append("defense_delta 越界（%s）" % delta)
        delta = max(lo, min(hi, float(delta)))

    emotion = obj.get("emotion")
    if emotion not in ("滴水不漏", "眼神闪烁", "逻辑动摇", "防线崩溃"):
        emotion = None

    return {"reply": reply, "emotion": emotion, "defense_delta": float(delta)}, issues


class OpenAICompatClient:
    """最小可用的 OpenAI 兼容客户端（仅标准库）。"""

    def __init__(self, base_url: str, api_key: str, model: str, timeout: int = DEFAULT_TIMEOUT):
        self.base_url = (base_url or "").rstrip("/")
        self.api_key = api_key or ""
        self.model = model or ""
        self.timeout = timeout

    @property
    def endpoint(self) -> str:
        if self.base_url.endswith("/chat/completions"):
            return self.base_url
        return self.base_url + "/chat/completions"

    def chat(self, messages: list, temperature: float = 0.7) -> str:
        payload = json.dumps({
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": 400,
        }).encode("utf-8")
        req = urllib.request.Request(
            self.endpoint,
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": "Bearer %s" % self.api_key,
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                body = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:200]
            raise LLMError("HTTP %s：%s" % (exc.code, detail))
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise LLMError("网络错误：%s" % exc)
        try:
            return body["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            raise LLMError("响应结构不符合 OpenAI 协议")


class MockClient:
    """测试与离线演示用的假客户端：按队列返回预设内容。"""

    def __init__(self, replies: list):
        self.replies = list(replies)
        self.calls = []

    def chat(self, messages: list, temperature: float = 0.7) -> str:
        self.calls.append(messages)
        if not self.replies:
            raise LLMError("MockClient 队列已空")
        item = self.replies.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class LLMWitness:
    """把 LLM 包成「可被状态机约束的证人」。

    注意：兜底路径会真实推进状态机（engine.ask），因此本类适合 CLI / 单测 / 离线验收；
    浏览器侧的兜底逻辑是同名的 JS 实现（web/index.html 的 askViaLLM），
    由前端自己决定「采用模型文本」还是「回落到引擎原文」，不会双重推进。
    """

    def __init__(self, client, engine):
        self.client = client
        self.engine = engine
        self.history = []

    def respond(self, question: str) -> dict:
        case = self.engine.case
        wid = self.engine.current
        witness = self.engine.witness(wid)
        state = self.engine.wstate(wid)
        prompt_state = {
            "defense": round(state["defense"]),
            "emotion": self.engine.snapshot()["witnesses"][wid]["emotion"],
            "turns_left": max(0, self.engine.turn_limit - self.engine.turns_used),
            "presented_global": self.engine.snapshot()["presented_global"],
        }
        messages = build_messages(case, witness, prompt_state, self.history, question)
        self.history.append({"role": "user", "text": question})

        try:
            raw = self.client.chat(messages)
            obj = extract_json(raw)
            cleaned, issues = validate_response(obj, witness, prompt_state["presented_global"])
        except LLMError as exc:
            return self._fallback(question, [str(exc)], source="llm-error")

        if issues:
            return self._fallback(question, issues, source="llm-rejected")

        self.history.append({"role": "assistant", "text": cleaned["reply"]})
        return {
            "ok": True,
            "source": "llm",
            "reply": cleaned["reply"],
            "emotion": cleaned["emotion"],
            "defense_delta": cleaned["defense_delta"],
            "issues": [],
        }

    def _fallback(self, question: str, issues: list, source: str) -> dict:
        result = self.engine.ask(question)
        reply = ""
        for event in reversed(result["events"]):
            if event.get("type") == "witness":
                reply = event["text"]
                break
        self.history.append({"role": "assistant", "text": reply})
        return {
            "ok": True,
            "source": source,
            "reply": reply,
            "emotion": result["emotion"],
            "defense_delta": result.get("defense_delta"),
            "issues": issues,
            "engine_result": result,
        }
