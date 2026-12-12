import re
import time
import urllib.request


def fetch(url, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": "check/2.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="replace")


def main():
    for attempt in range(1, 11):
        try:
            html = fetch("https://yeyocy.github.io/")
        except Exception as e:
            print(f"  尝试 {attempt}: {e}")
            time.sleep(20)
            continue

        size = len(html)
        cards = re.findall(r'<span class="p-num">([^<]+)</span>', html)
        is_new = "15 个可运行项目" in html and len(cards) >= 10
        jekyll = "Begin Jekyll SEO tag" in html

        print(f"尝试 {attempt}: {size/1024:.1f} KB｜卡片 {len(cards)}｜"
              f"{'Jekyll' if jekyll else '静态'}｜{'新版 ✓' if is_new else '旧版'}")

        if is_new and not jekyll:
            print("\n=== 首页已是新版 ===")
            print("卡片:", cards)
            for kw in ("500+", "Agent 轨迹", "内容审核", "Prompt Arena", "幻觉榜"):
                print(f"  {'✓' if kw in html else '✗'} {kw}")

            # 逐项验证 demo
            targets = [
                ("cite-guard", "15-cite-guard/web/index.html"),
                ("eval-set-builder", "16-eval-set-builder/web/index.html"),
                ("幻觉榜", "17-hallucination-board/web/index.html"),
                ("prompt-arena", "18-prompt-arena/web/index.html"),
                ("内容审核", "19-moderation-lint/web/index.html"),
                ("Agent 轨迹", "20-agent-trajectory/web/index.html"),
                ("PolicyWar", "12-policy-war/web/index.html"),
                ("OfferRadar", "13-offer-radar/web/index.html"),
                ("HookLab", "14-hook-lab/web/index.html"),
                ("破绽法庭", "11-courtroom-bluff/web/index.html"),
            ]
            print("\n=== demo 可访问性 ===")
            ok = 0
            for name, path in targets:
                try:
                    body = fetch(f"https://yeyocy.github.io/{path}")
                    good = len(body) > 500
                    # 检查 data.js 是否存在（依赖它才能渲染）
                    dep = path.replace("index.html", "data.js")
                    dep_ok = True
                    if "17-" in path or "18-" in path or "19-" in path or "20-" in path:
                        try:
                            fetch(f"https://yeyocy.github.io/{dep}")
                        except Exception:
                            dep_ok = False
                    ok += good and dep_ok
                    print(f"  {'✓' if good and dep_ok else '✗'} {name:18s} {len(body)/1024:5.1f} KB"
                          f"{'' if dep_ok else '  (data.js 缺失)'}")
                except Exception as e:
                    print(f"  ✗ {name:18s} {e}")
            print(f"\n{ok}/{len(targets)} 完整可用")
            return
        time.sleep(25)

    print("\n还没生效，可能需要更长时间，或需要手动检查 Pages 设置")


if __name__ == "__main__":
    main()
