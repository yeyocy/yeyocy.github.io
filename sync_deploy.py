"""把 15/16/17 三个项目的网页 Demo 汇入 deploy/，再校验链接。

GitHub Pages 的根目录必须是 deploy/。项目源码各自留在自己的目录里，
只把 web/ 下的静态文件复制过来（否则仓库体积翻倍）。

用法：python sync_deploy.py
"""
from __future__ import annotations

import pathlib
import re
import shutil

ROOT = pathlib.Path(__file__).parent
DEPLOY = ROOT / "deploy"

# 需要发布到 Pages 的项目（目录名 -> 静态文件目录）
PUBLISH = {
    "11-courtroom-bluff": "web",
    "12-policy-war": "web",
    "13-offer-radar": "web",
    "14-hook-lab": "web",
    "15-cite-guard": "web",
    "16-eval-set-builder": "web",
    "17-hallucination-board": "web",
    "18-prompt-arena": "web",
    "19-moderation-lint": "web",
    "20-agent-trajectory": "web",
    "21-ai-game-trinity": "web",
    "22-ai-game-duel": "web",
    "23-ai-bridge-rush": "web",
}


def main():
    DEPLOY.mkdir(exist_ok=True)
    for proj, webdir in PUBLISH.items():
        src = ROOT / proj / webdir
        if not src.exists():
            print(f"  ! 跳过 {proj}：{src} 不存在")
            continue
        dst = DEPLOY / proj / webdir
        if dst.exists():
            shutil.rmtree(dst)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(src, dst, ignore=shutil.ignore_patterns("_p", "_tmp*", "*.pyc"))

        # 清掉截图预览（体积大，页面上不直接展示）
        for big in dst.rglob("preview.png"):
            big.unlink(missing_ok=True)

        size = sum(f.stat().st_size for f in dst.rglob("*") if f.is_file())
        print(f"  ✓ {proj}/web  →  deploy/{proj}/web  ({size/1024:.0f} KB)")

    # 校验首页里的内部链接
    idx = DEPLOY / "index.html"
    html = idx.read_text(encoding="utf-8")
    links = set(re.findall(r'href="(\./[^"]+)"', html))
    bad = [l for l in links if not (DEPLOY / l[2:]).exists()]
    print(f"\n内部链接 {len(links)} 个｜失效 {len(bad)}")
    for b in bad:
        print("  X", b)

    total = sum(f.stat().st_size for f in DEPLOY.rglob("*") if f.is_file())
    print(f"deploy 总体积 {total/1024/1024:.1f} MB")


if __name__ == "__main__":
    main()
