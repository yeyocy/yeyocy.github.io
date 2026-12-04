"""Planner：Agent 的大脑，决定下一步做什么。

两套实现，同一个接口：

    ScriptedPlanner   确定性策略。按「当前知道什么 / 还缺什么 / 试过什么」决策，
                      不依赖模型，今天就能跑，结果可复现。
    LLMPlanner        ReAct 循环，模型输出 JSON 动作。配了 key 自动启用。

为什么要两套而不是只用模型：
    1. 模型会漏、会绕圈。脚本策略是基线，能量化「模型到底比基线好多少」。
    2. 没 key 的环境项目仍然可用 —— 这是工程可用性，不是妥协。
    3. 关键决策（什么时候该追问、什么时候该停）本来就该有确定性兜底。

判断逻辑不是写死的顺序，而是读状态：
    「事实缺不缺」→ 缺就追问
    「分析过没有」→ 没分析就分析
    「金额核过没有」→ 没核就核
    「引用校验过没有」→ 没校验就校验
"""

from __future__ import annotations

import json
import os
import re
import urllib.request
from dataclasses import dataclass, field
from typing import Protocol

from . import usage as _usage
from .memory import CaseMemory
from .report import build_draft


@dataclass
class Action:
    thought: str
    tool: str
    args: dict = field(default_factory=dict)
    done: bool = False


class Planner(Protocol):
    name: str
    def next(self, memory: CaseMemory) -> Action: ...


# ---------------------------------------------------------------- 追问话术

_QUESTIONS = {
    "存在劳动关系": ("你和这家单位之间是否存在劳动关系？比如有没有劳动合同、工资流水、工牌、"
                     "考勤记录、工作群聊天记录中的任意一项？", "存在劳动关系"),
    "入职日": ("你是什么时候入职的？请给具体日期，格式如 2023-03-01。"
               "这个日期决定工作年限，直接影响补偿金额。", "入职日"),
    "离职日": ("你是什么时候离职的？请给具体日期。", "离职日"),
    "月工资": ("你离职前 12 个月的平均月工资是多少？税前、含奖金补贴。"
               "这是计算基数，差一千块，补偿就差好几千。", "月工资"),
    "解除方式": ("是哪种情况：①公司单方辞退你 ②双方协商解除 ③你因公司违法被迫离职 "
                 "④你自己主动辞职 ⑤合同到期终止？", "解除方式"),
}


class ScriptedPlanner:
    """确定性策略：读状态，选动作。"""

    name = "scripted"

    def __init__(self, max_ask: int = 3) -> None:
        self.max_ask = max_ask

    def next(self, memory: CaseMemory) -> Action:
        # ① 还没抽事实
        if not memory.facts:
            return Action(
                thought="用户给的是自然语言描述，先把它转成结构化事实，才能谈法律判断。",
                tool="extract_facts", args={},
            )

        # ② 核心事实缺失 → 追问（每个字段只问一次，有上限）
        missing = memory.missing_core()
        todo = [f for f in missing if f not in memory.asked_fields]
        if todo and len(memory.asked_fields) < self.max_ask:
            field = todo[0]
            q, f = _QUESTIONS.get(field, (f"请补充：{field}", field))
            return Action(
                thought=f"缺「{field}」。缺它算出来的金额是错的，"
                        f"等于给用户一个假数——先问清楚。",
                tool="ask_user", args={"question": q, "field": f},
            )
        if missing and not memory.insufficient:
            # 问过了仍然没有：带着残缺信息继续，但在报告里明确标注
            memory.insufficient = True

        # ③ 没做过要件分析
        if not memory.claim_results:
            tail = ("（注意：关键事实仍缺，结论仅供参考）"
                    if memory.insufficient else "")
            return Action(
                thought=f"事实 {len(memory.facts)} 项{tail}。"
                        f"逐要件分析六类请求权，看哪些能立起来。",
                tool="analyze_claims", args={},
            )

        # ④ 成立的请求权，金额还没复核
        for cid in memory.established_claims():
            if cid not in memory.calc_checked:
                name = memory.claim_results[cid]["name"]
                return Action(
                    thought=f"「{name}」要件成立。金额是用户最关心的，单独复核一遍公式。",
                    tool="calc_claim", args={"claim_id": cid},
                )

        # ⑤ 还没检索法条 → 报告要引用，先查
        if not memory.statute_refs:
            est = memory.established_claims()
            query = " ".join(memory.claim_results[c]["name"] for c in est) or "经济补偿"
            return Action(
                thought="报告里的结论必须能溯源到条文，先检索相关法条，"
                        "不能凭记忆写法条号。",
                tool="search_statute", args={"query": query, "top_k": 3},
            )

        # ⑥ 报告草稿还没校验引用
        if not memory.draft:
            memory.draft = build_draft(memory)
            return Action(
                thought="草稿生成了。但在交付前必须自查：里面引的法条是否真实存在、"
                        "条文号有没有写错。这是法律 AI 最容易翻车的地方。",
                tool="check_citations", args={"text": memory.draft},
            )

        # ⑦ 有高危引用问题 → 不交付，先修正
        high = [i for i in memory.citation_issues if i.get("severity") == "high"]
        if high and not memory.report:
            return Action(
                thought=f"自查发现 {len(high)} 处高危引用问题（{high[0]['title']}）。"
                        f"不能带着错误交付，先取原文核对。",
                tool="get_statute",
                args={"law": high[0].get("law", "劳动合同法"), "num": 47},
            )

        # ⑧ 交付
        if not memory.report:
            return Action(
                thought="引用校验通过，可以交付了。",
                tool="write_report", args={"body": memory.draft},
            )

        return Action(thought="案件办理完成。", tool="done", done=True)


