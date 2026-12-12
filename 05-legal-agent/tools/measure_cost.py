# -*- coding: utf-8 -*-
"""实测一次咨询、一次完整办案各花多少 token。

在进程内直接调用接口函数（不起 HTTP 服务），跑完把数据写到
docs/product/cost_measured.json，供成本模型引用。

    python tools/measure_cost.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from server import ChatReq, chat          # noqa: E402
from agent import usage                   # noqa: E402

CASE = ("我在公司干了3年2个月，月薪12000，公司一直没签书面合同，"
        "上周说我严重违纪把我辞退了，没给任何补偿。")

out: dict = {}

usage.reset()
d1 = chat(ChatReq(message="讲点真实的维权案件", sid="", persona="当事人"))
out["consult"] = {
    "mode": d1.get("mode"),
    "reply_chars": len(d1.get("reply", "")),
    "usage": usage.snapshot(),
}
print("咨询：", out["consult"]["usage"])

usage.reset()
d2 = chat(ChatReq(message=CASE, sid="", persona="当事人"))
asked = 0
while d2.get("status") == "paused" and asked < 3:
    from server import AnswerReq, answer
    d2 = answer(AnswerReq(sid=d2["sid"], answer="有的，2023-10-03 入职，签了合同"))
    asked += 1
out["case"] = {
    "mode": d2.get("mode"),
    "status": d2.get("status"),
    "steps": len(d2.get("trace", [])),
    "asked": asked,
    "total_claim": (d2.get("summary") or {}).get("total", 0),
    "usage": usage.snapshot(),
}
print("办案：", out["case"]["usage"], "| 步数", out["case"]["steps"],
      "| 金额", out["case"]["total_claim"])

p = ROOT / "docs" / "product" / "cost_measured.json"
p.parent.mkdir(parents=True, exist_ok=True)
p.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
print("已写入", p)
