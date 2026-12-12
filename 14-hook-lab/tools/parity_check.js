/* 跨语言一致性检查（Node 侧）：把 Python 算出来的黄金轨迹在 JS 引擎里重放。
 *
 *   node tools/parity_check.js
 *   node tools/parity_check.js --verbose     # 打印每条用例的字段级差异
 *
 * 比对的是「页面上的数」和「报告里的数」是不是同一份：
 *   1. 逐秒留存曲线 31 个点（千分比整数，逐位相同）
 *   2. 3s / 8s / 15s / 30s 留存、平均观看时长、有效播放率
 *   3. 有效 VV 与分账 / 商业收益（浮点按同序运算，逐位相同）
 *   4. 6 条负向 / 6 条正向命中的窗口与原文区间
 *   5. 4 个时间窗的倍率、权重、切片文本
 *   6. 4 种改装的钩子句、改写正文、Δpp / ΔVV / Δ收益
 *   7. 分镜的镜数、时间段、景别、中英双语 Prompt
 *
 * 为什么值得单独写一个 node 脚本：前端所有「实时出报告」都跑在 JS 上，
 * README 与 eval_report 里的数字跑在 Python 上。没有这一步，两边就只是两套说法。
 */

'use strict';

const path = require('path');
const ROOT = path.resolve(__dirname, '..');
const RULES = require(path.join(ROOT, 'web', 'rules_data.js'));
const ENGINE = require(path.join(ROOT, 'web', 'hook_engine.js'));
const PARITY = require(path.join(ROOT, 'web', 'engine_parity.js'));

const verbose = process.argv.indexOf('--verbose') >= 0;
let checks = 0;
const fails = [];

function eq(a, b) { return JSON.stringify(a) === JSON.stringify(b); }

function cmp(caseId, what, got, want) {
  checks++;
  if (!eq(got, want)) fails.push({ case: caseId, what: what, got: got, want: want });
}

