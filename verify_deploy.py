"""推送后验证：检查 GitHub 上的文件是否真的到位，以及 Pages 是否可访问。"""
import json
import time
import urllib.error
import urllib.request

REPO = "yeyocy/yeyocy.github.io"


def get(url: str, timeout: int = 20):
    req = urllib.request.Request(url, headers={"User-Agent": "verify/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, b""
    except Exception as e:
        return None, str(e).encode()


def main():
    # 1) 仓库是否有新 commit（不看 API 认证，只看公开信息）
    code, body = get(f"https://api.github.com/repos/{REPO}/commits?per_page=1")
    if code == 200:
        c = json.loads(body)[0]
        print(f"仓库最新 commit: {c['sha'][:8]}  {c['commit']['message'].splitlines()[0][:50]}")
        print(f"  时间: {c['commit']['committer']['date']}")
    else:
        print(f"API 返回 {code}（可能限流，不影响 Pages 检查）")

    # 2) 检查几个关键路径
    targets = [
        ("作品集首页", "https://yeyocy.github.io/"),
        ("cite-guard", "https://yeyocy.github.io/15-cite-guard/web/index.html"),
        ("eval-set-builder", "https://yeyocy.github.io/16-eval-set-builder/web/index.html"),
        ("幻觉榜", "https://yeyocy.github.io/17-hallucination-board/web/index.html"),
        ("prompt-arena", "https://yeyocy.github.io/18-prompt-arena/web/index.html"),
        ("内容审核", "https://yeyocy.github.io/19-moderation-lint/web/index.html"),
        ("Agent 轨迹", "https://yeyocy.github.io/20-agent-trajectory/web/index.html"),
        ("PolicyWar", "https://yeyocy.github.io/12-policy-war/web/index.html"),
    ]
    print("\n线上可访问性：")
    ok = 0
    for name, url in targets:
        code, body = get(url)
        size = len(body) if isinstance(body, bytes) else 0
        good = code == 200 and size > 500
        ok += good
        print(f"  {'✓' if good else '✗'} {name:16s} {code}  {size/1024:.0f} KB  {url}")

    print(f"\n{ok}/{len(targets)} 可访问")
    if ok < len(targets):
        print("\n提示：Pages 部署通常需要 1-3 分钟，稍后重试即可")


if __name__ == "__main__":
    main()
