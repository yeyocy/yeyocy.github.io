#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""把 data/cases.json 打包成 web/bundle_data.js。

为什么需要这一步：
    GitHub Pages / file:// 都是纯静态环境，fetch('data/cases.json') 会触发
    跨目录读取甚至 CORS 拦截。用一个普通 <script> 把数据挂到 window 上，
    双击 index.html 也能零请求、零报错地跑起来。

    python tools/build_bundle.py          # 生成 web/bundle_data.js
    python tools/build_bundle.py --check   # 只校验是否与 cases.json 同步（CI 用）

tests.py 里有一项单测就是 --check 的逻辑：bundle 与 cases.json 不一致即失败。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CASES = os.path.join(ROOT, "data", "cases.json")
OUT = os.path.join(ROOT, "web", "bundle_data.js")
HEADER = "/* 由 tools/build_bundle.py 从 data/cases.json 生成，请勿手改 */\n"


def payload() -> str:
    with open(CASES, "r", encoding="utf-8") as fh:
        raw = fh.read()
    data = json.loads(raw)
    data["meta"]["bundle_sha256"] = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]
    return json.dumps(data, ensure_ascii=False, indent=2)


def body() -> str:
    return HEADER + "window.__COURTROOM_BUNDLE__ = " + payload() + ";\n"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="生成 web/bundle_data.js")
    parser.add_argument("--check", action="store_true", help="只校验同步状态")
    args = parser.parse_args(argv)

    expected = body()
    if args.check:
        if not os.path.isfile(OUT):
            print("bundle_data.js 不存在")
            return 1
        with open(OUT, "r", encoding="utf-8") as fh:
            current = fh.read()
        if current != expected:
            print("bundle_data.js 与 data/cases.json 不同步，请重新运行 tools/build_bundle.py")
            return 1
        print("bundle_data.js 与 data/cases.json 一致")
        return 0

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(expected)
    size = os.path.getsize(OUT)
    print("已生成 web/bundle_data.js（%.1f KB）" % (size / 1024))
    return 0


if __name__ == "__main__":
    sys.exit(main())
