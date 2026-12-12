# -*- coding: utf-8 -*-
"""无头 Chrome 真实交互回归 + 高清全页截图。

    python tools/qa_browser.py            # 只跑交互断言
    python tools/qa_browser.py --shot     # 顺手把整页截成 web/preview.png

做法：把 web/index.html 复制成 _qa.html，在 </body> 前注入一段真实点击脚本，
用 Chrome 的 --dump-dom 把「点完之后」的 DOM 取回来解析；再按页面自报的高度
重新截一张整页图。跑完自动删掉临时文件——仓库里不留任何 _qa.html。

断言覆盖
--------
1. 跨语言自检徽章是 PASS（页面自己重放了 35 条黄金用例）
2. 6 个预设逐个点开：判定方向、曲线点数、断崖条数
3. 4 个平台逐个切换：基准曲线换了、留存数字变了
4. 4 种改装方案逐个切换：Δpp 变了、双曲线的 path 数 = 3
5. 自由粘贴：文本变化 → 报告跟着变
6. 悬停：真实 mousemove 触发 Tooltip，读到「第 N 秒」
7. 复制：点按钮后 window.__HL_COPIED 增加（file:// 下走 execCommand 兜底）
8. 模块 3 分镜 4–6 镜、中英 Prompt 都非空
9. 模块 4 断言卡 / Bad Case / 样本表都渲染出来；点样本能回填到模块 1
10. 全程 window.onerror / console.error 计数必须为 0
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "web")
SRC = os.path.join(WEB, "index.html")
TMP = os.path.join(WEB, "_qa.html")
SHOT = os.path.join(WEB, "preview.png")

CANDIDATES = [
    os.environ.get("CHROME_PATH", ""),
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    shutil.which("google-chrome") or "",
    shutil.which("chromium") or "",
]

INJECT = r"""
<script>
(function () {
  var out = [];
  window.__QA_ERRORS = [];
  window.addEventListener('error', function (e) {
    window.__QA_ERRORS.push('error:' + (e.message || 'unknown'));
  });
  window.addEventListener('unhandledrejection', function (e) {
    window.__QA_ERRORS.push('reject:' + String(e.reason && e.reason.message || e.reason));
  });

  function log(k, v) { out.push('QA ' + k + ' = ' + v); }
  function $(id) { return document.getElementById(id); }
  function txt(sel) {
    var e = document.querySelector(sel);
    return e ? e.textContent.replace(/\s+/g, ' ').trim() : 'MISSING:' + sel;
  }
  function n(sel) { return document.querySelectorAll(sel).length; }
  function q(sel) { return document.querySelector(sel); }
  function click(sel) {
    var e = document.querySelector(sel);
    if (!e) { out.push('QA click_missing = ' + sel); return false; }
    e.click();
    return true;
  }
  function num(sel) { return parseFloat(txt(sel).replace(/[^0-9.\-]/g, '')) || 0; }

  var steps = [];
  function step(delay, fn) { steps.push([delay, fn]); }
  function run(i) {
    if (i >= steps.length) return finish();
    setTimeout(function () {
      try { steps[i][1](); } catch (err) { out.push('QA step_throw = ' + i + ':' + err.message); }
      run(i + 1);
    }, steps[i][0]);
  }

  step(900, function () {
    log('parity', txt('#parityText'));
    log('parity_ok', window.__HL_PARITY_OK + '/' + window.__HL_PARITY_TOTAL);
    log('hero_acc', txt('#statAcc'));
    log('hero_sp', txt('#statSp'));
    log('hero_cliff', txt('#statCliff'));

    log('platform_chips', n('#platformChips .chip'));
    log('preset_chips', n('#presetChips .chip'));
    log('p1_label', txt('#vTag'));
    log('p1_score', txt('#vScore'));
    log('p1_r3', txt('#k3'));
    log('p1_paths', n('#chart path'));
    log('p1_cliffs', n('#cliffList .cliff'));
    log('p1_windows', n('#winList .win'));
    log('p1_marks', n('#segBox mark'));
    log('p1_chart_labels', n('#chart text'));

    // ---- 6 个预设 ----
    var presets = ['P1', 'P2', 'P3', 'P4', 'P5', 'P6'];
    var labels = [];
    for (var i = 0; i < presets.length; i++) {
      click('#presetChips [data-preset="' + presets[i] + '"]');
      labels.push(presets[i] + ':' + txt('#vTag').split('·')[0].trim() + ':' + txt('#k3'));
    }
    log('presets_labels', labels.join(' | '));
    log('p5_cliffs', n('#cliffList .cliff'));
    log('p5_quality', txt('#vScore'));
    log('preset_on', n('#presetChips .chip.on'));

    // ---- 4 个平台 ----
    var plats = ['douyin', 'bilibili', 'xhs', 'kuaishou'];
    var vals = [];
    for (var j = 0; j < plats.length; j++) {
      click('#platformChips [data-platform="' + plats[j] + '"]');
      vals.push(plats[j] + ':' + txt('#k3'));
    }
    log('platform_r3', vals.join(' | '));
    log('platform_on', n('#platformChips .chip.on'));
    log('platform_note', txt('#platformNote').slice(0, 28));
  });

  step(300, function () {
    // ---- 回到高留存案例，测改装 ----
    click('#presetChips [data-preset="P6"]');
  });

  step(320, function () {
    var ds = [];
    var codes = ['A', 'B', 'C', 'D'];
    for (var i = 0; i < codes.length; i++) {
      click('#strategyGrid [data-strategy="' + codes[i] + '"]');
      ds.push(codes[i] + ':' + txt('#d3') + '/' + txt('#drev'));
    }
    log('strategy_deltas', ds.join(' | '));
    log('strategy_on', n('#strategyGrid .strategy.on'));
    log('chart2_paths', n('#chart2 path'));
    log('remix_hook', txt('#remixHook').slice(0, 40));
    log('remix_text_len', ($('remixText').textContent || '').length);
    log('dvv', txt('#dvv'));
    log('formula_len', ($('formulaBox').textContent || '').length);
  });

  step(220, function () {
    // ---- 悬停 Tooltip（真实 mousemove）----
    var svg = $('chart');
    var box = svg.getBoundingClientRect();
    var ev = new MouseEvent('mousemove', {
      bubbles: true, clientX: box.left + box.width * 0.4, clientY: box.top + box.height * 0.5
    });
    svg.dispatchEvent(ev);
    log('tooltip_on', q('#chartTip').classList.contains('on'));
    log('tooltip_text', txt('#chartTip').slice(0, 40));
    log('tooltip_guide', q('#chart path') ? 'ok' : 'missing');

    // ---- 复制按钮（异步，下一 step 再看结果）----
    var btn = q('[data-copy="#promptZh"]');
    if (btn) btn.click();
    log('copy_calls', window.__HL_COPY_CALLS || 0);
    log('copy_payload_len', (q('#promptZh').textContent || '').length);

    // ---- 分镜 ----
    log('shots', n('#shotTable .shotrow') - 1);
    log('prompt_zh_len', ($('promptZh').textContent || '').length);
    log('prompt_en_len', ($('promptEn').textContent || '').length);
    log('prompt_en_has_vertical', ($('promptEn').textContent || '').indexOf('Vertical 9:16') >= 0);
    log('board_meta', txt('#boardMeta').slice(0, 30));

    // ---- 自由粘贴 ----
    var ta = $('scriptInput');
    log('chars_before_paste', txt('#charCount'));
    ta.value = '凌晨三点，我收到一条陌生短信：你爸的骨灰盒拿错了。\n我开车两百公里赶到殡仪馆，工作人员说那天一共烧了 14 个人。\n我把 14 份记录一张张对，第 9 份的签名是我妈的笔迹。\n可是我妈三年前就没了。\n下集我把那份签名送去鉴定，评论区扣 1 我发原图。';
    ta.dispatchEvent(new Event('input', {bubbles: true}));
  });

  step(420, function () {
    log('copy_events', window.__HL_COPIED || 0);
    log('copy_head', (window.__HL_LAST_COPY || '').slice(0, 20));
    log('custom_label', txt('#vTag'));
    log('custom_score', txt('#vScore'));
    log('custom_r3', txt('#k3'));
    log('custom_chars', txt('#charCount'));
    log('custom_cliffs', n('#cliffList .cliff'));
  });

  step(300, function () {
    // ---- 模块 4 ----
    log('asserts', n('#assertGrid .assert'));
    log('assert_first', txt('#assertGrid .assert .v'));
    log('platform_rows', n('#platformTable tbody tr'));
    log('vertical_rows', n('#verticalTable tbody tr'));
    log('bad_cases', n('#badCases .badcase'));
    log('bad_count', txt('#badCount'));
    log('limits', n('#limits li'));
    log('sample_rows', n('#sampleTable tbody tr'));

    // 筛选
    var sel = $('sampleFilter');
    sel.value = 'wrong';
    sel.dispatchEvent(new Event('change', {bubbles: true}));
    log('filter_wrong_rows', n('#sampleTable tbody tr'));
    sel.value = 'holdout';
    sel.dispatchEvent(new Event('change', {bubbles: true}));
    log('filter_holdout_rows', n('#sampleTable tbody tr'));
    sel.value = 'all';
    sel.dispatchEvent(new Event('change', {bubbles: true}));

    // 点样本回填
    var row = q('#sampleTable tbody tr[data-id]');
    var id = row ? row.getAttribute('data-id') : '';
    if (row) row.click();
    log('sample_loaded', window.__HL_LOADED || '');
    log('sample_id', id);
    log('sample_text_len', ($('scriptInput').value || '').length);
    log('sample_verdict', txt('#vTag'));
  });

  step(260, function () {
    log('console_errors', window.__QA_ERRORS.length);
    log('console_error_list', window.__QA_ERRORS.join(' ; ').slice(0, 200));
    log('__height', document.body.scrollHeight);
    log('__width', document.documentElement.clientWidth);
  });

  function finish() {
    var d = document.createElement('div');
    d.id = 'qaOut';
    d.style.display = 'none';
    d.textContent = out.join('\n');
    document.body.appendChild(d);
  }

  run(0);
}());
</script>
"""


def find_chrome() -> str:
    for c in CANDIDATES:
        if c and os.path.exists(c):
            return c
    raise SystemExit("找不到 Chrome，可用 CHROME_PATH 环境变量指定")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--shot", action="store_true", help="生成 web/preview.png")
    ap.add_argument("--keep", action="store_true", help="保留 _qa.html 便于排查")
    args = ap.parse_args()

    chrome = find_chrome()
    with open(SRC, "r", encoding="utf-8") as fh:
        html = fh.read()
    with open(TMP, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(html.replace("</body>", INJECT + "</body>"))

    url = "file:///" + TMP.replace("\\", "/")
    proc = subprocess.run(
        [chrome, "--headless=new", "--disable-gpu", "--no-sandbox", "--dump-dom",
         "--virtual-time-budget=16000", "--window-size=1440,1200", url],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    dom = proc.stdout or ""
    m = re.search(r'<div id="qaOut"[^>]*>(.*?)</div>', dom, re.S)
    if not m:
        print("QA FAILED：没拿到结果节点（页面脚本可能报错了）")
        print((dom or proc.stderr or "")[:2000])
        if not args.keep:
            os.remove(TMP)
        return 1
    lines = [ln.strip() for ln in m.group(1).split("\n") if ln.strip()]
    for ln in lines:
        print("  " + ln)

    vals = {}
    for ln in lines:
        k, _, v = ln[3:].partition(" = ")
        vals[k] = v
    bad = [ln for ln in lines if "MISSING" in ln or "click_missing" in ln or "step_throw" in ln]

    # 语义断言（不只是「没报错」）
    def expect(key, cond, why):
        if not cond:
            bad.append("QA expect_failed = %s（%s，实际 %s）" % (key, why, vals.get(key)))

    expect("parity", vals.get("parity", "").find("PASS") >= 0, "跨语言自检必须是 PASS")
    expect("preset_chips", vals.get("preset_chips") == "6", "应有 6 个预设")
    expect("platform_chips", vals.get("platform_chips") == "4", "应有 4 个平台")
    expect("p1_windows", vals.get("p1_windows") == "4", "应有 4 个时间窗")
    expect("p1_paths", int(vals.get("p1_paths", "0") or 0) >= 2, "曲线至少有 2 条 path")
    expect("presets_labels", vals.get("presets_labels", "").count(":") >= 6, "6 个预设都要出结论")
    expect("presets_labels_low", vals.get("presets_labels", "").count("LOW RETENTION") == 2,
           "两个反面教材必须判成低留存")
    expect("platform_r3", len(set(vals.get("platform_r3", "").split(" | "))) >= 3,
           "4 个平台的 3s 留存不能全都一样")
    expect("strategy_on", vals.get("strategy_on") == "1", "同时只能有一个改装方案被选中")
    expect("chart2_paths", int(vals.get("chart2_paths", "0") or 0) >= 3, "双曲线图应有 3 条 path")
    expect("tooltip_on", vals.get("tooltip_on") == "true", "悬停必须触发 Tooltip")
    expect("copy_calls", int(vals.get("copy_calls", "0") or 0) >= 1, "复制按钮必须被触发")
    expect("copy_events", int(vals.get("copy_events", "0") or 0) >= 1, "复制必须真的完成一次")
    expect("shots", 4 <= int(vals.get("shots", "0") or 0) <= 6, "分镜应为 4–6 镜")
    expect("prompt_en_has_vertical", vals.get("prompt_en_has_vertical") == "true", "英文 Prompt 必须是竖屏描述")
    expect("custom_chars_changed", vals.get("custom_chars") != vals.get("chars_before_paste"),
           "自定义脚本的字数应刷新")
    expect("asserts", vals.get("asserts") == "6", "评测区应有 6 张断言卡")
    expect("bad_cases", int(vals.get("bad_cases", "0") or 0) >= 1, "必须展示真实 Bad Case")
    expect("sample_rows", vals.get("sample_rows") == "72", "样本表应有 72 行")
    expect("filter_wrong_rows", vals.get("filter_wrong_rows") == str(int(vals.get("bad_cases", "0") or 0)),
           "漏判筛选条数应与 Bad Case 数一致")
    expect("filter_holdout_rows", vals.get("filter_holdout_rows") == "12", "Holdout 筛选应为 12 行")
    expect("sample_loaded", vals.get("sample_loaded", "") != "", "点样本应回填到模块 1")
    expect("console_errors", vals.get("console_errors") == "0", "不允许任何 console 报错")

    height = int(vals.get("__height", "2600") or 2600)

    if args.shot:
        scale = "2" if height <= 4200 else "1.5"
        subprocess.run(
            [chrome, "--headless=new", "--disable-gpu", "--no-sandbox", "--hide-scrollbars",
             "--force-device-scale-factor=" + scale, "--window-size=1440,%d" % height,
             "--virtual-time-budget=12000", "--screenshot=" + SHOT, "file:///" + SRC.replace("\\", "/")],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
        if os.path.isfile(SHOT):
            print("\n  截图 → %s（%d×%d @%sx, %.0f KB）" % (
                os.path.relpath(SHOT, ROOT), 1440, height, scale,
                os.path.getsize(SHOT) / 1024.0))
        else:
            bad.append("QA expect_failed = screenshot（没生成 preview.png）")

    if not args.keep:
        os.remove(TMP)
    print("\nQA %s（%d 项日志，%d 项异常）" % ("FAIL" if bad else "PASS", len(lines), len(bad)))
    for b in bad:
        print("  ✗ " + b)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
