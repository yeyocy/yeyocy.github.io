"""把 corpus/laws.json 导出成浏览器端 corpus.js。"""
import json
import pathlib

ROOT = pathlib.Path(__file__).parent
d = json.loads((ROOT / "corpus" / "laws.json").read_text(encoding="utf-8"))

c = {
    "articles": {},
    "aliases": {},
    "repealed": {},
    "known": list(d["known_laws"]),
    "totals": {k: v.get("total") for k, v in d.get("totals", {}).items()},
}

for law in d["laws"]:
    c["articles"][law["law"]] = {
        str(a["article"]): {"text": a["text"], "key_terms": a.get("key_terms", []),
                            "topic": a.get("topic", "总则")}
        for a in law["articles"]
    }
    c["aliases"][law["law"]] = law["law"]
    for al in law.get("aliases", []):
        c["aliases"][al] = law["law"]

for law in d["repealed"]:
    if law.get("repealed_on", "-") == "-":
        continue
    v = {"by": law.get("repealed_by"), "on": law.get("repealed_on"), "law": law["law"]}
    c["repealed"][law["law"]] = v
    for al in law.get("aliases", []):
        c["repealed"][al] = v

out = ROOT / "web" / "corpus.js"
out.write_text("window.CORPUS=" + json.dumps(c, ensure_ascii=False, separators=(",", ":")) + ";",
               encoding="utf-8")
print(f"wrote {out} ({out.stat().st_size:,} bytes)")
print(f"法 {len(c['articles'])}｜别名 {len(c['aliases'])}｜废止 {len(c['repealed'])}｜名录 {len(c['known'])}｜总条数 {len(c['totals'])}")
