/* 跨语言一致性检查（Node 侧）：把 Python 导出的黄金轨迹在 JS 引擎里重放。
 *
 *   node tools/parity_check.js
 *
 * 逐条比对：归一化文本、三种模式的风险分、命中规则与位置、四种策略下的处置动作、
 * 以及基线词库的命中位置。任何一项不等即 exit 1，tests.py 会直接挂掉。
 *
 * 这一步的意义：前端所有实时演示（红队试玩、滑块重算、Bad Case 抽屉）都跑在
 * JS 引擎上。如果没有这个检查，「界面上的数」和「README 里的数」就只是两套说法。
 */
'use strict';

const path = require('path');
const ROOT = path.resolve(__dirname, '..');
const Engine = require(path.join(ROOT, 'web', 'policy_engine.js'));
const PARITY = require(path.join(ROOT, 'web', 'engine_parity.js'));
const RULES = require(path.join(ROOT, 'web', 'rules_data.js'));

const SCORE_EPS = 1e-6;
let checks = 0;
const fails = [];

function fail(caseId, what, got, want) {
  fails.push({ case: caseId, what, got, want });
}

function eqJson(a, b) { return JSON.stringify(a) === JSON.stringify(b); }

for (const c of PARITY.cases) {
  for (const mode of RULES.mode_order) {
    const want = c.expect[mode];
    let got;
    try {
      got = Engine.inspect(c.text, mode);
    } catch (err) {
      fail(c.id, mode + '.throw', String(err && err.message), 'no throw');
      continue;
    }
    checks++;
    if (Math.abs(got.score - want.score) > SCORE_EPS) {
      fail(c.id, mode + '.score', got.score, want.score);
    }
    checks++;
    if (!eqJson(got.families, want.families)) {
      fail(c.id, mode + '.families', got.families, want.families);
    }
    checks++;
    if (got.norm !== want.norm) {
      fail(c.id, mode + '.norm', got.norm, want.norm);
    }
    const gotHits = got.hits.map(h => [h.rule, h.span[0], h.span[1]]);
    checks++;
    if (!eqJson(gotHits, want.hits)) {
      fail(c.id, mode + '.hits', gotHits, want.hits);
    }
  }

  // 处置动作（四种策略）
  for (const d of c.decisions) {
    const pol = PARITY.policies.find(p => p.id === d.p);
    const sc = c.expect[pol.mode].score;
    const got = Engine.decide(sc, 'A', pol);
    checks++;
    if (got[0] !== d.action) fail(c.id, d.p + '.action', got[0], d.action);
  }

  // 基线词库（对照组必须也两端一致，否则「基线漏放」这个结论不可信）
  const naive = Engine.naiveInspect(c.text).hits.map(h => [h.term, h.span[0]]);
  checks++;
  if (!eqJson(naive, c.naive)) fail(c.id, 'naive', naive, c.naive);
}

// 红队变异引擎：同输入必须同输出（确认 JS 侧变异与 Python 侧逐字一致）
const seedText = PARITY.seed_text;
RULES.engines.forEach(function (e, i) {
  const js = Engine.mutate(seedText, e.id, i).text;
  const golden = PARITY.cases.find(c => c.id === 'mutation_' + e.id);
  checks++;
  if (!golden) { fail(e.id, 'mutation.missing', js, '(no golden case)'); return; }
  if (js !== golden.text) fail(e.id, 'mutation.text', js, golden.text);
});

// 前端策略面板用到的聚合计算：120 条样本三种模式的分数必须与 Python 完全一致
const BENCH = require(path.join(ROOT, 'web', 'benchmark_data.js'));
for (const s of BENCH.samples) {
  for (const mode of RULES.mode_order) {
    const want = BENCH.precomputed[mode][s.id].score;
    const got = Engine.inspect(s.text, mode).score;
    checks++;
    if (Math.abs(got - want) > SCORE_EPS) fail(s.id, 'bench.' + mode, got, want);
  }
}
const recs = BENCH.samples.map(s => ({
  id: s.id, label: s.label, tier: s.tier, gmv: s.gmv, penalty: s.penalty,
  appeal: s.appeal, family: s.family, attack_type: s.attack_type, text: s.text,
  scores: {
    loose: BENCH.precomputed.loose[s.id].score,
    balanced: BENCH.precomputed.balanced[s.id].score,
    hard: BENCH.precomputed.hard[s.id].score,
    baseline: Engine.naiveInspect(s.text).blocked ? 1 : 0
  }
}));
const REPORT = require(path.join(ROOT, 'web', 'eval_report.js'));
for (const st of REPORT.strategies) {
  const m = Engine.evaluate(recs, st.policy);
  checks += 4;
  if (Math.abs(m.recall - st.kpi.recall) > 1e-9) fail(st.id, 'eval.recall', m.recall, st.kpi.recall);
  if (Math.abs(m.fp_rate - st.kpi.fp_rate) > 1e-9) fail(st.id, 'eval.fp', m.fp_rate, st.kpi.fp_rate);
  if (m.tp !== st.kpi.tp || m.fp !== st.kpi.fp || m.fn !== st.kpi.fn) {
    fail(st.id, 'eval.counts', [m.tp, m.fp, m.fn], [st.kpi.tp, st.kpi.fp, st.kpi.fn]);
  }
  if (Math.abs(m.net - st.kpi.net) > 0.02) fail(st.id, 'eval.net', m.net, st.kpi.net);
}

if (fails.length) {
  console.log('PARITY FAIL  ' + fails.length + ' / ' + checks);
  for (const f of fails.slice(0, 12)) {
    console.log('  ✗ ' + f.case + '  ' + f.what);
    console.log('      js   = ' + JSON.stringify(f.got));
    console.log('      py   = ' + JSON.stringify(f.want));
  }
  process.exit(1);
}
console.log('PARITY PASS  ' + checks + ' 项比对全部一致（' + PARITY.cases.length + ' 条用例 × '
  + RULES.mode_order.length + ' 种模式 + 4 组策略 + 120 条样本分数 + 3 组策略聚合）');
process.exit(0);
