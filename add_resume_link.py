"""在作品集首页插入简历下载入口（幂等：已存在则跳过）。"""
import pathlib

ROOT = pathlib.Path(__file__).parent
TARGETS = [ROOT / "index.html", ROOT / "deploy" / "index.html"]

BUTTON = (
    '<a href="./resume/李成业_AI产品经理_2027届_v11.pdf" target="_blank" '
    'style="display:inline-flex;align-items:center;gap:6px;padding:7px 14px;'
    'border-radius:8px;background:#fff;color:var(--ink2);border:1px solid var(--line);'
    'font-size:13px;font-weight:600;text-decoration:none">⬇ 简历 PDF</a>'
)

ANCHOR = '📂 GitHub</a>'


def main():
    for path in TARGETS:
        if not path.exists():
            print(f"  跳过（不存在）: {path}")
            continue
        html = path.read_text(encoding="utf-8")
        if "简历 PDF" in html:
            print(f"  已有入口，跳过: {path.name}")
            continue
        if ANCHOR not in html:
            print(f"  ! 找不到锚点: {path.name}")
            continue
        html = html.replace(ANCHOR, ANCHOR + "\n      " + BUTTON, 1)
        path.write_text(html, encoding="utf-8")
        print(f"  ✓ 已插入: {path} ({path.stat().st_size/1024:.1f} KB)")


if __name__ == "__main__":
    main()