# ---------------------------------------------------------------- LLM 策略

_SYSTEM = """你是「法律案件办理系统」的决策循环，不是聊天助手。你的唯一任务：根据当前状态，从下面的工具里选一个执行，输出一个 JSON 对象。你没有反问的余地，工具已经全部列在下面了，缺字段就用 ask_user 问。

可用工具：
{tools}

每一步只输出一个 JSON 对象，不要输出任何解释、不要 markdown、不要代码块围栏：
{{"thought": "一句话说明为什么走这步", "tool": "工具名", "args": {{...}}}}

决策规则（按优先级）：
1. 已知事实里缺「入职日/离职日/月工资/解除方式/是否存在劳动关系」任一核心字段 → 用 ask_user 追问，args 传 question 和 field。
2. 事实齐了但还没 analyze_claims → 调 analyze_claims。
3. 有请求权成立但金额没复核 → 对每个成立的请求权调 calc_claim。
4. 还没检索法条 → 调 search_statute。
5. 报告草稿还没 check_citations → 调 check_citations。
6. 全部处理完 → 调 write_report 或直接 done。
只输出 JSON，禁止输出任何 JSON 以外的文字。"""


def _load_key(name: str) -> str:
    """优先读环境变量，其次读 dsh 凭据库。"""
    v = os.environ.get(name, "")
    if v:
        return v
    p = __import__("pathlib").Path.home() / ".dsh" / ".credentials.yaml"
    if p.exists():
        for line in p.read_text(encoding="utf-8", errors="ignore").splitlines():
            m = re.match(r"\s*([A-Z0-9_]+_API_KEY)\s*:\s*(.+?)\s*$", line)
            if m and m.group(1) == name:
                return m.group(2).strip().strip('"').strip("'")
    return ""


