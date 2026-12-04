#!/usr/bin/env python
"""命令行入口。

用法：
    python cli.py                              # 跑默认样本（高风险租赁合同）
    python cli.py data/samples/labor_risky.txt  # 跑劳动合同
    python cli.py data/samples/lease_clean.txt  # 跑对照样本（应几乎无命中）
    python cli.py some.txt --format json --out out.json
    python cli.py --text "第一条 ..."            # 直接传文本
    python cli.py --no-llm                     # 强制纯规则模式
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Windows 控制台默认 GBK，中文会乱码
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from crr.llm import get_llm
from crr.report import render_text
from crr.review import DEFAULT_DATA_DIR, review_text, save_json

DEFAULT_SAMPLE = DEFAULT_DATA_DIR / "samples" / "lease_risky.txt"


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="crr",
        description="合同风险审查助手 v0.1（规则 + 检索 + 可选大模型）",
    )
    p.add_argument("file", nargs="?", help="合同文本文件路径（.txt/.md）")
    p.add_argument("--text", help="直接传入合同文本，替代 file")
    p.add_argument(
        "--format", choices=["text", "json", "both"], default="text", help="输出格式"
    )
    p.add_argument("--out", help="把 JSON 结果写入该文件")
    p.add_argument(
        "--llm",
        default="auto",
        help="大模型 provider：auto/deepseek/qwen/moonshot/siliconflow",
    )
    p.add_argument("--no-llm", action="store_true", help="禁用大模型，纯规则模式")
    p.add_argument("--data-dir", help="数据目录（默认项目内 data/）")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.text:
        text, source = args.text, "<inline>"
    else:
        path = Path(args.file) if args.file else DEFAULT_SAMPLE
        if not path.exists():
            print(f"[错误] 文件不存在：{path}", file=sys.stderr)
            return 2
        text, source = path.read_text(encoding="utf-8"), str(path)

    llm = None if args.no_llm else get_llm(args.llm)

    report = review_text(
        text,
        source=source,
        data_dir=args.data_dir,
        llm=llm,
        use_llm=not args.no_llm,
    )

    if args.format in ("text", "both"):
        print(render_text(report))

    if args.format in ("json", "both") or args.out:
        import json

        payload = json.dumps(
            report.__dict__,
            ensure_ascii=False,
            indent=2,
            default=lambda o: o.__dict__,
        )
        if args.format in ("json", "both"):
            print(payload)
        if args.out:
            save_json(report, args.out)
            print(f"\n[已写入] {args.out}", file=sys.stderr)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
