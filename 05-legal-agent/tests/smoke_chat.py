# -*- coding: utf-8 -*-
"""冒烟测试：验证 /api/chat 的两条路径（咨询 / 案情）。

前置：先起服务
    python -m uvicorn server:app --port 8005

运行：
    python tests/smoke_chat.py
"""
import json
import urllib.request

BASE = "http://127.0.0.1:8005"

CONSULT = "讲点真实的维权案件"
CASE = ("我在公司干了3年2个月，月薪12000，一直没签书面合同，"
        "上周说我严重违纪把我辞退了，没给任何补偿。")


def post(path: str, payload: dict) -> dict:
    req = urllib.request.Request(
        BASE + path, data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=180) as r:
        return json.loads(r.read().decode())


def main() -> None:
    # 1. 咨询 → 应当直接回答，不进办案流程
    d = post("/api/chat", {"message": CONSULT, "sid": "", "persona": "当事人"})
    assert d.get("mode") == "chat", f"咨询被误判为 {d.get('mode')}"
    assert len(d.get("reply", "")) > 100, "咨询回复过短，可能没正常生成"
    assert not d["reply"].lstrip().startswith("{"), "回复里出现原始 JSON"
    print("[1/2] 咨询路径 OK，回复", len(d["reply"]), "字")

    # 2. 案情 → 应当进入 agent 流程并给出报告
    #    中途可能追问（模型偶尔漏抽某个字段），按提示补答后继续，这正是设计行为
    d = post("/api/chat", {"message": CASE, "sid": "", "persona": "当事人"})
    assert d.get("mode") == "agent", f"案情被误判为 {d.get('mode')}"
    asked = 0
    while d.get("status") == "paused" and asked < 3:
        print(f"    追问：{d.get('question', '')[:60]}")
        d = post("/api/answer", {"sid": d["sid"], "answer": "有的，2023-10-03 入职，签了合同"})
        asked += 1
    assert d.get("status") == "ok", f"流程状态 {d.get('status')}"
    assert d.get("report"), "没有生成报告"
    total = (d.get("summary") or {}).get("total", 0)
    print(f"[2/2] 案情路径 OK：{len(d.get('trace', []))} 步，追问 {asked} 次，可主张 {total:,.0f} 元")
    print("全部通过")


if __name__ == "__main__":
    main()
