"""把指定简历 HTML 渲染成 PDF 并检查页数。

用法：python render_pdfs.py [前缀过滤]
"""
from __future__ import annotations

import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).parent
EDGE = next((p for p in [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
] if pathlib.Path(p).exists()), None)

FORBIDDEN = ["赋能", "闭环", "沉淀", "方法论", "贵司", "非常荣幸", "统招一本", "拿了20", "90%"]


def render(html: pathlib.Path) -> pathlib.Path:
    pdf = html.with_suffix(".pdf")
    subprocess.run([EDGE, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                    f"--user-data-dir={ROOT / '_pdfprof'}",
                    f"--print-to-pdf={pdf}", html.as_uri()],
                   check=True, timeout=180, capture_output=True)
    return pdf


def main():
    prefix = sys.argv[1] if len(sys.argv) > 1 else "_v11"
    if not EDGE:
        raise SystemExit("找不到 Edge/Chrome")
    try:
        import pymupdf as fitz
    except ImportError:
        import fitz  # noqa

    htmls = sorted(ROOT.glob(f"*{prefix}.html"))
    if not htmls:
        raise SystemExit(f"没有匹配 *{prefix}.html 的文件")

    print(f"{'文件':46s} {'页数':>4} {'大小':>9}  检查")
    print("-" * 86)
    bad = 0
    for h in htmls:
        pdf = render(h)
        doc = fitz.open(pdf)
        pages = len(doc)
        text = "".join(p.get_text() for p in doc)
        doc.close()
        hits = [w for w in FORBIDDEN if w in text]
        flag = "OK" if pages == 1 and not hits else "!"
        if flag == "!":
            bad += 1
        print(f"{h.name[:44]:46s} {pages:4d} {pdf.stat().st_size/1024:8.1f}K  "
              f"{flag} {','.join(hits) if hits else ''}")
    print("-" * 86)
    print(f"{len(htmls)} 份｜问题 {bad} 份")

    prof = ROOT / "_pdfprof"
    if prof.exists():
        import shutil
        shutil.rmtree(prof, ignore_errors=True)


if __name__ == "__main__":
    main()
