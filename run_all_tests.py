"""全量回归：所有项目的单测 + 关键指标，一次跑完。

用法：python run_all_tests.py
"""
from __future__ import annotations

import json
import pathlib
import re
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).parent

PROJECTS = [
    ("15-cite-guard", ["tests.py"], ["eval.py", "eval_holdout.py", "parity.py"]),
    ("16-eval-set-builder", ["tests.py"], ["pipeline.py"]),
    ("17-hallucination-board", ["tests.py"], ["judge.py"]),
    ("18-prompt-arena", ["judge.py"], []),
    ("19-moderation-lint", ["tests.py"], ["pipeline.py"]),
    ("20-agent-trajectory", ["tests.py"], ["-m traj.evaluate"]),
]


def _find_python() -> str:
    """找可用的 python 可执行文件。

    Windows 上 `python` 往往是 App Execution Alias，在非交互环境里
    shutil.which 可能拿到一个打不开的存根，所以直接枚举常见安装路径。
    """
    cands = [
        sys.executable,
        shutil.which("python.exe"),
        shutil.which("python"),
        str(pathlib.Path.home() / "AppData/Local/Programs/Python/Python312/python.exe"),
        r"C:\Python312\python.exe",
        r"C:\Python311\python.exe",
    ]
    for c in cands:
        if c and pathlib.Path(c).is_file():
            return c
    return "python"


PY = _find_python()


def run(cwd: pathlib.Path, args) -> tuple[int, str]:
    # args 可能是字符串（"python tests.py"）也可能是列表
    if isinstance(args, str):
        args = args.split()
    cmd = list(args)
    if cmd[0] == "python":
        cmd[0] = PY
    elif cmd[0].endswith(".py"):
        cmd = [PY] + cmd
    # -m module 这种形式：把 -m 和模块名当整体保留
    elif cmd[0] == "-m":
        cmd = [PY] + cmd
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=300)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def summarize(name: str, out: str) -> list[str]:
    """从输出里抓关键数字。"""
    lines = []
    m = re.search(r"Ran (\d+) tests.*?(OK|FAILED)", out, re.S)
    if m:
        lines.append(f"单测 {m.group(1)} 项 {m.group(2)}")
    m = re.search(r"准确率 ([\d.]+)%", out)
    if m:
        lines.append(f"准确率 {m.group(1)}%")
    m = re.search(r"holdout.*?准确率 ([\d.]+)%", out)
    if m:
        lines.append(f"holdout {m.group(1)}%")
    m = re.search(r"一致 (\d+).*?差异 (\d+)", out)
    if m and int(m.group(2)) == 0:
        lines.append(f"双端一致 {m.group(1)}/{m.group(1)}")
    m = re.search(r"Kappa\s+([\d.]+)", out)
    if m:
        lines.append(f"Kappa {m.group(1)}")
    m = re.search(r"精确率 ([\d.]+)%.*?召回 ([\d.]+)%", out, re.S)
    if m:
        lines.append(f"精确 {m.group(1)}% / 召回 {m.group(2)}%")
    m = re.search(r"F1 ([\d.]+)", out)
    if m:
        lines.append(f"F1 {m.group(1)}")
    return lines


def main():
    print("=" * 74)
    print(f"全量回归（解释器：{PY}）")
    print("=" * 74)
    fails = []
    for name, tests, extras in PROJECTS:
        d = ROOT / name
        if not d.exists():
            print(f"\n⊘ {name}：目录不存在")
            continue
        print(f"\n▸ {name}")
        for args in tests:
            code, out = run(d, args)
            info = summarize(name, out)
            status = "✓" if code == 0 else "✗"
            label = " ".join(args) if isinstance(args, list) else str(args)
            print(f"   {status} {label:28s} {'｜'.join(info) if info else ''}")
            if code != 0:
                fails.append(f"{name}: {label}")
                err = [l for l in out.splitlines() if "Error" in l or "FAIL" in l][:3]
                for e in err:
                    print(f"      {e[:90]}")
        for args in extras:
            code, out = run(d, args)
            info = summarize(name, out)
            status = "✓" if code == 0 else "✗"
            label = " ".join(args) if isinstance(args, list) else str(args)
            print(f"   {status} {label:28s} {'｜'.join(info) if info else ''}")
            if code != 0:
                fails.append(f"{name}: {label}")

    print("\n" + "=" * 74)
    if fails:
        print(f"失败 {len(fails)} 项：")
        for f in fails:
            print("  ✗", f)
    else:
        print("全部通过")
    print("=" * 74)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
