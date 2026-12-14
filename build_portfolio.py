"""生成 deploy/index.html（单文件作品集）。

用法：python build_portfolio.py
"""
from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import _portfolio_data as D  # noqa: E402

OUT = pathlib.Path(__file__).parent / "deploy" / "index.html"

HEAD = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>李成业 · AI 工程作品</title>
<meta name="description" content="法学本科转 AI 方向，15 个可运行项目：合同审查桌面版、法条引证校验、评测集工坊、真实模型幻觉榜、Agent 轨迹评测、内容审核引擎、prompt 实测。每个都有可复现的数字和一条能跑的命令。">
<style>
  :root{
    --bg:#fbfbfc; --card:#fff; --ink:#14181f; --ink2:#3d4653;
    --dim:#6b7480; --faint:#9aa3ae; --line:#e6e9ee; --line2:#f0f2f5;
    --brand:#0b4f9e; --brand-soft:#eef4fb; --brand-line:#cfe0f3;
    --ok:#1a7f37; --warn:#9a6200; --bad:#c5221f;
    --mono:ui-monospace,"Cascadia Mono",Consolas,monospace;
    --maxw:1080px;
  }
  *{box-sizing:border-box}
  html{scroll-behavior:smooth}
  body{margin:0;background:var(--bg);color:var(--ink);
    font-family:-apple-system,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;
    line-height:1.75;-webkit-font-smoothing:antialiased}
  .wrap{max-width:var(--maxw);margin:0 auto;padding:0 28px}
  a{color:var(--brand);text-decoration:none}
  a:hover{text-decoration:underline}
  header{padding:72px 0 44px;border-bottom:1px solid var(--line)}
  .kicker{font-size:12.5px;letter-spacing:2.5px;color:var(--brand);
    font-weight:700;text-transform:uppercase;margin-bottom:18px}
  h1{font-size:44px;line-height:1.25;margin:0 0 18px;letter-spacing:-.5px;font-weight:800}
  h1 .thin{font-weight:300;color:var(--dim)}
  .lede{font-size:16.5px;color:var(--ink2);max-width:740px;margin:0 0 30px}
  .lede b{color:var(--ink);font-weight:650}
  .stats{display:flex;flex-wrap:wrap;gap:34px;margin-top:34px}
  .stat .n{font-size:26px;font-weight:800;letter-spacing:-.5px;line-height:1.1}
  .stat .l{font-size:12px;color:var(--dim);margin-top:3px;letter-spacing:.3px}
  section{padding:64px 0;border-bottom:1px solid var(--line)}
  section:last-of-type{border-bottom:0}
  .sec-hd{display:flex;align-items:baseline;gap:14px;margin-bottom:8px}
  .sec-num{font-family:var(--mono);font-size:12px;color:var(--faint);
    font-weight:700;letter-spacing:1px}
  h2{font-size:23px;margin:0;letter-spacing:-.3px;font-weight:750}
  .sec-sub{font-size:14px;color:var(--dim);margin:0 0 34px;max-width:700px}
  .caps{display:grid;gap:1px;background:var(--line);border:1px solid var(--line);
    border-radius:12px;overflow:hidden}
  .cap{display:grid;grid-template-columns:34px 1fr 132px;gap:16px;align-items:center;
    background:var(--card);padding:14px 18px}
  .cap .idx{font-family:var(--mono);font-size:12px;color:var(--faint);font-weight:700}
  .cap .name{font-size:14.5px;font-weight:600}
  .cap .name small{display:block;font-weight:400;font-size:12.5px;color:var(--dim);margin-top:1px}
  .cap .proof{font-size:12.5px;color:var(--dim);text-align:right}
  .cap .proof b{color:var(--ok);font-weight:700}
  .proj{background:var(--card);border:1px solid var(--line);border-radius:14px;
    padding:26px 28px;margin-bottom:18px}
  .proj.core{border-color:var(--brand-line);background:linear-gradient(180deg,#fdfeff,#f9fbfe)}
  .p-hd{display:flex;align-items:baseline;gap:12px;flex-wrap:wrap;margin-bottom:6px}
  .p-num{font-family:var(--mono);font-size:12px;font-weight:800;color:#fff;
    background:var(--brand);padding:2px 8px;border-radius:5px;letter-spacing:.5px}
  .proj:not(.core) .p-num{background:#8d98a6}
  .p-title{font-size:18.5px;font-weight:750;letter-spacing:-.2px}
  .p-tag{font-size:11.5px;color:var(--brand);background:var(--brand-soft);
    border:1px solid var(--brand-line);padding:2px 9px;border-radius:999px;font-weight:600}
  .p-one{font-size:14.5px;color:var(--ink2);margin:2px 0 16px}
  .p-metrics{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:16px}
  .m{font-size:12px;padding:4px 10px;border-radius:6px;background:#f6f8fa;
    border:1px solid var(--line2);color:var(--ink2)}
  .m b{color:var(--ink);font-weight:750;font-family:var(--mono);font-size:12.5px}
  .p-body{display:grid;grid-template-columns:1fr 1fr;gap:22px;align-items:start}
  .points{list-style:none;padding:0;margin:0}
  .points li{font-size:13.5px;color:var(--ink2);padding-left:16px;position:relative;margin-bottom:7px}
  .points li::before{content:"";position:absolute;left:0;top:10px;width:5px;height:5px;
    border-radius:50%;background:var(--brand);opacity:.55}
  .points li b{color:var(--ink);font-weight:650}
  pre.term{margin:0;background:#11151b;color:#c8d3e0;border-radius:10px;
    padding:14px 16px;font-family:var(--mono);font-size:11.5px;line-height:1.72;
    overflow-x:auto;white-space:pre}
  pre.term .g{color:#4ec97a}
  pre.term .y{color:#e0b44a}
  pre.term .r{color:#f0736b}
  pre.term .b{color:#5aa9f0}
  .p-foot{display:flex;gap:14px;flex-wrap:wrap;margin-top:16px;padding-top:14px;
    border-top:1px solid var(--line2);font-size:12.5px;color:var(--dim)}
  .p-foot code{font-family:var(--mono);font-size:11.5px;background:#f4f6f9;
    padding:2px 7px;border-radius:4px;color:var(--ink2)}
  .support{background:var(--card);border:1px solid var(--line);border-radius:12px;
    padding:20px 24px;margin-bottom:14px}
  .support .h{display:flex;align-items:baseline;gap:11px;flex-wrap:wrap;margin-bottom:4px}
  .support .n{font-family:var(--mono);font-size:11.5px;font-weight:800;color:#fff;
    background:#8d98a6;padding:2px 7px;border-radius:5px}
  .support .t{font-size:16px;font-weight:700}
  .support p{font-size:13.5px;color:var(--ink2);margin:0 0 8px}
  .support .meta{font-size:12.5px;color:var(--dim)}
  .support .meta b{color:var(--ok);font-weight:700;font-family:var(--mono)}
  .other-list{border:1px solid var(--line);border-radius:12px;overflow:hidden;background:var(--card)}
  .other{display:grid;grid-template-columns:44px 190px 1fr 170px;gap:14px;align-items:baseline;
    padding:11px 18px;border-bottom:1px solid var(--line2);font-size:13px}
  .other:last-child{border-bottom:0}
  .other .n{font-family:var(--mono);font-size:11px;color:var(--faint);font-weight:700}
  .other .t{font-weight:600;color:var(--ink2)}
  .other .d{color:var(--dim);font-size:12.5px}
  .other .q{color:var(--dim);font-size:12px;text-align:right;font-family:var(--mono)}
  footer{padding:56px 0 72px}
  .contact{display:flex;flex-wrap:wrap;gap:28px;font-size:14px;color:var(--ink2)}
  .contact div span{color:var(--faint);font-size:12px;display:block;margin-bottom:2px}
  .fineprint{font-size:12px;color:var(--faint);margin-top:34px;line-height:1.9}
  @media(max-width:860px){
    h1{font-size:32px}
    .p-body{grid-template-columns:1fr}
    .cap{grid-template-columns:28px 1fr;gap:10px}
    .cap .proof{grid-column:2;text-align:left}
    .other{grid-template-columns:36px 1fr;gap:8px}
    .other .d,.other .q{grid-column:2;text-align:left}
    header{padding:48px 0 32px}
    section{padding:44px 0}
    .stats{gap:22px}
  }
</style>
</head>
<body>
<header>
  <div class="wrap">
    <div class="kicker">AI Engineering Portfolio</div>
    <h1>李成业<br><span class="thin">法学本科 → AI 产品与评测</span></h1>
    <p class="lede">
      我的路径不是「做一个法律问答助手」，而是<b>用工程方法解决模型不可靠的地方</b>——
      法条不能编、结论要能溯源、评测要说清口径、策略要算得清账。
      <b>每个项目都有可复现的数字和一条能跑的命令</b>，不写「精通」，只写「跑过多少次、错在哪」。
    </p>
    <div style="display:flex;flex-wrap:wrap;gap:10px;margin:0 0 8px">
      <a href="https://github.com/yeyocy/ContractAgent" target="_blank" style="display:inline-flex;align-items:center;gap:6px;padding:7px 14px;border-radius:8px;background:var(--brand);color:#fff;font-size:13px;font-weight:600;text-decoration:none">★ 旗舰仓库：ContractAgent v4</a>
      <a href="./15-cite-guard/web/index.html" target="_blank" style="display:inline-flex;align-items:center;gap:6px;padding:7px 14px;border-radius:8px;background:var(--brand-soft);color:var(--brand);border:1px solid var(--brand-line);font-size:13px;font-weight:600;text-decoration:none">▶ 在线试：法条引证校验</a>
      <a href="./16-eval-set-builder/web/index.html" target="_blank" style="display:inline-flex;align-items:center;gap:6px;padding:7px 14px;border-radius:8px;background:var(--brand-soft);color:var(--brand);border:1px solid var(--brand-line);font-size:13px;font-weight:600;text-decoration:none">▶ 在线试：评测集工坊</a>
      <a href="./23-ai-bridge-rush/web/index.html" target="_blank" style="display:inline-flex;align-items:center;gap:6px;padding:7px 14px;border-radius:8px;background:var(--brand-soft);color:var(--brand);border:1px solid var(--brand-line);font-size:13px;font-weight:600;text-decoration:none">▶ 在线试：海桥狂潮 3D</a>
      <a href="https://github.com/yeyocy" target="_blank" style="display:inline-flex;align-items:center;gap:6px;padding:7px 14px;border-radius:8px;background:#fff;color:var(--ink2);border:1px solid var(--line);font-size:13px;font-weight:600;text-decoration:none">📂 GitHub</a>
      <a href="./resume/李成业_AI产品经理_2027届_v11.pdf" target="_blank" style="display:inline-flex;align-items:center;gap:6px;padding:7px 14px;border-radius:8px;background:#fff;color:var(--ink2);border:1px solid var(--line);font-size:13px;font-weight:600;text-decoration:none">⬇ 简历 PDF</a>
    </div>
    <div class="stats">
      <div class="stat"><div class="n">18</div><div class="l">个可运行项目</div></div>
      <div class="stat"><div class="n">500+</div><div class="l">项自动化单测</div></div>
      <div class="stat"><div class="n">98.04%</div><div class="l">合同审查离线 F1</div></div>
      <div class="stat"><div class="n">91.2%</div><div class="l">引证判定 holdout</div></div>
      <div class="stat"><div class="n">0.836</div><div class="l">标注一致性 Kappa</div></div>
    </div>
  </div>
</header>

<section>
  <div class="wrap">
    <div class="sec-hd"><span class="sec-num">01</span><h2>能力对照</h2></div>
    <p class="sec-sub">把 22 个 AI 岗位 JD 归纳成 6 类能力，逐条对应到能被验证的作品，不写空话。</p>
    <div class="caps">
      <div class="cap"><div class="idx">01</div>
        <div class="name">用过主流 AI 工具<small>ChatGPT / Claude / Cursor / Codex / DeepSeek</small></div>
        <div class="proof"><b>300+ 次</b>协作会话</div></div>
      <div class="cap"><div class="idx">02</div>
        <div class="name">Vibe Coding 做出能演示的东西<small>13 个可在线打开的 Web 应用</small></div>
        <div class="proof"><b>13 个</b>在线可玩</div></div>
      <div class="cap"><div class="idx">03</div>
        <div class="name">Prompt 工程 + 效果评测<small>评测集 / Holdout / Kappa / 置信区间</small></div>
        <div class="proof"><b>最强项</b> · 4 个项目</div></div>
      <div class="cap"><div class="idx">04</div>
        <div class="name">Agent / RAG / Skill 编排<small>Skill 契约、DAG、多专员协作</small></div>
        <div class="proof"><b>3 个项目</b>覆盖</div></div>
      <div class="cap"><div class="idx">05</div>
        <div class="name">把策略算成账<small>帕累托网格搜索 / 净 GMV / A/B 显著性</small></div>
        <div class="proof"><b>+52 万/天</b>净收益</div></div>
      <div class="cap"><div class="idx">06</div>
        <div class="name">内容与短剧的数据化<small>逐秒留存预测 / 分镜导出</small></div>
        <div class="proof"><b>ρ 0.828</b>排序相关</div></div>
    </div>
  </div>
</section>

<section id="projects">
  <div class="wrap">
    <div class="sec-hd"><span class="sec-num">02</span><h2>核心项目</h2></div>
    <p class="sec-sub">按「能被追问几轮」排序。每个都能从指标一路问到实现细节，不会被问穿。</p>
"""

TAIL = """  </div>
</section>

<section>
  <div class="wrap">
    <div class="sec-hd"><span class="sec-num">03</span><h2>支撑项目</h2></div>
    <p class="sec-sub">做核心项目时依赖的内核，工作量真实但产品形态不强。</p>
    {support}
  </div>
</section>

<section>
  <div class="wrap">
    <div class="sec-hd"><span class="sec-num">04</span><h2>其他实践</h2></div>
    <p class="sec-sub">早期版本与方法迁移实验。保留是为了说明「同一套方法能跨域用」，不作为主打。</p>
    <div class="other-list">
      {others}
    </div>
  </div>
</section>

<footer>
  <div class="wrap">
    <div class="contact">
      <div><span>姓名</span>李成业</div>
      <div><span>学历</span>北京农学院 · 法学本科（2027 届）</div>
      <div><span>电话</span>19103999136</div>
      <div><span>邮箱</span>2910428628@qq.com</div>
      <div><span>GitHub</span><a href="https://github.com/yeyocy" target="_blank">github.com/yeyocy</a></div>
    </div>
    <p class="fineprint">
      所有数字均可用仓库中的命令复现；数据集与判定口径在各自 README 里写清。
      项目为个人独立完成，用于展示工程与评测能力，不构成法律意见。
    </p>
  </div>
</footer>
</body>
</html>
"""


def main():
    support_html = []
    for num, title, desc, meta, link in D.SUPPORT:
        support_html.append(f"""    <div class="support">
      <div class="h"><span class="n">{num}</span><span class="t">{title}</span></div>
      <p>{desc}</p>
      <div class="meta"><b>{meta}</b> · <a href="{link}" target="_blank">源码</a></div>
    </div>""")

    other_html = []
    for num, title, desc, meta in D.OTHERS:
        other_html.append(f"""      <div class="other">
        <div class="n">{num}</div><div class="t">{title}</div>
        <div class="d">{desc}</div><div class="q">{meta}</div>
      </div>""")

    html = (HEAD + D.render_flagship()
            + "".join(D.render_core(p) for p in D.CORE)
            + TAIL.replace("{support}", "\n".join(support_html))
                  .replace("{others}", "\n".join(other_html)))
    OUT.write_text(html, encoding="utf-8")
    print(f"wrote {OUT}  ({OUT.stat().st_size:,} bytes)")
    print(f"核心卡片 {1 + len(D.CORE)} 个｜支撑 {len(D.SUPPORT)}｜其他 {len(D.OTHERS)}")


if __name__ == "__main__":
    main()
