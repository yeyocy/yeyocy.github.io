"""从已生成的 index.html 反向提取项目数据，重建 _portfolio_data.py。

背景：_portfolio_data.py 被过宽的 .gitignore 规则排除，清理时误删且无 git 备份。
现有 index.html（41.8KB，11 张卡片）内容完整，可反向还原出结构化数据。

用法：python rebuild_portfolio_data.py
输出：_portfolio_data.py（含 FLAGSHIP / CORE / SUPPORT / OTHERS）
"""
from __future__ import annotations

import html as htmlmod
import pathlib
import re

ROOT = pathlib.Path(__file__).parent
SRC = ROOT / "index.html"
OUT = ROOT / "_portfolio_data.py"


def unescape(s: str) -> str:
    """HTML 实体还原，并保留内部标签（<b> 等要留给渲染）。"""
    return htmlmod.unescape(s).strip()


def parse_project(block: str) -> dict:
    num = re.search(r'<span class="p-num">([^<]+)</span>', block)
    title = re.search(r'<span class="p-title">([^<]+)</span>', block)
    tags = re.findall(r'<span class="p-tag">([^<]+)</span>', block)
    one = re.search(r'<p class="p-one">(.*?)</p>', block, re.S)
    metrics = re.findall(r'<span class="m">([^<]+)</span>', block)
    points = re.findall(r'<li>(.*?)</li>', block, re.S)
    term = re.search(r'<pre class="term">(.*?)</pre>', block, re.S)
    foot = re.findall(r'<span>(.*?)</span>', block.split('class="p-foot"')[-1] if 'class="p-foot"' in block else "")

    return {
        "num": num.group(1) if num else "",
        "title": unescape(title.group(1)) if title else "",
        "tags": [unescape(t) for t in tags],
        "one": unescape(one.group(1)) if one else "",
        "metrics": [unescape(m) for m in metrics],
        "points": [unescape(p) for p in points],
        "term": term.group(1) if term else "",
        "foot_raw": foot,
    }


def parse_foot(raw_list: list[str]) -> list[tuple]:
    """把 p-foot 里的 <span> 解析成 (label, href|None, text)。"""
    out = []
    for s in raw_list:
        label = re.match(r'([^：]+)：', unescape(s))
        href = re.search(r'href="([^"]+)"', s)
        if href:
            text = re.search(r'<a[^>]*>([^<]+)</a>', s)
            out.append((label.group(1) if label else "",
                        href.group(1),
                        unescape(text.group(1)) if text else ""))
        else:
            code = re.search(r'<code>([^<]+)</code>', s)
            out.append((label.group(1) if label else "", None,
                        unescape(code.group(1)) if code else ""))
    return out


def main():
    if not SRC.exists():
        raise SystemExit("index.html 不存在")

    html = SRC.read_text(encoding="utf-8")

    # 拆出所有 .proj 块（用 p-num 定位边界）
    starts = [m.start() for m in re.finditer(r'<div class="proj', html)]
    ends = starts[1:] + [html.find('</section>', starts[-1])]
    blocks = [html[s:e] for s, e in zip(starts, ends)]

    projects = [parse_project(b) for b in blocks]
    print(f"解析出 {len(projects)} 个核心项目：{[p['num'] for p in projects]}")

    flagship = projects[0]
    cores = projects[1:]

    # 支撑项目
    supports = []
    for m in re.finditer(
            r'<div class="support">\s*<div class="h"><span class="n">([^<]+)</span>'
            r'<span class="t">([^<]+)</span></div>\s*<p>(.*?)</p>\s*'
            r'<div class="meta"><b>(.*?)</b>(.*?)</div>\s*</div>', html, re.S):
        link = re.search(r'href="([^"]+)"', m.group(5))
        supports.append((m.group(1), unescape(m.group(2)), unescape(m.group(3)),
                         unescape(m.group(4)), link.group(1) if link else ""))
    print(f"支撑项目 {len(supports)} 个")

    # 其他实践
    others = []
    for m in re.finditer(
            r'<div class="other">\s*<div class="n">([^<]+)</div>'
            r'<div class="t">([^<]+)</div>\s*<div class="d">([^<]+)</div>'
            r'\s*<div class="q">([^<]+)</div>', html, re.S):
        others.append((m.group(1), unescape(m.group(2)),
                       unescape(m.group(3)), unescape(m.group(4))))
    print(f"其他实践 {len(others)} 个")

    # ── 生成 Python 文件 ──────────────────────────────
    def py_repr(x) -> str:
        return repr(x)

    lines = ['"""作品集数据（由 rebuild_portfolio_data.py 从 index.html 反向重建）。',
             "",
             "注意：此文件曾被 .gitignore 的 `_*.py` 规则误排除，清理时丢失。",
             "现已修正 .gitignore，此文件应纳入版本控制。",
             '"""',
             "",
             "FLAGSHIP = {"]
    f = flagship
    lines.append(f'    "num": {py_repr(f["num"])},')
    lines.append(f'    "title": {py_repr(f["title"])},')
    lines.append(f'    "tags": {py_repr(f["tags"])},')
    lines.append(f'    "one": {py_repr(f["one"])},')
    lines.append(f'    "metrics": {py_repr([(m, "") for m in f["metrics"]])},')
    lines.append(f'    "points": {py_repr(f["points"])},')
    lines.append(f'    "term": {py_repr(f["term"])},')
    lines.append(f'    "foot": {py_repr(parse_foot(f["foot_raw"]))},')
    lines.append("}")
    lines.append("")
    lines.append("CORE = [")
    for p in cores:
        lines.append("    {")
        lines.append(f'        "num": {py_repr(p["num"])},')
        lines.append(f'        "title": {py_repr(p["title"])},')
        lines.append(f'        "tags": {py_repr(p["tags"])},')
        lines.append(f'        "one": {py_repr(p["one"])},')
        lines.append(f'        "metrics": {py_repr([(m, "") for m in p["metrics"]])},')
        lines.append(f'        "points": {py_repr(p["points"])},')
        lines.append(f'        "term": {py_repr(p["term"])},')
        lines.append(f'        "foot": {py_repr(parse_foot(p["foot_raw"]))},')
        lines.append("    },")
    lines.append("]")
    lines.append("")
    lines.append(f"SUPPORT = {py_repr(supports)}")
    lines.append("")
    lines.append(f"OTHERS = {py_repr(others)}")
    lines.append("")

    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nwrote {OUT} ({OUT.stat().st_size:,} bytes)")

    # 校验：能否 import
    import importlib.util
    spec = importlib.util.spec_from_file_location("pd", OUT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    print(f"import 校验通过：FLAGSHIP={mod.FLAGSHIP['num']}, "
          f"CORE={len(mod.CORE)}, SUPPORT={len(mod.SUPPORT)}, OTHERS={len(mod.OTHERS)}")


if __name__ == "__main__":
    main()
