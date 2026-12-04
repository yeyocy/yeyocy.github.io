import json
import sys
import urllib.request

sys.stdout.reconfigure(encoding="utf-8")


def post(url, data):
    req = urllib.request.Request(
        url, data=json.dumps(data).encode(),
        headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=60))


p = post("http://127.0.0.1:8005/api/start", {"query": "整理材料", "persona": "律师"})
print("status:", p["status"], "| steps:", len(p["trace"]))
for t in p["trace"]:
    print(f"  [{t['n']}] {t['action']}")
print("report:", len(p["report"] or ""), "字")

p2 = post("http://127.0.0.1:8005/api/start",
          {"query": "公司把我辞了，什么补偿都没给", "persona": "当事人"})
print("\n当事人模式 status:", p2["status"], "| steps:", len(p2["trace"]),
      "| 追问:", bool(p2["question"]))
