#!/usr/bin/env python
"""审计一段大模型的法律回答。

用法：
    # 让模型答，然后审计（用实测可用的中转站）
    python cli.py --query "我在公司干了3年2个月，月薪12000……" --model

    # 审计已有的回答文件
    python cli.py --query "……" --answer-file answer.txt

    # 指定模型
    python cli.py --query "……" --model --model-name gpt-6.2-sol
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "04-labor-calc"))

from lc.extract import get_extractor          # noqa: E402

from audit.compare import compare             # noqa: E402
from audit.extract import extract             # noqa: E402
from audit.report import render               # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="audit", description="大模型法律回答审计器")
    ap.add_argument("--query", required=True, help="用户原始问题/案情")
    ap.add_argument("--answer-file", help="待审的回答文本文件")
    ap.add_argument("--model", action="store_true", help="先让模型作答再审计")
    ap.add_argument("--model-name", default="gpt-5.6-sol")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--save-answer", help="把模型回答另存到该文件")
    args = ap.parse_args(argv)

    # ① 事实
    facts = get_extractor("rule").extract(args.query).facts
    facts.setdefault("社平工资", 11761)

    # ② 回答
    model_name = ""
    if args.model:
        from gen import ask
        r = ask(args.query, model=args.model_name)
        answer, model_name = r["answer"], r["model"]
        print(f"[模型] {model_name}　{r['ms']} ms　{len(answer)} 字", file=sys.stderr)
        if args.save_answer:
            Path(args.save_answer).write_text(answer, encoding="utf-8")
    elif args.answer_file:
        answer = Path(args.answer_file).read_text(encoding="utf-8")
    else:
        print("[错误] 需要 --model 或 --answer-file", file=sys.stderr)
        return 2

    # ③ 抽取 + 比对
    ext = extract(answer)
    res = compare(facts, ext, answer)

    if args.json:
        print(json.dumps({
            "model": model_name,
            "model_total": res.model_total,
            "engine_total": res.engine_total,
            "gap": res.gap,
            "items": [
                {"label": i.label, "model": i.model_amount, "engine": i.engine_amount,
                 "status": i.engine_status, "verdict": i.verdict, "note": i.note}
                for i in res.items
            ],
            "citation_issues": res.citation_issues,
            "disputes": res.disputes,
        }, ensure_ascii=False, indent=2))
        return 0

    print()
    print("【模型的原始回答】")
    print("─" * 78)
    print(answer)
    print()
    print(render(res, model_name, len(answer)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