class LLMPlanner:
    """ReAct 策略：模型决定下一步。"""

    name = "llm"

    def __init__(self, base_url: str, model: str, api_key: str = "",
                 fallback: Planner | None = None):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key or _load_key("DEEPSEEK_API_KEY")
        self.fallback = fallback or ScriptedPlanner()
        self._tools_desc = ""
        self.last_error = ""
        self.calls = 0

    def available(self) -> bool:
        return bool(self.api_key)

    def _describe_tools(self, tools: list) -> str:
        if self._tools_desc:
            return self._tools_desc
        lines = []
        for t in tools:
            params = "、".join(f"{k}({v})" for k, v in t.params.items()) or "无"
            lines.append(f"- {t.name}：{t.description}　参数：{params}")
        self._tools_desc = "\n".join(lines)
        return self._tools_desc

    def next(self, memory: CaseMemory, tools: list | None = None) -> Action:
        if not self.available() or not tools:
            return self.fallback.next(memory)

        # 优先走原生 function calling（DeepSeek 官方 / gpt 等做过工具调用对齐的模型）
        try:
            return self._call_tools(memory, tools)
        except Exception as e1:                              # noqa: BLE001
            # 不支持 tools 的端点，退回 JSON 文本模式
            try:
                return self._call(memory, tools, json_mode=True)
            except Exception as e2:                          # noqa: BLE001
                try:
                    return self._call(memory, tools, json_mode=False)
                except Exception as e3:                      # noqa: BLE001
                    self.last_error = (
                        f"{type(e1).__name__} / {type(e2).__name__} / {type(e3).__name__}"
                    )
                    return self.fallback.next(memory)

    def _tools_schema(self, tools: list) -> list:
        """把 ToolSpec 列表转成 OpenAI function-calling 的 tools schema。
        末尾追加一个 done 虚拟工具，让模型在收尾时能显式结束。"""
        out = []
        for t in tools:
            props = {}
            required = []
            for k, v in (t.params or {}).items():
                props[k] = {"type": "string", "description": v}
                required.append(k)
            out.append({
                "type": "function",
                "function": {
                    "name": t.name,
                    "description": t.description,
                    "parameters": {
                        "type": "object",
                        "properties": props,
                        "required": required,
                    },
                },
            })
        out.append({
            "type": "function",
            "function": {
                "name": "done",
                "description": "案件全部办理完成，结束决策循环",
                "parameters": {"type": "object", "properties": {}},
            },
        })
        return out

    def _call_tools(self, memory: CaseMemory, tools: list) -> Action:
        """用原生 function calling 让模型选工具。"""
        state = {
            "原始描述": memory.query,
            "已知事实": memory.facts,
            "缺的核心字段": memory.missing_core(),
            "已追问": memory.asked_fields,
            "请求权结果": {k: v["status"] for k, v in memory.claim_results.items()},
            "已复核金额": memory.calc_checked,
            "已检索法条数": len(memory.statute_refs),
            "已生成文书": list(memory.drafts.keys()),
            "草稿已生成": bool(memory.draft),
            "引用问题": len(memory.citation_issues),
            "已出报告": bool(memory.report),
            "已走步数": len(memory.turns),
        }
        user = f"当前状态：\n{json.dumps(state, ensure_ascii=False, indent=2)}\n\n请决定下一步调用哪个工具。"

        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": _SYSTEM.format(
                    tools=self._describe_tools(tools))},
                {"role": "user", "content": user},
            ],
            "temperature": 0,
            "max_tokens": 800,
            "tools": self._tools_schema(tools),
            "tool_choice": "auto",
        }

        req = urllib.request.Request(
            f"{self.base_url}/chat/completions", data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json",
                     "Authorization": f"Bearer {self.api_key}"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=120) as r:
            d = json.loads(r.read().decode())
        self.calls += 1
        _usage.record(d.get("usage"), self.model)

        msg = d["choices"][0]["message"]
        tool_calls = msg.get("tool_calls")
        if tool_calls:
            # 只取第一个工具调用（agent 单步单工具）
            fn = tool_calls[0].get("function", {})
            name = fn.get("name", "")
            try:
                args = json.loads(fn.get("arguments", "{}"))
            except json.JSONDecodeError:
                args = {}
            # done 是虚拟工具，让模型在收尾时输出它
            return Action(thought="", tool=name, args=args, done=(name == "done"))

        # 模型没调工具，退回文本解析（可能有 content 或 JSON）
        raw = msg.get("content") or ""
        obj = self._parse_json(raw)
        return Action(
            thought=obj.get("thought", ""),
            tool=obj.get("tool", ""),
            args=obj.get("args") or {},
            done=(obj.get("tool") == "done"),
        )

    def _call(self, memory: CaseMemory, tools: list, json_mode: bool) -> Action:
        state = {
            "原始描述": memory.query,
            "已知事实": memory.facts,
            "缺的核心字段": memory.missing_core(),
            "已追问": memory.asked_fields,
            "请求权结果": {k: v["status"] for k, v in memory.claim_results.items()},
            "已复核金额": memory.calc_checked,
            "已检索法条数": len(memory.statute_refs),
            "已生成文书": list(memory.drafts.keys()),
            "草稿已生成": bool(memory.draft),
            "引用问题": len(memory.citation_issues),
            "已出报告": bool(memory.report),
            "已走步数": len(memory.turns),
        }
        user = f"当前状态：\n{json.dumps(state, ensure_ascii=False, indent=2)}\n\n请给出下一步动作。"

        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": _SYSTEM.format(
                    tools=self._describe_tools(tools))},
                {"role": "user", "content": user},
            ],
            "temperature": 0,
            "max_tokens": 500,
        }
        if json_mode:
            body["response_format"] = {"type": "json_object"}

        req = urllib.request.Request(
            f"{self.base_url}/chat/completions", data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json",
                     "Authorization": f"Bearer {self.api_key}"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=120) as r:
            d = json.loads(r.read().decode())
        raw = d["choices"][0]["message"]["content"]
        self.calls += 1
        _usage.record(d.get("usage"), self.model)
        obj = self._parse_json(raw)
        tool = obj.get("tool", "")
        return Action(
            thought=obj.get("thought", ""),
            tool=tool,
            args=obj.get("args") or {},
            done=(tool == "done"),
        )

    @staticmethod
    def _parse_json(raw: str) -> dict:
        """把模型返回的内容解析成 dict，容忍各种脏格式：
        代码块包裹、截断、多余字段、尾部废话。解析不出时抛 ValueError。"""
        text = raw.strip()
        # 1. 去掉 markdown 代码块围栏（```json ... ``` 或 ``` ... ```）
        text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
        text = re.sub(r"\s*```\s*$", "", text)
        # 2. 找第一个 { 到最后一个 } 的区间（截断时用最后一个完整 } 兜底）
        start = text.find("{")
        end = text.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise ValueError("返回内容里没有 JSON 对象")
        candidate = text[start:end + 1]
        # 3. 尝试直接解析；失败则从后往前截断到最后一个可闭合的位置
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            pass
        # 逐层回退：找最后一个 "tool" 键之前的完整前缀做兜底
        idx = candidate.rfind('"tool"')
        if idx != -1:
            head = candidate[:idx]
            tail = candidate[idx:]
            # 提取 tool 值
            mt = re.search(r'"tool"\s*:\s*"([A-Za-z_]+)"', tail)
            mth = re.search(r'"thought"\s*:\s*"(.*?)"', head + tail, flags=re.S)
            if mt:
                obj = {"tool": mt.group(1)}
                if mth:
                    obj["thought"] = mth.group(1)
                # args 尽力提取
                ma = re.search(r'"args"\s*:\s*(\{.*\})', tail, flags=re.S)
                if ma:
                    try:
                        obj["args"] = json.loads(ma.group(1))
                    except json.JSONDecodeError:
                        obj["args"] = {}
                else:
                    obj["args"] = {}
                return obj
        raise ValueError("无法从模型返回中解析出动作 JSON")


