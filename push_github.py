"""用 GitHub API 批量推送文件，不依赖 git remote。

为什么要这个：本机 git 的 HTTP 传输层经常被企业代理/证书拦，
而纯 HTTPS + token 的 REST API 更稳。逻辑：
  1. 查 main 分支最新 commit（拿 tree sha / parent）
  2. 为每个文件创建 blob
  3. 创建一棵新 tree（base_tree = 上一个 tree 则增量）
  4. 创建 commit
  5. 更新 ref

用法：
    $env:GITHUB_TOKEN="ghp_xxx"
    python push_github.py --repo yeyocy/yeyocy.github.io --branch main
    python push_github.py --repo yeyocy/yeyocy --branch main --no-deploy
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import pathlib
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"
ROOT = pathlib.Path(__file__).parent


def req(method: str, path: str, body=None, token: str = ""):
    url = path if path.startswith("http") else API + path
    data = json.dumps(body).encode("utf-8") if body is not None else None
    r = urllib.request.Request(url, data=data, method=method, headers={
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "ai-career-push",
        "Content-Type": "application/json",
    })
    try:
        with urllib.request.urlopen(r, timeout=120) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, (json.loads(raw) if raw.strip() else {})
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8") or "{}")


def collect(include_deploy: bool) -> dict[str, pathlib.Path]:
    """收集要推送的文件：项目源码 + 作品集 + 简历。

    不推：归档、导出包、截图、临时脚本、本地配置。
    """
    skip_dirs = {"archive", "EXPORT_20261211", "Antigravity_Mac_Export_20261209",
                 "_contractagent", "github-pages-release", "github-pages-release-full",
                 "site", "portfolio", "app", "build", ".git", "mingit"}
    skip_ext = {".png", ".jpg", ".jpeg", ".zip", ".pyc", ".log", ".exe", ".dll"}

    out: dict[str, pathlib.Path] = {}
    for p in ROOT.rglob("*"):
        if not p.is_file():
            continue
        rel = p.relative_to(ROOT)
        parts = set(rel.parts)
        if parts & skip_dirs:
            continue
        if p.suffix.lower() in skip_ext:
            continue
        if p.name.startswith("_") and p.suffix == ".py":
            continue
        if "__pycache__" in rel.parts:
            continue
        if not include_deploy and rel.parts and rel.parts[0] == "deploy":
            continue
        if p.stat().st_size > 8 * 1024 * 1024:      # API 单文件上限保守值
            continue
        out[rel.as_posix()] = p
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True, help="owner/name")
    ap.add_argument("--branch", default="main")
    ap.add_argument("--message", default="update")
    ap.add_argument("--no-deploy", action="store_true", help="不推 deploy/")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        print("缺少 GITHUB_TOKEN", file=sys.stderr)
        return 2

    files = collect(include_deploy=not args.no_deploy)
    total = sum(p.stat().st_size for p in files.values())
    print(f"待推 {len(files)} 个文件｜{total/1024/1024:.1f} MB")
    if args.dry_run:
        for k in sorted(files)[:20]:
            print("  ", k)
        return 0

    # 1) 分支 HEAD
    code, ref = req("GET", f"/repos/{args.repo}/git/ref/heads/{args.branch}", token=token)
    parent_sha = None
    base_tree = None
    if code == 200:
        parent_sha = ref["object"]["sha"]
        code2, commit = req("GET", f"/repos/{args.repo}/git/commits/{parent_sha}", token=token)
        if code2 == 200:
            base_tree = commit["tree"]["sha"]
        print(f"现有分支 {args.branch} @ {parent_sha[:8]}")
    else:
        print(f"分支不存在（{code}），将创建首个 commit")

    # 2) 上传 blobs
    tree_items = []
    fail = 0
    for i, (rel, path) in enumerate(sorted(files.items()), 1):
        raw = path.read_bytes()
        try:
            content = base64.b64encode(raw).decode("ascii")
            code, blob = req("POST", f"/repos/{args.repo}/git/blobs",
                             {"content": content, "encoding": "base64"}, token=token)
            if code in (200, 201):
                tree_items.append({"path": rel, "mode": "100644",
                                   "type": "blob", "sha": blob["sha"]})
            else:
                fail += 1
                if fail <= 3:
                    print(f"  X {rel}: {blob.get('message')}")
        except Exception as e:
            fail += 1
            if fail <= 3:
                print(f"  X {rel}: {e}")
        if i % 50 == 0:
            print(f"  [{i}/{len(files)}]")

    print(f"blob 完成：{len(tree_items)} 成功｜{fail} 失败")
    if not tree_items:
        return 1

    # 3) tree
    tree_body = {"tree": tree_items}
    if base_tree:
        tree_body["base_tree"] = base_tree
    code, tree = req("POST", f"/repos/{args.repo}/git/trees", tree_body, token=token)
    if code not in (200, 201):
        print("tree 失败:", tree.get("message"))
        return 1

    # 4) commit
    cbody = {"message": args.message, "tree": tree["sha"]}
    if parent_sha:
        cbody["parents"] = [parent_sha]
    code, commit = req("POST", f"/repos/{args.repo}/git/commits", cbody, token=token)
    if code not in (200, 201):
        print("commit 失败:", commit.get("message"))
        return 1

    # 5) 更新分支
    if parent_sha:
        code, upd = req("PATCH", f"/repos/{args.repo}/git/refs/heads/{args.branch}",
                        {"sha": commit["sha"], "force": False}, token=token)
    else:
        code, upd = req("POST", f"/repos/{args.repo}/git/refs",
                        {"ref": f"refs/heads/{args.branch}", "sha": commit["sha"]},
                        token=token)

    if code in (200, 201):
        print(f"\n✓ 推送成功：{args.repo} @ {commit['sha'][:8]}")
        print(f"  https://github.com/{args.repo}")
        return 0
    print("分支更新失败:", upd.get("message"))
    return 1


if __name__ == "__main__":
    sys.exit(main())
