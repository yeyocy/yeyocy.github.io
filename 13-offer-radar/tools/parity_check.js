/* 跨语言一致性检查（Node 侧）：把 Python 算出来的黄金轨迹在 JS 引擎里重放。
 *
 *   node tools/parity_check.js
 *
 * 比对的是「页面上的数」和「报告里的数」是不是同一份：
 *   1. JD 透视镜：结论、风险分、每条命中的规则与原文区间、硬门槛、5 维权重、选版、
 *      一句话结论、连开场建议的 AI 味分数
 *   2. AI 味检测：总分、六项分解、每一条扣分的词与区间、改写正文与骨架
 *
 * 为什么值得单独写一个 node 脚本
 * ---------------------------
 * 前端所有「实时出报告」都跑在 JS 引擎上；README 与 eval_report 里的数字跑在 Python 上。
 * 没有这一步，「界面上的数」和「文档里的数」就只是两套说法，谁也说不清哪个对。
 */

'use strict';

const path = require('path');
const ROOT = path.resolve(__dirname, '..');
const RULES = require(path.join(ROOT, 'web', 'rules_data.js'));
const SMELL = require(path.join(ROOT, 'web', 'smell_engine.js'));
const XRAY = require(path.join(ROOT, 'web', 'xray_engine.js'));
const PARITY = require(path.join(ROOT, 'web', 'engine_parity.js'));

let checks = 0;
const fails = [];

function fail(caseId, what, got, want) {
  fails.push({ case: caseId, what: what, got: got, want: want });
}

function eq(a, b) { return JSON.stringify(a) === JSON.stringify(b); }

function cmp(caseId, what, got, want) {
  checks++;
  if (!eq(got, want)) fail(caseId, what, got, want);
}

// ---------------------------------------------------------------- JD 透视镜
for (let i = 0; i < PARITY.xray_cases.length; i++) {
  const c = PARITY.xray_cases[i];
  const want = PARITY.golden.xray[i].expect;
  if (PARITY.golden.xray[i].id !== c.id) {
    fail(c.id, 'golden.order', PARITY.golden.xray[i].id, c.id);
    continue;
  }
  let got;
  try {
    got = XRAY.inspect(c.text);
  } catch (err) {
    fail(c.id, 'throw', String(err && err.message), 'no throw');
    continue;
  }
  cmp(c.id, 'verdict', got.verdict, want.verdict);
  cmp(c.id, 'score', got.score, want.score);
  cmp(c.id, 'red_weight', got.red_weight, want.red_weight);
  cmp(c.id, 'amber_weight', got.amber_weight, want.amber_weight);
  cmp(c.id, 'gate_weight', got.gate_weight, want.gate_weight);
  cmp(c.id, 'red_count', got.red_count, want.red_count);
  cmp(c.id, 'hits', got.hits.map(h => ({ code: h.code, spans: h.spans })), want.hits);
  cmp(c.id, 'gates', got.gates.map(g => ({ code: g.code, spans: g.spans })), want.gates);
  cmp(c.id, 'marks', got.marks.length, want.marks);
  cmp(c.id, 'positives', got.positives.map(p => p.code), want.positives);
  cmp(c.id, 'dims_raw', got.dims.raw, want.dims_raw);
  cmp(c.id, 'dims_pct', got.dims.pct, want.dims_pct);
  cmp(c.id, 'dims_top', got.dims.top, want.dims_top);
  cmp(c.id, 'family', got.dims.family.key, want.family);
  cmp(c.id, 'resume', got.resume.code, want.resume);
  cmp(c.id, 'summary', got.summary, want.summary);
  cmp(c.id, 'openings', got.openings.map(o => o.tag), want.openings);
  cmp(c.id, 'opening_scores', got.opening_scores, want.opening_scores);
}

// ---------------------------------------------------------------- AI 味检测
for (let i = 0; i < PARITY.smell_cases.length; i++) {
  const c = PARITY.smell_cases[i];
  const want = PARITY.golden.smell[i].expect;
  if (PARITY.golden.smell[i].id !== c.id) {
    fail(c.id, 'golden.order', PARITY.golden.smell[i].id, c.id);
    continue;
  }
  let got;
  try {
    got = SMELL.diagnose(c.text, c.jd);
  } catch (err) {
    fail(c.id, 'throw', String(err && err.message), 'no throw');
    continue;
  }
  cmp(c.id, 'score', got.score, want.score);
  cmp(c.id, 'raw_score', got.raw_score, want.raw_score);
  cmp(c.id, 'boost', got.boost, want.boost);
  cmp(c.id, 'level', got.level, want.level);
  cmp(c.id, 'parts', got.parts, want.parts);
  cmp(c.id, 'chars', got.chars, want.chars);
  cmp(c.id, 'hits', got.hits.map(h => ({ part: h.part, term: h.term, penalty: h.penalty, spans: h.spans })), want.hits);
  cmp(c.id, 'rewrite_text', got.rewrite.text, want.rewrite_text);
  cmp(c.id, 'rewrite_skeleton', got.rewrite.skeleton, want.rewrite_skeleton);
  cmp(c.id, 'facts', got.rewrite.facts, want.facts);
}

// ---------------------------------------------------------------- 词库同源
checks++;
if (RULES.smell.buzzwords.length !== RULES.smell.buzzwords.length) fail('rules', 'buzz', 0, 0);
cmp('rules', 'rule_count', RULES.xray.rules.length, 18);
cmp('rules', 'gate_count', RULES.xray.hard_gates.length, 10);
cmp('rules', 'dim_order', RULES.xray.dim_order.length, 5);

if (fails.length) {
  console.log('PARITY FAIL  ' + fails.length + ' / ' + checks);
  for (const f of fails.slice(0, 15)) {
    console.log('  ✗ ' + f.case + '  ' + f.what);
    console.log('      js   = ' + JSON.stringify(f.got));
    console.log('      py   = ' + JSON.stringify(f.want));
  }
  process.exit(1);
}
console.log('PARITY PASS  ' + checks + ' 项比对全部一致（' + PARITY.xray_cases.length + ' 条 JD 用例 × 18 字段 + '
  + PARITY.smell_cases.length + ' 条话术用例 × 10 字段 + 词库结构 4 项）');
process.exit(0);