def _load_endpoints() -> list[dict]:
    """读多端点配置。

    优先 endpoints.local.json（本地私有，不入库），其次 endpoints.json（公开模板）。
    也兼容旧的单条 llm_endpoint.json。
    """
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent

    for name in ("endpoints.local.json", "endpoints.json"):
        new_path = root / name
        if new_path.exists():
            data = json.loads(new_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                data = data.get("endpoints", [])
            eps = [e for e in data if isinstance(e, dict)]
            if eps:
                return eps

    # 旧格式：llm_endpoint.json 单条，包成列表兼容
    old_path = root / "llm_endpoint.json"
    if old_path.exists():
        cfg = json.loads(old_path.read_text(encoding="utf-8"))
        return [cfg]

    return []


def _probe_endpoint(base_url: str, model: str, api_key: str,
                    timeout: float = 8.0) -> bool:
    """发一个最小 chat 请求探测端点是否可用。只验证连通+鉴权，不关心回答质量。"""
    if not api_key:
        return False
    body = {
        "model": model,
        "messages": [{"role": "user", "content": "ping"}],
        "max_tokens": 1,
    }
    req = urllib.request.Request(
        f"{base_url.rstrip('/')}/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {api_key}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status == 200
    except Exception:
        return False


def get_planner(prefer: str = "auto", probe: bool = True) -> Planner:
    """选一个可用的 LLMPlanner，否则回退脚本策略。

    prefer: "scripted" 强制脚本；"auto" 自动选第一个可用端点（默认）；
            "llm" 只接受真模型，没有可用端点则抛错。
    probe:  是否发真实探测请求验证端点可用。关掉则只按 key 是否存在判断。
    """
    if prefer == "scripted":
        return ScriptedPlanner()

    endpoints = _load_endpoints()
    candidates: list[LLMPlanner] = []
    for ep in endpoints:
        key = _load_key(ep.get("key_name", "DEEPSEEK_API_KEY"))
        if not key:
            continue
        llm = LLMPlanner(ep.get("base_url", ""), ep.get("model", ""), key)
        if probe and not _probe_endpoint(llm.base_url, llm.model, key):
            continue
        candidates.append(llm)

    if candidates and prefer in ("auto", "llm"):
        return candidates[0]

    if prefer == "llm":
        raise RuntimeError(
            f"未找到可用的大模型端点（配置了 {len(endpoints)} 个，"
            f"有 key 的 {sum(1 for e in endpoints if _load_key(e.get('key_name','')))} 个）。"
            f"请检查 endpoints.json 或环境变量里的 API key。"
        )
    return ScriptedPlanner()
