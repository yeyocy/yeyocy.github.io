"""给 _portfolio_data.py 追加渲染函数（render_flagship / render_core）。

原本这两个函数和数据在同一个文件里，反向重建时只恢复了数据部分。
补上后 build_portfolio.py 才能重新生成 index.html。

幂等：已存在则跳过。
"""
from __future__ import annotations

import pathlib

TARGET = pathlib.Path(__file__).parent / "_portfolio_data.py"

RENDER = '''

# ══════════════════════════════════════════════════════════
# 渲染函数（原文件的一部分，反向重建时补回）
# ══════════════════════════════════════════════════════════

def esc(s: str) -> str:
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _foot_html(foot: list) -> str:
    out = []
    for item in foot:
        label, href, text = item
        if href:
            out.append(f'<span>{esc(label)}：<a href="{href}" target="_blank">{esc(text)}</a></span>')
        else:
            out.append(f'<span>{esc(label)}：<code>{esc(text)}</code></span>')
    return "".join(out)


def _metrics_html(metrics: list) -> str:
    return "".join(f'<span class="m">{esc(m)}</span>' for m, *_ in metrics)


def _tags_html(tags: list) -> str:
    return "".join(f'<span class="p-tag">{esc(t)}</span>' for t in tags)


def _points_html(points: list) -> str:
    # points 里含 <b> 等标签，不能再 esc
    return "".join(f"<li>{p}</li>" for p in points)


def render_flagship() -> str:
    f = FLAGSHIP
    return f"""    <div class="proj core">
      <div class="p-hd">
        <span class="p-num">{f['num']}</span>
        <span class="p-title">{esc(f['title'])}</span>
        {_tags_html(f['tags'])}
      </div>
      <p class="p-one">{f['one']}</p>
      <div class="p-metrics">{_metrics_html(f['metrics'])}</div>
      <div class="p-body">
        <ul class="points">{_points_html(f['points'])}</ul>
        <pre class="term">{f['term']}</pre>
      </div>
      <div class="p-foot">{_foot_html(f['foot'])}</div>
    </div>
"""


def render_core(p: dict) -> str:
    return f"""    <div class="proj core">
      <div class="p-hd">
        <span class="p-num">{p['num']}</span>
        <span class="p-title">{esc(p['title'])}</span>
        {_tags_html(p['tags'])}
      </div>
      <p class="p-one">{p['one']}</p>
      <div class="p-metrics">{_metrics_html(p['metrics'])}</div>
      <div class="p-body">
        <ul class="points">{_points_html(p['points'])}</ul>
        <pre class="term">{p['term']}</pre>
      </div>
      <div class="p-foot">{_foot_html(p['foot'])}</div>
    </div>
"""
'''


def main():
    if not TARGET.exists():
        raise SystemExit("_portfolio_data.py 不存在，先跑 rebuild_portfolio_data.py")
    src = TARGET.read_text(encoding="utf-8")
    if "def render_flagship" in src:
        print("已有渲染函数，跳过")
        return
    TARGET.write_text(src.rstrip() + "\n" + RENDER, encoding="utf-8")
    print(f"已追加渲染函数 → {TARGET.stat().st_size:,} bytes")

    import importlib.util
    spec = importlib.util.spec_from_file_location("pd", TARGET)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert hasattr(mod, "render_flagship") and hasattr(mod, "render_core")
    h = mod.render_flagship()
    assert "proj core" in h and "p-num" in h
    print("校验通过：render_flagship 输出", len(h), "字符")


if __name__ == "__main__":
    main()
