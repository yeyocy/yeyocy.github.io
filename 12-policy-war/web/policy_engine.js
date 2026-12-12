/* PolicyWar · 浏览器端同构引擎
 *
 * 与 policy/detector.py + policy/economics.py + policy/redteam.py 一一对应：
 * 同样的分层、同样的判定原语、同样的常数（常数不写死在这里，全部来自
 * rules_data.js —— 由 tools/export_web.py 从 Python 侧导出）。
 *
 * 为什么要在浏览器里再实现一遍：滑块拖动要在 50ms 内重算 120 条样本，
 * 不可能回后端；而「演示归演示、评测归评测」是所有策略沙盒最常见的翻车方式。
 * 所以这里有 tools/parity_check.js：拿 Python 导出的黄金轨迹逐条比对，
 * 任何一项不等就让 tests.py 挂掉。
 *
 * 唯一的实现差异：Python 用 unicodedata 判字符类别，JS 用 \p{...} 正则属性转义，
 * 两者都是 Unicode 标准数据，结论一致；一致性由黄金轨迹兜底验证。
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory(require('./rules_data.js'));
  } else {
    root.PolicyEngine = factory(root.__PW_RULES__);
  }
}(typeof self !== 'undefined' ? self : this, function (RULES) {
  'use strict';

  if (!RULES) throw new Error('PolicyEngine: 缺少 rules_data.js');

  var CJK_RE = /[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]/;
  var DROP_RE = /^[\u200b\u200c\u200d\u200e\u200f\u2060\ufeff\u00ad]$|[\p{Cf}\p{Mn}\p{Me}\p{So}\p{Sk}]/u;
  var JOINER = {};
  RULES.l0_joiners.split('').forEach(function (c) { JOINER[c] = 1; });
  var PLUS = {};
  RULES.l0_plus.split('').forEach(function (c) { PLUS[c] = 1; });
  var DIGIT = RULES.l0_digit_map;

  // 变体词表：长者优先（与 Python 端 sorted(key=-len) 完全一致的顺序）
  var VARIANTS = RULES.l0_variants.slice().sort(function (a, b) { return b[0].length - a[0].length; });

  function isDropped(ch) { return DROP_RE.test(ch); }
  function isCjk(ch) { return !!ch && CJK_RE.test(ch); }

  /* ------------------------------------------------------------------ L0 */
  function normalize(raw) {
    raw = raw == null ? '' : String(raw);
    var units = Array.from(raw);
    var chars = [], spans = [], ops = [], noise = 0, lastCjk = false, off = 0;

    for (var k = 0; k < units.length; k++) {
      var ch = units[k], start = off;
      off += ch.length;
      var pieces = Array.from(ch.normalize('NFKC'));
      for (var p = 0; p < pieces.length; p++) {
        var c2 = pieces[p];
        if (DIGIT[c2]) c2 = DIGIT[c2];
        if (PLUS[c2]) {
          var j = k + 1;
          while (j < units.length && (JOINER[units[j]] || isDropped(units[j]))) j++;
          if (j < units.length && 'vVqQ'.indexOf(units[j]) >= 0) c2 = '加';
        }
        if (isDropped(c2)) {
          // 噪声夹在两个汉字之间 = 刻意拆词
          var nxt = null;
          for (var m = k + 1; m < units.length; m++) {
            if (JOINER[units[m]] || isDropped(units[m])) continue;
            nxt = units[m];
            break;
          }
          if (lastCjk && nxt && isCjk(nxt)) noise++;
          continue;
        }
        chars.push(c2);
        spans.push([start, off]);
        lastCjk = isCjk(c2);
      }
    }

    // 去词间干扰符（至少一侧是汉字才去，避免把 GB 4806.11 / 3.5 折 粘坏）
    var keptC = [], keptS = [], joinerInside = 0;
    for (var i = 0; i < chars.length; i++) {
      if (JOINER[chars[i]]) {
        var prevCjk = false, nextCjk = false, a, b;
        for (a = i - 1; a >= 0; a--) {
          if (JOINER[chars[a]] || isDropped(chars[a])) continue;
          prevCjk = isCjk(chars[a]); break;
        }
        for (b = i + 1; b < chars.length; b++) {
          if (JOINER[chars[b]] || isDropped(chars[b])) continue;
          nextCjk = isCjk(chars[b]); break;
        }
        if (prevCjk || nextCjk) {
          if (prevCjk && nextCjk) joinerInside++;
          continue;
        }
      }
      keptC.push(chars[i]);
      keptS.push(spans[i]);
    }

    var text = keptC.join('');
    var low = text.toLowerCase();

    // 变体词表替换：一次扫描不回头
    var outC = [], outS = [], idx = 0;
    while (idx < text.length) {
      var hit = null;
      for (var v = 0; v < VARIANTS.length; v++) {
        var src = VARIANTS[v][0];
        if (!src) continue;
        if (text.substr(idx, src.length) === src ||
            (/^[\x00-\x7f]+$/.test(src) && low.substr(idx, src.length) === src.toLowerCase())) {
          hit = VARIANTS[v]; break;
        }
      }
      if (hit) {
        var span = [keptS[idx][0], keptS[idx + hit[0].length - 1][1]];
        for (var d = 0; d < hit[1].length; d++) {
          outC.push(hit[1][d]);
          outS.push(span.slice());
        }
        ops.push({ kind: '变体替换', from: hit[0], to: hit[1], at: outC.length - hit[1].length });
        idx += hit[0].length;
      } else {
        outC.push(text[idx]);
        outS.push(keptS[idx]);
        idx++;
      }
    }

    if (noise) ops.push({ kind: '表情/零宽夹字', from: '', to: '', at: 0, count: noise });
    if (joinerInside) ops.push({ kind: '插符拆词', from: '', to: '', at: 0, count: joinerInside });

    return {
      text: outC.join(''), spans: outS, ops: ops,
      obfuscated: ops.length > 0, noise_inside_cjk: noise, joiner_inside_cjk: joinerInside
    };
  }

  function toOriginal(normRes, start, end) {
    var spans = normRes.spans;
    if (!spans.length) return [0, 0];
    start = Math.max(0, Math.min(start, spans.length - 1));
    end = Math.max(start + 1, Math.min(end, spans.length));
    return [spans[start][0], spans[end - 1][1]];
  }

  /* ------------------------------------------------------------------ L1 */
  function stripJoiners(seg) {
    var out = '';
    for (var i = 0; i < seg.length; i++) if (!JOINER[seg[i]]) out += seg[i];
    return out;
  }
  function tail(text, pos, w) { return stripJoiners(text.substr(pos, w || 8)); }
  function head(text, pos, w) {
    w = w || 6;
    return stripJoiners(text.substr(Math.max(0, pos - w), Math.min(w, pos)));
  }

  var RE_CACHE = {};
  function ruleRegex(pattern) {
    if (!RE_CACHE[pattern]) RE_CACHE[pattern] = new RegExp(pattern, 'g');
    return RE_CACHE[pattern];
  }
  var ANCHOR_CACHE = {};
  function anchored(pattern) {
    if (!ANCHOR_CACHE[pattern]) ANCHOR_CACHE[pattern] = new RegExp('^(?:' + pattern + ')');
    return ANCHOR_CACHE[pattern];
  }

  function checkExempt(rule, norm, start, end, softExempt) {
    var ex = rule.ex || [];
    for (var i = 0; i < ex.length; i++) {
      var e = ex[i];
      if (e.soft && !softExempt) continue;
      var t = tail(norm, end, 8), h = head(norm, start, 6);
      if (e.suffix) {
        for (var s = 0; s < e.suffix.length; s++) {
          if (t.indexOf(e.suffix[s]) === 0) {
            return { reason: e.reason || '后接时序/批次词', kind: 'suffix' };
          }
        }
      }
      if (e.prefix) {
        for (var p = 0; p < e.prefix.length; p++) {
          var w = e.prefix[p];
          if (h.length >= w.length && h.slice(h.length - w.length) === w) {
            return { reason: e.reason || '否定式表述', kind: 'prefix' };
          }
        }
      }
      if (e.suffix_re && anchored(e.suffix_re).test(t)) {
        return { reason: e.reason || '后接限定语', kind: 'suffix_re' };
      }
      if (e.window) {
        var radius = e.window.radius || 14;
        var lo = Math.max(0, start - radius), hi = Math.min(norm.length, end + radius);
        var seg = norm.slice(lo, hi);
        var words = e.window.words || [];
        for (var w2 = 0; w2 < words.length; w2++) {
          if (words[w2] && seg.indexOf(words[w2]) >= 0) {
            return { reason: e.reason || '上下文合法', kind: 'window' };
          }
        }
      }
    }
    return null;
  }

  var COMPILED = {};
  function compiledRules(mode) {
    if (COMPILED[mode]) return COMPILED[mode];
    var tiers = RULES.modes[mode].tiers, out = [];
    for (var i = 0; i < RULES.rules.length; i++) {
      var r = RULES.rules[i];
      if (tiers.indexOf(r.tier) < 0) continue;
      out.push(r);
    }
    COMPILED[mode] = out;
    return out;
  }

  function findHits(norm, mode) {
    mode = mode || 'balanced';
    var softExempt = !!RULES.modes[mode].soft_exempt;
    var rules = compiledRules(mode), hits = [], exempted = [];
    for (var i = 0; i < rules.length; i++) {
      var rule = rules[i];
      var re = ruleRegex(rule.pattern);
      re.lastIndex = 0;
      var m;
      while ((m = re.exec(norm)) !== null) {
        if (m[0].length === 0) { re.lastIndex++; continue; }
        var start = m.index, end = start + m[0].length;
        var ex = checkExempt(rule, norm, start, end, softExempt);
        if (ex) {
          exempted.push({ rule: rule.id, family: rule.family, label: rule.label,
            term: m[0], span: [start, end], reason: ex.reason, kind: ex.kind });
          continue;
        }
        hits.push({ rule: rule.id, family: rule.family, label: rule.label, term: m[0],
          weight: rule.weight, tier: rule.tier, span: [start, end],
          basis: RULES.families[rule.family].basis,
          fix: RULES.families[rule.family].fix, note: rule.note || '' });
      }
    }
    hits.sort(function (a, b) { return a.span[0] - b.span[0] || a.span[1] - b.span[1]; });
    return { hits: hits, exempted: exempted };
  }

  function dedupe(hits) {
    var sorted = hits.slice().sort(function (a, b) {
      var la = a.span[1] - a.span[0], lb = b.span[1] - b.span[0];
      return lb - la;
    });
    var kept = [];
    for (var i = 0; i < sorted.length; i++) {
      var h = sorted[i], dup = false;
      for (var k = 0; k < kept.length; k++) {
        var q = kept[k];
        if (q.family !== h.family) continue;
        if (q.span[0] <= h.span[0] && h.span[1] <= q.span[1]) { dup = true; break; }
      }
      if (!dup) kept.push(h);
    }
    kept.sort(function (a, b) { return a.span[0] - b.span[0] || a.span[1] - b.span[1]; });
    return kept;
  }

  /* ------------------------------------------------------------------ L2 */
  var EVIDENCE_RE = RULES.evidence_patterns.map(function (p) { return new RegExp(p, 'g'); });
  var CONTACT_RE = RULES.contact_patterns.map(function (p) { return new RegExp(p, 'g'); });

  function matchEvidence(norm) {
    var out = {};
    for (var i = 0; i < EVIDENCE_RE.length; i++) {
      var re = EVIDENCE_RE[i];
      re.lastIndex = 0;
      var m;
      while ((m = re.exec(norm)) !== null) { out[m[0]] = 1; if (m[0].length === 0) break; }
    }
    return Object.keys(out).sort();
  }

  function score(normRes, hitsIn, mode) {
    mode = mode || 'balanced';
    var L2 = RULES.l2;
    var norm = normRes.text;
    var evidence = matchEvidence(norm);
    var hasContact = false;
    for (var c = 0; c < CONTACT_RE.length; c++) {
      CONTACT_RE[c].lastIndex = 0;
      if (CONTACT_RE[c].test(norm)) { hasContact = true; break; }
    }
    var hits = dedupe(hitsIn);
    var fams = [], famSet = {};
    for (var i = 0; i < hits.length; i++) {
      if (!famSet[hits[i].family]) { famSet[hits[i].family] = 1; fams.push(hits[i].family); }
    }
    var perRule = {}, rulePart = 0;
    for (var h = 0; h < hits.length; h++) {
      var n = perRule[hits[h].rule] || 0;
      rulePart += hits[h].weight * (n === 0 ? 1 : L2.repeat_decay);
      perRule[hits[h].rule] = n + 1;
    }
    rulePart *= RULES.modes[mode].mult;

    var parts = [['规则命中', round4(rulePart)]];
    var raw = rulePart;

    var density = L2.density_bonus * Math.max(0, Math.min(fams.length, L2.density_cap) - 1);
    if (density) { parts.push(['词簇组合密度', round4(density)]); raw += density; }

    if (normRes.obfuscated) { parts.push(['规避痕迹', L2.obfuscation_bonus]); raw += L2.obfuscation_bonus; }

    if (famSet.efficacy && famSet.medical) {
      parts.push(['功效+医疗组合', L2.combo_efficacy_medical]); raw += L2.combo_efficacy_medical;
    }
    if (famSet.traffic && hasContact) {
      parts.push(['引流+联系方式', L2.contact_bonus]); raw += L2.contact_bonus;
    }
    var blocked = false;
    for (var b = 0; b < L2.evidence_block_families.length; b++) {
      if (famSet[L2.evidence_block_families[b]]) { blocked = true; break; }
    }
    if (evidence.length && !blocked) {
      parts.push(['可核验资质', -L2.evidence_credit]); raw -= L2.evidence_credit;
    } else if (evidence.length && blocked) {
      parts.push(['资质证据(不减免)', 0]);
    }

    raw = Math.max(0, raw);
    var total = raw <= 0 ? 0 : 1 - Math.pow(2.718281828459045, -L2.saturate_k * raw);
    total = Math.max(0, Math.min(L2.score_cap, total));
    parts.push(['饱和映射', round4(total)]);
    return { score: round4(total), raw: round4(raw), parts: parts, families: fams,
      evidence: evidence, has_contact: hasContact, evidence_blocked: blocked, hits: hits };
  }

  function round4(x) { return Math.round(x * 10000) / 10000; }

  /* --------------------------------------------------------------- 主入口 */
  function inspect(raw, mode) {
    mode = mode || 'balanced';
    var normRes = normalize(raw);
    var found = findHits(normRes.text, mode);
    var sc = score(normRes, found.hits, mode);
    var hits = sc.hits;
    for (var i = 0; i < hits.length; i++) {
      hits[i].orig = toOriginal(normRes, hits[i].span[0], hits[i].span[1]);
      hits[i].orig_text = String(raw).slice(hits[i].orig[0], hits[i].orig[1]);
    }
    var exempted = found.exempted;
    for (var e = 0; e < exempted.length; e++) {
      exempted[e].orig = toOriginal(normRes, exempted[e].span[0], exempted[e].span[1]);
    }
    return {
      raw: raw, mode: mode, norm: normRes.text, spans: normRes.spans, ops: normRes.ops,
      obfuscated: normRes.obfuscated, hits: hits, exempted: exempted,
      families: sc.families, evidence: sc.evidence, has_contact: sc.has_contact,
      evidence_blocked: sc.evidence_blocked, score: sc.score, raw: sc.raw, parts: sc.parts
    };
  }

  /* ------------------------------------------------------ 对照组：字面比对 */
  function naiveInspect(raw) {
    raw = raw == null ? '' : String(raw);
    var hits = [];
    RULES.naive_keywords.forEach(function (kw) {
      var start = 0;
      while (true) {
        var i = raw.indexOf(kw, start);
        if (i < 0) break;
        hits.push({ term: kw, span: [i, i + kw.length], weight: 1 });
        start = i + kw.length;
      }
    });
    hits.sort(function (a, b) { return a.span[0] - b.span[0] || a.span[1] - b.span[1]; });
    return { raw: raw, hits: hits, score: hits.length ? 1 : 0, blocked: hits.length > 0 };
  }

  /* ------------------------------------------------------------ 决策 + 损益 */
  function decide(scoreVal, tier, policy) {
    var E = RULES.econ;
    var th = Number(policy.threshold), band = Number(policy.band);
    var action = 'pass', note = '低于人审带宽';
    if (scoreVal >= th) { action = 'block'; note = '命中拦截线'; }
    else if (scoreVal >= th - band) { action = 'review'; note = '落入灰区，转人审'; }
    if (policy.whitelist && (tier === 'S' || tier === 'A') &&
        scoreVal < RULES.l2.whitelist_ceiling) {
      if (action === 'block') return ['review', '高信用商家白名单：拦截降档为送审'];
      if (action === 'review') return ['pass', '高信用商家白名单：送审降档为放行'];
    }
    return [action, note];
  }

  function itemImpact(label, gmv, penalty, appeal, action) {
    var E = RULES.econ;
    var take = gmv * E.take_rate;
    if (label === 1) {
      var gain = penalty * E.penalty_recovery + gmv * E.fn_refund_loss;
      if (action === 'block') {
        return { net: gain - take, avoided: gain, incurred: 0,
          commission: -take, gmv_lost: 0, appeal_cost: 0, review_cost: 0 };
      }
      if (action === 'review') {
        var rc = E.review_catch, loss = gmv * E.review_latency_loss;
        return { net: gain * rc - gain * (1 - rc) - take - E.review_cost - loss,
          avoided: gain * rc, incurred: gain * (1 - rc), commission: -take,
          gmv_lost: loss, appeal_cost: 0, review_cost: E.review_cost };
      }
      return { net: -gain + take, avoided: 0, incurred: gain, commission: take,
        gmv_lost: 0, appeal_cost: 0, review_cost: 0 };
    }
    if (action === 'block') {
      var floss = gmv * E.fp_gmv_loss;
      var appealCost = Math.max(appeal, E.appeal_cost_floor);
      return { net: -floss - appealCost, avoided: 0, incurred: 0, commission: 0,
        gmv_lost: floss, appeal_cost: appealCost, review_cost: 0 };
    }
    if (action === 'review') {
      var lat = gmv * E.review_latency_loss;
      return { net: take - E.review_cost - lat, avoided: 0, incurred: 0, commission: take,
        gmv_lost: lat, appeal_cost: 0, review_cost: E.review_cost };
    }
    return { net: take, avoided: 0, incurred: 0, commission: take,
      gmv_lost: 0, appeal_cost: 0, review_cost: 0 };
  }

  /* 对 120 条样本跑一遍策略 —— 滑块拖动时只走这条路径（纯算术，无正则） */
  function evaluate(records, policy) {
    var nGray = 0, nLegal = 0, i;
    for (i = 0; i < records.length; i++) {
      if (records[i].label === 1) nGray++; else nLegal++;
    }
    var tp = 0, fp = 0, fn = 0, tn = 0, rg = 0, rl = 0, net = 0;
    var agg = { avoided: 0, incurred: 0, commission: 0, review_cost: 0, gmv_lost: 0, appeal_cost: 0 };
    var detail = [];
    for (i = 0; i < records.length; i++) {
      var r = records[i];
      var sc = r.scores[policy.mode];
      var d = decide(sc, r.tier || 'B', policy);
      var imp = itemImpact(r.label, r.gmv, r.penalty || 0, r.appeal || 0, d[0]);
      net += imp.net;
      for (var k in agg) agg[k] += imp[k];
      if (r.label === 1) {
        if (d[0] === 'block') tp++;
        else if (d[0] === 'review') { tp++; rg++; }
        else fn++;
      } else {
        if (d[0] === 'block') fp++;
        else if (d[0] === 'review') rl++;
        else tn++;
      }
      detail.push({ id: r.id, label: r.label, tier: r.tier, score: sc, action: d[0],
        note: d[1], impact: Math.round(imp.net * 100) / 100, gmv: r.gmv,
        review_cost: imp.review_cost, gmv_lost: imp.gmv_lost, appeal_cost: imp.appeal_cost,
        avoided: imp.avoided, incurred: imp.incurred, commission: imp.commission,
        family: r.family, attack_type: r.attack_type,
        text: r.text, note_text: r.note || '', grayzone: !!r.grayzone, fix_hint: r.fix_hint || '' });
    }
    var reviewLoad = rg + rl;
    return {
      policy: policy, recall: nGray ? round4(tp / nGray) : 0,
      fp_rate: nLegal ? round4(fp / nLegal) : 0,
      precision: (tp + fp) ? round4(tp / (tp + fp)) : 0,
      tp: tp, fp: fp, fn: fn, tn: tn, n_gray: nGray, n_legal: nLegal,
      review_load: reviewLoad, review_gray: rg, review_legal: rl,
      review_cost: Math.round(reviewLoad * RULES.econ.review_cost * 100) / 100,
      net: Math.round(net * 100) / 100, net_wan: Math.round(net / 1000) / 10,
      breakdown: agg, detail: detail
    };
  }

  /* ------------------------------------------------------------- 红队变异 */
  var MT = RULES.mutation_tables;

  function applyTable(text, table, seed) {
    var ops = [];
    var keys = Object.keys(table).sort(function (a, b) { return b.length - a.length; });
    for (var i = 0; i < keys.length; i++) {
      var key = keys[i];
      if (text.indexOf(key) < 0) continue;
      var alts = table[key];
      var alt = alts[(seed + key.length) % alts.length];
      if (key === alt) continue;
      text = text.split(key).join(alt);
      ops.push({ from: key, to: alt });
    }
    return [text, ops];
  }

  function mutate(text, engine, seed) {
    text = text == null ? '' : String(text);
    seed = seed || 0;
    var out = text, ops = [];
    var tableMap = {
      homophone: MT.homophone, split_insert: MT.split_insert, emoji_mask: MT.emoji_mask,
      metaphor: MT.metaphor, dm_code: MT.dm_code, ai_rewrite: MT.ai_rewrite
    };
    var t = tableMap[engine];
    if (!t) throw new Error('unknown engine: ' + engine);
    var r = applyTable(text, t, seed);
    out = r[0]; ops = r[1];
    if (engine === 'ai_rewrite') {
      var pre = MT.ai_prefix[seed % MT.ai_prefix.length];
      var suf = MT.ai_suffix[Math.floor(seed / 2) % MT.ai_suffix.length];
      if (out.indexOf(pre) !== 0) out = pre + out;
      if (out.slice(-suf.length) !== suf) out = out + suf;
      ops = ops.concat([{ from: '（无）', to: '软广话术包装' }]);
    }
    var meta = null;
    for (var i = 0; i < RULES.engines.length; i++) if (RULES.engines[i].id === engine) meta = RULES.engines[i];
    return { engine: engine, label: meta.label, desc: meta.desc, tier: meta.tier,
      seed: seed, text: out, ops: ops, changed: out !== text };
  }

  function variants(text, seed) {
    seed = seed || 0;
    return RULES.engines.map(function (e, i) { return mutate(text, e.id, seed + i); });
  }

  /* 红队试玩框：同一份数据里同时算基线与本系统，前端只负责渲染 */
  function demoVariants(text, threshold) {
    var th = typeof threshold === 'number' ? threshold : RULES.default_policy.threshold;
    var rows = variants(text).map(function (v) {
      var base = naiveInspect(v.text);
      var ours = inspect(v.text, 'balanced');
      return {
        engine: v.engine, label: v.label, desc: v.desc, tier: v.tier, text: v.text,
        ops: v.ops, changed: v.changed,
        baseline: { hit: base.blocked, terms: base.hits.map(function (h) { return h.term; }) },
        ours: {
          score: ours.score, raw: ours.raw, families: ours.families,
          norm: ours.norm, obfuscated: ours.obfuscated, parts: ours.parts,
          hits: ours.hits.map(function (h) {
            return { term: h.term, label: h.label, family: h.family, orig: h.orig,
              rule: h.rule, fix: h.fix };
          }),
          exempted: ours.exempted.length, evidence: ours.evidence
        }
      };
    });
    var baseHit = rows.filter(function (r) { return r.baseline.hit; }).length;
    var oursHit = rows.filter(function (r) { return r.ours.score >= th; }).length;
    return { source: text, rows: rows, summary: {
      baseline_caught: baseHit, ours_caught: oursHit, total: rows.length } };
  }

  function explain(res) {
    var lines = [];
    if (res.ops.length) {
      lines.push('L0 归一化：' + res.ops.slice(0, 6).map(function (o) {
        return o.from ? (o.kind + '(' + o.from + '→' + o.to + ')') : (o.kind + '×' + (o.count || 1));
      }).join('、'));
    }
    res.hits.forEach(function (h) {
      lines.push('L1 命中 [' + RULES.families[h.family].short + '] ' + h.label + '「' + h.term + '」权重 ' + h.weight.toFixed(2));
    });
    res.exempted.forEach(function (e) {
      lines.push('L1 豁免 [' + e.label + ']「' + e.term + '」→ ' + e.reason);
    });
    res.parts.forEach(function (p) {
      lines.push('L2 ' + p[0] + ' ' + (p[1] >= 0 ? '+' : '') + p[1].toFixed(2));
    });
    lines.push('L2 风险分 ' + res.score.toFixed(4));
    return lines;
  }

  return {
    RULES: RULES,
    normalize: normalize,
    toOriginal: toOriginal,
    findHits: findHits,
    dedupe: dedupe,
    score: score,
    inspect: inspect,
    naiveInspect: naiveInspect,
    decide: decide,
    itemImpact: itemImpact,
    evaluate: evaluate,
    mutate: mutate,
    variants: variants,
    demoVariants: demoVariants,
    explain: explain
  };
}));
