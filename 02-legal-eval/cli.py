#!/usr/bin/env python
"""命令行入口。

用法：
    python cli.py --list
    python cli.py --sample good_contract
    python cli.py --sample overreach --format json
    python cli.py --question "..." --file answer.txt --persona 当事人
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from lev.report import render_text
from lev.score import DEFAULT_DATA, evaluate, to_dict

SAMPLES = DEFAULT_DATA / "samples" / "samples.json"


def load_samples() -> list[dict]:
    return json.loads(SAMPLES.read_text(encoding="utf-8"))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="lev", description="法律 AI 回答评测器 v0.1"
    )
    ap.add_argument("--list", action="store_true", help="列出内置样例")
    ap.add_argument("--sample", help="运行指定样例（id）")
    ap.add_argument("--question", help="自定义问题")
    ap.add_argument("--file", help="回答文本文件（配合 --question 使用）")
    ap.add_argument("--answer", help="直接传入回答文本")
    ap.add_argument("--persona", default="当事人",
                    help="提问者身份：当事人 / 法官 / 律师")
    ap.add_argument("--format", choices=["text", "json"], default="text")
    ap.add_argument("--out", help="把 JSON 写入文件")
    args = ap.parse_args(argv)

    samples = load_samples()

    if args.list:
        print(f"共 {len(samples)} 个样例：\n")
        for s in samples:
            print(f"  {s['id']:20s} {s['title']}")
        return 0

    if args.sample:
        s = next((x for x in samples if x["id"] == args.sample), None)
        if not s:
            print(f"[错误] 未找到样例 {args.sample}，用 --list 查看", file=sys.stderr)
            return 2
        question, answer, persona = s["question"], s["answer"], s.get("persona", "当事人")
    elif args.answer:
        question, answer, persona = args.question or "", args.answer, args.persona
    elif args.file:
        question = args.question or ""
        answer = Path(args.file).read_text(encoding="utf-8")
        persona = args.persona
    else:
        ap.print_help()
        return 1

    ev = evaluate(question, answer, persona)

    if args.format == "text":
        print(render_text(ev))
    else:
        print(json.dumps(to_dict(ev), ensure_ascii=False, indent=2))

    if args.out:
        Path(args.out).write_text(
            json.dumps(to_dict(ev), ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"[已写入] {args.out}", file=sys.stderr)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
