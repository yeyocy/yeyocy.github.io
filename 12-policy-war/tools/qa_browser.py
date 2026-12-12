# -*- coding: utf-8 -*-
"""一次性 QA 夹具：把 index.html 复制成 _qa.html 并在末尾注入交互脚本，
用无头 Chrome 的 --dump-dom 把「点按钮 / 拖滑块」之后的真实 DOM 取回来核对。

用法：python tools/qa_browser.py     （跑完自动删除 _qa.html）
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "web")
SRC = os.path.join(WEB, "index.html")
TMP = os.path.join(WEB, "_qa.html")

CANDIDATES = [
    os.environ.get("CHROME_PATH", ""),
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    shutil.which("google-chrome") or "",
    shutil.which("chromium") or "",
]


def find_chrome() -> str:
    for c in CANDIDATES:
        if c and os.path.exists(c):
            return c
    raise SystemExit("找不到 Chrome，可用 CHROME_PATH 环境变量指定")

INJECT = """
<script>
(function(){
  var out = [];
  function kpi(){ return document.querySelectorAll('#kpis .kpi')[0].querySelector('.v').textContent.trim(); }
  function fp(){ return document.querySelectorAll('#kpis .kpi')[1].querySelector('.v').textContent.trim(); }
  function net(){ return document.querySelectorAll('#kpis .kpi')[3].querySelector('.v').textContent.trim(); }
  function mode(){ var b=document.querySelector('#segMode button.on'); return b?b.textContent.trim():'?'; }
  function vars(){ return document.querySelectorAll('#rtList .varrow').length; }
  function rows(){ return document.querySelectorAll('#caseList .drow').length; }
  function log(k,v){ out.push('QA ' + k + ' = ' + v); }

  setTimeout(function(){
    try{
      log('init_recall', kpi());
      log('init_fp', fp());
      log('init_net', net());
      log('init_mode', mode());
      log('init_variants', vars());
      log('init_caserows', rows());

      // 1) 拖阈值到 0.95
      var s = document.getElementById('sldTh');
      s.value = 95; s.dispatchEvent(new Event('input', {bubbles:true}));
      log('after_th95_recall', kpi());
      log('after_th95_fp', fp());
      log('latency', document.getElementById('latVal').textContent.trim());

      // 2) 切严打模式
      var hard = document.querySelector('#segMode button[data-m="hard"]');
      hard.click();
      log('after_hard_mode', mode());
      log('after_hard_fp', fp());

      // 3) 恢复默认
      document.getElementById('btnReset').click();
      log('after_reset_recall', kpi());

      // 4) 一键应用帕累托最优
      document.getElementById('btnApplyBest').click();
      log('after_best_mode', mode());
      log('after_best_net', net());

      // 5) 红队重新生成
      document.getElementById('rtInput').value = '国家级认证除螨喷雾，一次根除全屋螨虫，私聊发链接';
      document.getElementById('rtRun').click();
      log('rt_variants', vars());
      log('rt_summary', document.getElementById('rtSummary').textContent.trim());
      log('rt_detail_has_score', /风险分\\s*0\\.\\d+/.test(document.getElementById('rtDetail').textContent));

      // 6) Bad Case 切到「灰区送审」
      var tab = document.querySelector('#caseTabs [data-tab="review"]');
      tab.click();
      log('review_rows', rows());
      log('case_panel_len', document.getElementById('casePanel').textContent.length);

      // 7) 数据集筛选 + 搜索
      var chips = document.querySelectorAll('#dsFilters .chip');
      log('ds_total', document.querySelectorAll('#dsBody tr').length);
      var search = document.getElementById('dsSearch');
      search.value = 'N43'; search.dispatchEvent(new Event('input', {bubbles:true}));
      log('ds_search_rows', document.querySelectorAll('#dsBody tr').length);

      // 8) 评审报告
      document.querySelector('.nav-links a[href^="javascript"]').click();
      var body = document.getElementById('reportBody').textContent;
      log('report_open', document.getElementById('reportMask').classList.contains('on'));
      log('report_len', body.length);
      log('report_has_sections', /一、当前策略/.test(body) && /四、Bad Case/.test(body) && /五、下一步动作/.test(body));
      document.getElementById('reportClose').click();
      log('report_closed', !document.getElementById('reportMask').classList.contains('on'));
    }catch(e){ out.push('QA ERROR ' + e.message); }

    var d = document.createElement('div');
    d.id = 'qaOut';
    d.textContent = out.join('\\n');
    document.body.appendChild(d);
  }, 1200);
}());
</script>
"""


def main() -> int:
    with open(SRC, "r", encoding="utf-8") as fh:
        html = fh.read()
    with open(TMP, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(html.replace("</body>", INJECT + "</body>"))

    proc = subprocess.run(
        [find_chrome(), "--headless=new", "--disable-gpu", "--no-sandbox", "--dump-dom",
         "--virtual-time-budget=9000", "--window-size=1440,1200", "file:///" + TMP.replace("\\", "/")],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)

    os.remove(TMP)
    dom = proc.stdout or ""
    m = re.search(r'<div id="qaOut">(.*?)</div>', dom, re.S)
    if not m:
        print("QA FAILED：没有拿到结果节点")
        print(dom[:1200])
        return 1
    lines = [ln for ln in m.group(1).split("\n") if ln.strip()]
    for ln in lines:
        print("  " + ln.strip())
    errs = [ln for ln in lines if "ERROR" in ln]
    print("\nQA %s（%d 项）" % ("FAIL" if errs else "PASS", len(lines)))
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