// ---------------------------------------------------------------- 逐条重放
for (let i = 0; i < PARITY.cases.length; i++) {
  const c = PARITY.cases[i];
  const g = PARITY.golden[i];
  if (!g || g.id !== c.id) { fails.push({ case: c.id, what: 'golden.order', got: g && g.id, want: c.id }); continue; }
  const w = g.expect;

  let r;
  try { r = ENGINE.analyze(c.text, c.platform); }
  catch (err) { fails.push({ case: c.id, what: 'analyze.throw', got: String(err && err.message), want: 'no throw' }); continue; }

  cmp(c.id, 'label', r.scores.label, w.label);
  cmp(c.id, 'quality', r.scores.quality, w.quality);
  cmp(c.id, 'hook', r.scores.hook, w.hook);
  cmp(c.id, 'idx', r.scores.retention_index, w.idx);
  cmp(c.id, 'pen', r.scores.pen_total, w.pen);
  cmp(c.id, 'bo', r.scores.bo_total, w.bo);
  cmp(c.id, 'net', r.scores.net, w.net);
  cmp(c.id, 'retention_pm', r.retention_pm, w.retention_pm);
  cmp(c.id, 'baseline_pm', r.baseline_pm, w.baseline_pm);
  cmp(c.id, 'r3', r.retention_pm[3], w.metrics.r3);
  cmp(c.id, 'r8', r.retention_pm[8], w.metrics.r8);
  cmp(c.id, 'r15', r.retention_pm[15], w.metrics.r15);
  cmp(c.id, 'r30', r.retention_pm[30], w.metrics.r30);
  cmp(c.id, 'sum_pm', r.metrics.sum_pm, w.metrics.sum_pm);
  cmp(c.id, 'avg_watch', r.metrics.avg_watch_sec, w.metrics.avg_watch_sec);
  cmp(c.id, 'eff_vv_rate', r.metrics.eff_vv_rate, w.metrics.eff_vv_rate);
  cmp(c.id, 'eff_vv', r.revenue.eff_vv, w.revenue.eff_vv);
  cmp(c.id, 'rev', r.revenue.rev, w.revenue.rev);
  cmp(c.id, 'ad_rev', r.revenue.ad_rev, w.revenue.ad_rev);
  cmp(c.id, 'negatives', r.negatives.map(h => ({ code: h.code, window: h.window, spans: h.spans })), w.negatives);
  cmp(c.id, 'positives', r.positives.map(h => ({ code: h.code, window: h.window, spans: h.spans })), w.positives);
  cmp(c.id, 'cliffs', r.cliffs.map(c2 => ({ t: c2.t, code: c2.code, drop_pm: c2.drop_pm })), w.cliffs);
  cmp(c.id, 'windows', r.windows.map(x => ({
    key: x.key, mult: x.mult, pen: x.pen, bo: x.bo,
    abs_start: x.abs_start, abs_end: x.abs_end, text: x.text, cliff_extra: x.cliff_extra
  })), w.windows);
  cmp(c.id, 'marks', r.marks.length, w.marks);
  cmp(c.id, 'segments', r.segments.map(s => [s.s, s.e, s.chars, s.dur_cs, s.window]), w.segments);
  cmp(c.id, 'summary', r.summary, w.summary);

  // ---- 改装 ----
  let rx;
  try { rx = ENGINE.remixAll(c.text, c.platform); }
  catch (err) { fails.push({ case: c.id, what: 'remix.throw', got: String(err && err.message), want: 'no throw' }); continue; }
  cmp(c.id, 'remix.best', rx.best, w.remix.best);
  cmp(c.id, 'remix.variants', rx.variants.map(v => ({
    code: v.code, hook: v.hook, text: v.text,
    d3: v.gains.d3_pp, d15: v.gains.d15_pp, d30: v.gains.d30_pp,
    d_eff_vv: v.gains.d_eff_vv, d_rev: v.gains.d_rev,
    after_retention: v.after.retention_pm, after_label: v.after.label
  })), w.remix.variants);

  // ---- 分镜 ----
  let sb;
  try { sb = ENGINE.storyboard(c.text, c.platform); }
  catch (err) { fails.push({ case: c.id, what: 'storyboard.throw', got: String(err && err.message), want: 'no throw' }); continue; }
  cmp(c.id, 'storyboard.n', sb.n, w.storyboard.n);
  cmp(c.id, 'storyboard.shots', sb.shots.map(s => ({
    idx: s.idx, t0: s.t0, t1: s.t1, dur: s.dur, size: s.size, camera: s.camera,
    subject: s.subject, line: s.line, prompt_zh: s.prompt_zh, prompt_en: s.prompt_en
  })), w.storyboard.shots);
  cmp(c.id, 'storyboard.prompt_zh', sb.prompt_zh, w.storyboard.prompt_zh);
  cmp(c.id, 'storyboard.prompt_en', sb.prompt_en, w.storyboard.prompt_en);
}

// ---------------------------------------------------------------- 词库同源
cmp('rules', 'negative_count', RULES.negatives.length, 6);
cmp('rules', 'positive_count', RULES.positives.length, 6);
cmp('rules', 'platform_count', RULES.platforms.length, 4);
cmp('rules', 'window_count', RULES.windows.length, 4);
cmp('rules', 'remix_count', RULES.remix.length, 4);
cmp('rules', 'curve_len', RULES.platforms.map(p => p.curve.length), [31, 31, 31, 31]);
cmp('rules', 'cut', RULES.config.score.high_cut, 62);

if (fails.length) {
  console.log('PARITY FAIL  ' + fails.length + ' 项不一致 / 共 ' + checks + ' 项比对');
  const show = verbose ? fails : fails.slice(0, 20);
  for (const f of show) {
    console.log('  ✗ ' + f.case + '  ' + f.what);
    const gs = JSON.stringify(f.got);
    const ws = JSON.stringify(f.want);
    console.log('      js = ' + (gs && gs.length > 400 ? gs.slice(0, 400) + '…' : gs));
    console.log('      py = ' + (ws && ws.length > 400 ? ws.slice(0, 400) + '…' : ws));
  }
  process.exit(1);
}

let shotTotal = 0;
PARITY.golden.forEach(g => { shotTotal += g.expect.storyboard.n; });
console.log('PARITY PASS  ' + checks + ' 项比对全部一致（' + PARITY.cases.length
  + ' 条用例 × 29 字段 + 词库结构 7 项；分镜共 ' + shotTotal + ' 镜）');
process.exit(0);
