"""Python ↔ JS 双端一致性校验。

为什么必须做：网页 Demo 用的是 JS 重写的判定引擎。如果两边结果不一致，
那网页上展示的分数就不可信，简历里"与 Python 结果一致"这句话就是假的。
"""
from __future__ import annotations

import json
import pathlib
import subprocess

from citeguard.checker import SEVERITY, check

ROOT = pathlib.Path(__file__).parent
DATA = ROOT / "data"


def py_predict(q: str, a: str) -> dict:
    rep = check(a, q)
    codes = [i.code for i in rep.issues]
    pred = "OK" if not codes else max(codes, key=lambda c: SEVERITY.get(c, 0))
    return {"risk": rep.risk, "pred": pred, "checked": rep.checked,
            "codes": sorted(codes), "score": rep.risk_score}


def main():
    samples = []
    for fn in ("gold.json", "holdout.json"):
        p = DATA / fn
        if p.exists():
            for s in json.loads(p.read_text(encoding="utf-8"))["samples"]:
                samples.append({"q": s["question"], "a": s["answer"], "label": s["label"]})

    payload = DATA / "_parity_in.json"
    payload.write_text(json.dumps(samples, ensure_ascii=False), encoding="utf-8")

    js = r"""
const fs = require('fs');
const path = require('path');
const root = process.argv[2];
const vm = require('vm');
const sandbox = { console };
sandbox.window = sandbox;
sandbox.globalThis = sandbox;
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(path.join(root, 'web', 'corpus.js'), 'utf8'), sandbox);
vm.runInContext(fs.readFileSync(path.join(root, 'web', 'engine.js'), 'utf8'), sandbox);
const CG = sandbox.CiteGuard;
const data = JSON.parse(fs.readFileSync(path.join(root, 'data', '_parity_in.json'), 'utf8'));
const out = data.map(s => {
  const r = CG.check(s.a, s.q);
  const codes = r.issues.map(i => i.code);
  const sev = CG.SEVERITY;
  const pred = codes.length ? codes.reduce((a, b) => sev[a] >= sev[b] ? a : b) : 'OK';
  return { risk: r.risk, pred: pred, checked: r.checked, codes: codes.slice().sort(), score: r.risk_score };
});
process.stdout.write(JSON.stringify(out));
"""
    js_file = DATA / "_parity.js"
    js_file.write_text(js, encoding="utf-8")

    res = subprocess.run(["node", str(js_file), str(ROOT)],
                         capture_output=True, text=True, encoding="utf-8")
    if res.returncode != 0:
        print("node failed:", res.stderr[:800])
        return
    js_out = json.loads(res.stdout)

    diffs = []
    for s, j in zip(samples, js_out):
        p = py_predict(s["q"], s["a"])
        if p != j:
            diffs.append({"q": s["q"][:40], "py": p, "js": j})

    print(f"样本 {len(samples)}｜一致 {len(samples) - len(diffs)}｜差异 {len(diffs)}")
    if diffs:
        for d in diffs[:10]:
            print("\n问题:", d["q"])
            print("  py:", d["py"])
            print("  js:", d["js"])
    else:
        print("双端完全一致 ✓")

    (DATA / "parity_report.json").write_text(json.dumps(
        {"n": len(samples), "diffs": len(diffs), "details": diffs[:20]},
        ensure_ascii=False, indent=1), encoding="utf-8")

    for f in (payload, js_file):
        f.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
