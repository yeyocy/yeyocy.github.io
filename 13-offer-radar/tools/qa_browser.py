# -*- coding: utf-8 -*-
"""无头 Chrome 交互 QA + 高清截图。

    python tools/qa_browser.py            # 只跑交互断言
    python tools/qa_browser.py --shot     # 顺手把首屏截成 web/preview.png

做法：把 web/index.html 复制成 _qa.html，在 </body> 前注入一段真实点击脚本，
再用 Chrome 的 --dump-dom 把「点完之后」的 DOM 取回来解析。
跑完自动删掉临时文件——仓库里不留任何 _qa.html。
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
  function log(k, v) { out.push('QA ' + k + ' = ' + v); }
  function $(id) { return document.getElementById(id); }
  function visible(id) { return !$(id).classList.contains('hide'); }
  function text(sel) { var e = document.querySelector(sel); return e ? e.textContent.replace(/\s+/g, ' ').trim() : 'MISSING'; }
  function q(sel) { return document.querySelector(sel); }
  function qa(sel) { return document.querySelectorAll(sel); }

  function report() {
    log('parity', text('#parityBadge'));
    log('tab1_visible', visible('panel-1'));
    log('verdict', text('#jdReport .vtag'));
    log('score', text('#jdReport .vscore .n'));
    log('hits', qa('#jdReport .hit').length);
    log('marks', qa('#jdReport .srcbox mark').length);
    log('radar_polys', qa('#radar polygon').length);
    log('dim_bars', qa('#jdReport .dimbar').length);
    log('resume', text('#jdReport .pick .v'));
    log('openings', qa('#jdReport .open').length);
    log('positives', qa('#jdReport .tag.green').length);

    // 切成绿灯案例
    var green = q('#presetChips [data-preset="P1"]');
    green.click();
    log('green_verdict', text('#jdReport .vtag'));
    log('green_score', text('#jdReport .vscore .n'));
    // 黄灯案例
    q('#presetChips [data-preset="P3"]').click();
    log('amber_verdict', text('#jdReport .vtag'));
    log('amber_gates', qa('#jdReport .hit.gate').length);
    // 自定义输入（粘贴一段新的）
    var ta = $('jdInput');
    ta.value = '销售代表：无底薪，纯提成，日呼 200 通，单休，限男性。';
    ta.dispatchEvent(new Event('input', {bubbles: true}));
    setTimeout(function () {
      log('custom_verdict', text('#jdReport .vtag'));
      log('custom_hits', qa('#jdReport .hit').length);

      // Tab 2
      q('#tabs [data-tab="2"]').click();
      log('tab2_visible', visible('panel-2'));
      log('tab1_hidden', !visible('panel-1'));
      q('#smellChips [data-smell="0"]').click();
      log('smell_score', text('#smellScore'));
      log('smell_level', text('#smellLevel'));
      log('smell_hits', qa('#smellReport .hit').length);
      log('smell_parts', qa('#smellReport .gpart').length);
      log('smell_skeleton', text('#skeletonOut').slice(0, 8));
      log('smell_facts', qa('#smellReport .li.keep li').length);
      q('#smellChips [data-smell="4"]').click();
      log('human_score', text('#smellScore'));
      // 复读 JD 案例
      q('#smellChips [data-smell="3"]').click();
      log('echo_score', text('#smellScore'));
      log('echo_ratio_shown', text('#smellReport').indexOf('重合') > 0);

      // Tab 3
      q('#tabs [data-tab="3"]').click();
      log('tab3_visible', visible('panel-3'));
      log('kpis', qa('#funnelKpis .kpi').length);
      log('funnel_stages', qa('#funnelChart .fstage').length);
      log('funnel_read', text('#funnelKpis .kpi:nth-child(2) .v'));
      log('ab_cards', qa('#abGrid .ab').length);
      log('ab_sig', qa('#abGrid .v.sig').length);
      log('insights', qa('#insights .ins').length);
      var before = text('#abGrid .ab .abfoot');
      q('#stageChips [data-stage="interview"]').click();
      log('stage_changed', before !== text('#abGrid .ab .abfoot'));
      log('stage_on', qa('#stageChips .chip.on').length);

      // Tab 4
      q('#tabs [data-tab="4"]').click();
      log('tab4_visible', visible('panel-4'));
      log('campus_total', text('#campusCount'));
      log('campus_cards', qa('#campusList .job').length);
      q('#trackChips [data-track="C_央国企法务合规综合"]').click();
      log('campus_track', text('#campusCount'));
      q('#kwInput').value = '法务';
      q('#kwInput').dispatchEvent(new Event('input', {bubbles: true}));
      setTimeout(function () {
        log('campus_kw', text('#campusCount'));
        q('#campusReset').click();
        log('campus_reset', text('#campusCount'));
        // 一键送去体检
        var send = q('#campusList [data-send]');
        var role = send ? send.closest('.job').querySelector('.roles').textContent : '';
        send.click();
        log('sent_tab1', visible('panel-1'));
        log('sent_len', $('jdInput').value.length);
        log('sent_has_role', $('jdInput').value.indexOf('【岗位名称】') >= 0);
        log('sent_role', role.slice(0, 18));
        log('sent_verdict', text('#jdReport .vtag'));

        // 规则抽屉
        $('jdRules').click();
        log('drawer_open', $('drawer').classList.contains('on'));
        log('drawer_rules', qa('#drawerBody .rrow').length);
        $('drawerClose').click();
        log('drawer_closed', !$('drawer').classList.contains('on'));

        var d = document.createElement('div');
        d.id = 'qaOut';
        d.textContent = out.join('\n');
        document.body.appendChild(d);
      }, 320);
    }, 320);
  }

  setTimeout(report, 900);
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
    args = ap.parse_args()

    with open(SRC, "r", encoding="utf-8") as fh:
        html = fh.read()
    with open(TMP, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(html.replace("</body>", INJECT + "</body>"))

    chrome = find_chrome()
    url = "file:///" + TMP.replace("\\", "/")
    proc = subprocess.run(
        [chrome, "--headless=new", "--disable-gpu", "--no-sandbox", "--dump-dom",
         "--virtual-time-budget=12000", "--window-size=1440,1200", url],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=240)
    dom = proc.stdout or ""
    m = re.search(r'<div id="qaOut">(.*?)</div>', dom, re.S)
    if not m:
        print("QA FAILED：没拿到结果节点（页面脚本可能报错了）")
        print((dom or proc.stderr or "")[:1500])
        os.remove(TMP)
        return 1
    lines = [ln.strip() for ln in m.group(1).split("\n") if ln.strip()]
    for ln in lines:
        print("  " + ln)
    bad = [ln for ln in lines if "MISSING" in ln]

    if args.shot:
        shot_url = "file:///" + SRC.replace("\\", "/")
        subprocess.run(
            [chrome, "--headless=new", "--disable-gpu", "--no-sandbox", "--hide-scrollbars",
             "--force-device-scale-factor=2", "--window-size=1440,2450",
             "--virtual-time-budget=9000", "--screenshot=" + SHOT, shot_url],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=240)
        if os.path.isfile(SHOT):
            print("\n  截图 → %s (%.0f KB)" % (SHOT, os.path.getsize(SHOT) / 1024.0))

    os.remove(TMP)
    print("\nQA %s（%d 项，%d 项异常）" % ("FAIL" if bad else "PASS", len(lines), len(bad)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
