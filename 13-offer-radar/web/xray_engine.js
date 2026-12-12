/* JD 反画饼透视镜的 JS 同构引擎（与 radar/jd_xray.py 逐条对齐）。
 *
 * 规则表、硬门槛表、5 维词库、简历选版文案全部来自 `web/rules_data.js`
 * （由 tools/build_bundle.py 从 Python 导出），JS 侧只负责**执行**，不复制词库。
 *
 * 所有分值都是整数累加，路线可逐位复现；`tools/parity_check.js` 会拿
 * `web/engine_parity.js` 里的黄金轨迹把这里逐字段比一遍。
 *
 * 加载顺序：rules_data.js → smell_engine.js → xray_engine.js
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory(require('./rules_data.js'), require('./smell_engine.js'));
  } else {
    root.XrayEngine = factory(root.__OR_RULES__, root.SmellEngine);
  }
}(typeof self !== 'undefined' ? self : this, function (RULES, SMELL) {
  'use strict';

  if (!RULES) throw new Error('rules_data.js 没有先加载');
  if (!SMELL) throw new Error('smell_engine.js 没有先加载');

  var X = RULES.xray;
  var RULESET = X.rules;
  var GATES = X.hard_gates;
  var DIM_ORDER = X.dim_order;
  var DIM_LABEL = X.dim_label;
  var DIM_LEX = X.dim_lexicon;
  var FAMILIES = X.role_families;
  var PROFILES = X.resume_profiles;
  var BY_FAMILY = X.resume_by_family;
  var POSITIVES = X.positive_signals;
  var VERDICT_TEXT = X.verdict_text;
  var SUMMARY_TPL = X.summary_tpl;
  var CRITICAL_WEIGHT = X.critical_weight;
  var AMBER_MIN = X.amber_min;
  var VERDICT_RED = X.verdict_red;

  function norm(text) {
    var out = '';
    for (var i = 0; i < text.length; i++) {
      var o = text.charCodeAt(i);
      if (o === 0x3000) out += ' ';
      else if (o >= 0xFF01 && o <= 0xFF5E) out += String.fromCharCode(o - 0xFEE0);
      else out += text[i];
    }
    return out;
  }

  function findAll(text, patterns) {
    var spans = [];
    for (var i = 0; i < patterns.length; i++) {
      var re = new RegExp(patterns[i], 'gm');
      var m;
      while ((m = re.exec(text)) !== null) {
        if (m[0].length === 0) { re.lastIndex += 1; continue; }
        spans.push([m.index, m.index + m[0].length]);
      }
    }
    spans.sort(function (a, b) { return a[0] - b[0] || a[1] - b[1]; });
    var out = [];
    for (var k = 0; k < spans.length; k++) {
      var s = spans[k][0], e = spans[k][1];
      if (out.length && s <= out[out.length - 1][1] && e <= out[out.length - 1][1]) continue;
      out.push([s, e]);
    }
    return out;
  }

  function has(text, pattern) { return new RegExp(pattern, 'm').test(text); }

  function ruleHit(rule, text) {
    var spans = findAll(text, rule.any);
    if (!spans.length) return null;
    var i;
    if (rule.all) {
      for (i = 0; i < rule.all.length; i++) if (!findAll(text, rule.all[i]).length) return null;
    }
    if (rule.none) {
      for (i = 0; i < rule.none.length; i++) if (has(text, rule.none[i])) return null;
    }
    return {
      code: rule.code, key: rule.key, label: rule.label, severity: rule.severity,
      weight: rule.weight, family: rule.family, spans: spans,
      evidence: text.slice(spans[0][0], spans[0][1]),
      advice: rule.advice || '', ask: rule.ask || ''
    };
  }

  function gateHit(gate, text) {
    var spans = findAll(text, gate.any);
    if (!spans.length) return null;
    return {
      code: gate.code, key: gate.key, label: gate.label, level: gate.level,
      weight: gate.weight, spans: spans, evidence: text.slice(spans[0][0], spans[0][1]),
      note: gate.note || ''
    };
  }

  function countTerms(low, lex) {
    var total = 0, used = [];
    var keys = Object.keys(lex);
    for (var i = 0; i < keys.length; i++) {
      var term = keys[i];
      var c = 0, idx = 0, needle = term.toLowerCase();
      while (true) {
        var j = low.indexOf(needle, idx);
        if (j < 0) break;
        c++; idx = j + needle.length;
      }
      if (c <= 0) continue;
      used.push(term);
      total += lex[term] * Math.min(c, 2);
    }
    return { total: total, used: used };
  }

  function largestRemainder(raw) {
    var s = 0, k;
    for (k = 0; k < DIM_ORDER.length; k++) s += raw[DIM_ORDER[k]];
    var out = {}, floorSum = 0;
    if (s <= 0) {
      for (k = 0; k < DIM_ORDER.length; k++) out[DIM_ORDER[k]] = 0;
      return out;
    }
    var exact = {}, floor = {};
    for (k = 0; k < DIM_ORDER.length; k++) {
      var d = DIM_ORDER[k];
      exact[d] = raw[d] * 100.0 / s;
      floor[d] = Math.trunc(exact[d]);
      floorSum += floor[d];
    }
    var rest = 100 - floorSum;
    var order = DIM_ORDER.slice().sort(function (a, b) {
      var ra = exact[a] - floor[a], rb = exact[b] - floor[b];
      if (ra !== rb) return rb - ra;
      return DIM_ORDER.indexOf(a) - DIM_ORDER.indexOf(b);
    });
    for (var i = 0; i < rest; i++) floor[order[i % order.length]] += 1;
    return floor;
  }

  function detectFamily(text) {
    for (var i = 0; i < FAMILIES.length; i++) {
      var f = FAMILIES[i];
      for (var j = 0; j < f.terms.length; j++) {
        if (text.indexOf(f.terms[j]) >= 0) return { key: f.key, label: f.label };
      }
    }
    return { key: 'unknown', label: '通用岗' };
  }

  function scoreDims(text) {
    var low = text.toLowerCase();
    var fam = detectFamily(text);
    var prior = {};
    for (var i = 0; i < FAMILIES.length; i++) if (FAMILIES[i].key === fam.key) prior = FAMILIES[i].prior;
    var raw = {}, terms = {}, best = null, bestVal = -1;
    for (var k = 0; k < DIM_ORDER.length; k++) {
      var dim = DIM_ORDER[k];
      var r = countTerms(low, DIM_LEX[dim]);
      terms[dim] = r.used;
      raw[dim] = r.total + (prior[dim] || 0);
      if (raw[dim] > bestVal) { bestVal = raw[dim]; best = dim; }
    }
    return { raw: raw, pct: largestRemainder(raw), terms: terms, top: best, family: fam, prior: prior };
  }

  function recommendResume(text, dims) {
    var code = BY_FAMILY[dims.family.key];
    if (code === undefined || code === null) code = dims.top === 'cross_team' ? 'with_club' : 'no_club';
    var prof = PROFILES[code];
    return {
      code: code, version: prof.version, short: prof.short, why: prof.why,
      keep: prof.keep.slice(), drop: prof.drop.slice(), family: dims.family.key
    };
  }

  function suggestOpening(text, dims, res) {
    var fam = dims.family.key;
    var out = [];
    if (fam === 'legal') {
      out.push({ tag: '合规口径切入', text: '您好，看到这个岗位要处理合规审查和风险条款。我在律所实习时按「先看责任条款、再看违约」的顺序过过一批合同，想请教这个岗位主要审哪一类文本？' });
    } else if (fam === 'ai_product' || fam === 'data') {
      out.push({ tag: '工具链切入', text: '您好，岗位里提到 AI 评测和数据分析。我自己搭过一套提示词评测表，把模型的错误分成了几类。想了解团队现在主要评估哪几个指标？' });
    } else if (fam === 'ops' || fam === 'mgmt_trainee') {
      out.push({ tag: '结果切入', text: '您好，看到这个岗位要跟进活动和转化。我在实习时负责过一场活动，从物料到复盘都是我跑的，最后把报名到到场的转化从一半提到七成。想了解团队现在的核心指标是哪一个？' });
    } else if (fam === 'hr') {
      out.push({ tag: '流程切入', text: '您好，这个岗位偏招聘全流程。我之前帮学院做过一次招聘会的岗位对接，知道候选人在等回复的时候最在意什么。想请教团队目前招聘节奏是怎样的？' });
    } else {
      out.push({ tag: '专业切入', text: '您好，我看了岗位要求里提到的几项能力，其中一项我在实习里做过完整的闭环（从需求到落地）。想确认下这个岗位现在最急的是哪块？' });
    }

    if (res.gates.length) {
      var g = res.gates[0];
      out.push({ tag: '主动对齐门槛', text: '还有个想提前问的：「' + g.evidence + '」这条会不会卡人？我这边是' +
        (g.level === 'soft' ? '符合条件的' : '可能需要您帮我判断的') + '，卡在这里就不浪费您时间了。' });
    }
    if (res.hits.length) {
      var h = res.hits[0];
      out.push({ tag: '把疑虑问在前面', text: '还想问一句：JD 里「' + h.evidence + '」具体指什么？我怕自己理解的和团队要的不是同一件事。' });
    } else {
      out.push({ tag: '落到具体动作', text: '我这边可以随时到岗，简历里附了一份针对这个岗位改过的一页版，您方便的时候看一眼，哪里不对我马上改。' });
    }
    return out.slice(0, 3);
  }

  function inspect(text, opts) {
    opts = opts || {};
    var src = text || '';
    var body = norm(src);
    var hits = [], i;
    for (i = 0; i < RULESET.length; i++) {
      var h = ruleHit(RULESET[i], body);
      if (h) hits.push(h);
    }
    hits.sort(function (a, b) {
      var d = a.spans[0][0] - b.spans[0][0];
      if (d) return d;
      return a.code < b.code ? -1 : (a.code > b.code ? 1 : 0);
    });
    var gates = [];
    for (i = 0; i < GATES.length; i++) {
      var g = gateHit(GATES[i], body);
      if (g) gates.push(g);
    }

    var redW = 0, amberW = 0, gateW = 0, redCnt = 0, critical = false;
    for (i = 0; i < hits.length; i++) {
      if (hits[i].severity === 'red') {
        redW += hits[i].weight; redCnt++;
        if (hits[i].weight >= CRITICAL_WEIGHT) critical = true;
      } else amberW += hits[i].weight;
    }
    for (i = 0; i < gates.length; i++) gateW += gates[i].weight;
    var score = Math.min(100, redW + amberW + gateW);

    var verdict;
    if (critical || score >= VERDICT_RED) verdict = 'red';
    else if (amberW + gateW >= AMBER_MIN) verdict = 'amber';
    else verdict = 'green';

    var positives = [];
    for (i = 0; i < POSITIVES.length; i++) {
      var spans = findAll(body, POSITIVES[i].any);
      if (spans.length) {
        positives.push({ code: POSITIVES[i].code, label: POSITIVES[i].label, spans: spans,
                         evidence: body.slice(spans[0][0], spans[0][1]) });
      }
    }

    var dims = scoreDims(body);
    var resume = recommendResume(body, dims);

    var marks = [];
    for (i = 0; i < hits.length; i++) {
      for (var j = 0; j < hits[i].spans.length; j++) {
        marks.push({ s: hits[i].spans[j][0], e: hits[i].spans[j][1], code: hits[i].code,
                     sev: hits[i].severity, label: hits[i].label });
      }
    }
    for (i = 0; i < gates.length; i++) {
      for (var k = 0; k < gates[i].spans.length; k++) {
        marks.push({ s: gates[i].spans[k][0], e: gates[i].spans[k][1], code: gates[i].code,
                     sev: 'gate', label: gates[i].label });
      }
    }
    marks.sort(function (a, b) { return a.s - b.s || b.e - a.e; });

    var topLabel = hits.length ? hits[0].label : '无';
    var summary;
    if (verdict === 'red') summary = SUMMARY_TPL.red.replace('%d', String(hits.length)).replace('%s', topLabel);
    else if (verdict === 'amber') summary = SUMMARY_TPL.amber.replace('%d', String(hits.length));
    else summary = SUMMARY_TPL.green.replace('%d', String(gates.length));

    var out = {
      text: src, norm_len: body.length, verdict: verdict, score: score,
      red_weight: redW, amber_weight: amberW, gate_weight: gateW, red_count: redCnt,
      hits: hits, gates: gates, positives: positives, marks: marks,
      dims: { raw: dims.raw, pct: dims.pct, top: dims.top, family: dims.family, terms: dims.terms },
      resume: resume, summary: summary, verdict_text: VERDICT_TEXT[verdict]
    };
    if (opts.with_opening !== false) {
      out.openings = suggestOpening(body, dims, out);
      out.opening_scores = out.openings.map(function (o) { return SMELL.score(o.text).score; });
    }
    return out;
  }

  return {
    inspect: inspect, detectFamily: detectFamily, scoreDims: scoreDims,
    recommendResume: recommendResume, norm: norm, dimOrder: DIM_ORDER, dimLabel: DIM_LABEL
  };
}));
