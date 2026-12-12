#!/usr/bin/env python
"""命令行入口。

用法：
    python cli.py --list                       # 列出工作流与 Skill
    python cli.py --validate                   # 静态校验全部工作流
    python cli.py --workflow contract-review --file ../01-contract-risk/data/samples/lease_risky.txt
    python cli.py --workflow answer-audit --sample overreach
    python cli.py --workflow contract-review-plus --file ... --trace
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from wf.engine import run, validate
from wf.workflows import WORKFLOWS, build_registry

ROOT = Path(__file__).resolve().parents[1]
SAMPLES02 = ROOT / "02-legal-eval" / "data" / "samples" / "samples.json"

STATUS_MARK = {"ok": "✓", "failed": "✗", "skipped": "–"}


def load_seed(args) -> dict:
    wf = WORKFLOWS[args.workflow]
    if "text" in wf.seed:
        path = Path(args.file) if args.file else (
            ROOT / "01-contract-risk" / "data" / "samples" / "lease_risky.txt"
        )
        return {"text": path.read_text(encoding="utf-8")}

    samples = json.loads(SAMPLES02.read_text(encoding="utf-8"))
    s = next((x for x in samples if x["id"] == args.sample), samples[0])
    return {"question": s["question"], "answer": s["answer"]}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="lwf", description="法律 AI 工作流编排器 v0.1")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--validate", action="store_true")
    ap.add_argument("--workflow", help="工作流 id")
    ap.add_argument("--file", help="合同文本文件（contract-* 工作流用）")
    ap.add_argument("--sample", help="02 项目样例 id（answer-audit 用）")
    ap.add_argument("--trace", action="store_true", help="打印每步输出")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    args = ap.parse_args(argv)

    reg = build_registry()

    if args.list:
        print(f"Skill（{len(reg.all())} 个）\n")
        for s in reg.all():
            print(f"  {s.name:22s} {s.title}")
            print(f"     {' + '.join(s.inputs)} → {' + '.join(s.outputs)}")
        print(f"\n工作流（{len(WORKFLOWS)} 条）\n")
        for w in WORKFLOWS.values():
            print(f"  {w.id:24s} {w.title}")
            print(f"     {w.description}")
        return 0

    if args.validate:
        bad = 0
        for w in WORKFLOWS.values():
            errs = validate(w, reg)
            if errs:
                bad += 1
                print(f"✗ {w.id}")
                for e in errs:
                    print(f"    {e}")
            else:
                print(f"✓ {w.id}　{w.title}（{len(w.steps)} 步）")
        print(f"\n{len(WORKFLOWS) - bad}/{len(WORKFLOWS)} 通过静态校验")
        return 0 if not bad else 1

    if not args.workflow:
        ap.print_help()
        return 1
    if args.workflow not in WORKFLOWS:
        print(f"[错误] 未知工作流 {args.workflow}，用 --list 查看", file=sys.stderr)
        return 2

    wf = WORKFLOWS[args.workflow]
    seed = load_seed(args)
    ex = run(wf, reg, seed)

    if args.json:
        print(json.dumps({
            "workflow": ex.workflow, "status": ex.status, "ms": round(ex.ms, 2),
            "error": ex.error,
            "steps": [
                {"id": s.id, "skill": s.skill, "title": s.title, "status": s.status,
                 "ms": round(s.ms, 2), "error": s.error, "note": s.note}
                for s in ex.steps
            ],
            "summary": ex.context.get("summary", ""),
        }, ensure_ascii=False, indent=2))
        return 0 if ex.status == "ok" else 1

    W = 74
    print("═" * W)
    print(f" {ex.title}")
    print("═" * W)
    print(f" 状态  {'成功' if ex.status == 'ok' else '失败'}　耗时 {ex.ms:.1f} ms")
    if ex.error:
        print(f" 错误  {ex.error}")
    print()
    print(" ── 执行轨迹 " + "─" * (W - 12))
    for s in ex.steps:
        mark = STATUS_MARK.get(s.status, "?")
        print(f" {mark} {s.id:12s} {s.title:18s} {s.ms:7.1f} ms")
        if s.error:
            print(f"     {s.error}")
        if s.note:
            print(f"     （{s.note}）")
        if args.trace and s.outputs:
            for k, v in s.outputs.items():
                preview = json.dumps(v, ensure_ascii=False)
                if len(preview) > 150:
                    preview = preview[:150] + "…"
                print(f"     {k} = {preview}")

    if ex.context.get("summary"):
        print()
        print(" ── 结论 " + "─" * (W - 9))
        for line in ex.context["summary"].splitlines():
            print(f" {line}")

    print()
    print("═" * W)
    return 0 if ex.status == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
