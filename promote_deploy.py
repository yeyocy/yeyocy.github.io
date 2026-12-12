"""把 deploy/ 的内容提升到仓库根目录。

为什么：GitHub Pages 默认从仓库根目录发布（main /），
而我们的作品集和 demo 都在 deploy/ 下，导致线上 404。

做法：把 deploy/ 里所有文件复制到根目录同名位置，deploy/ 保留（本地仍可用）。
"""
from __future__ import annotations

import pathlib
import shutil

ROOT = pathlib.Path(__file__).parent
DEPLOY = ROOT / "deploy"


def main():
    if not DEPLOY.exists():
        raise SystemExit("deploy/ 不存在")

    copied = 0
    for src in DEPLOY.rglob("*"):
        if not src.is_file():
            continue
        rel = src.relative_to(DEPLOY)
        dst = ROOT / rel
        # deploy/index.html → 根 index.html
        if dst.exists() and dst.samefile(src):
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        copied += 1
        if copied <= 5 or copied % 20 == 0:
            print(f"  {rel.as_posix()}")

    print(f"\n复制 {copied} 个文件到根目录")
    print(f"根 index.html: {'存在' if (ROOT / 'index.html').exists() else '缺失'}")


if __name__ == "__main__":
    main()
