/* HookLab JS 引擎：Python `hooklab/` 的逐行同构移植。
 *
 * 使用方式
 * --------
 * 浏览器（file://，零 fetch）：
 *     <script src="rules_data.js"></script>
 *     <script src="hook_engine.js"></script>
 *     HookEngine.analyze(text, 'kuaishou')
 * Node（tools/parity_check.js）：
 *     const E = require('./web/hook_engine.js');
 *
 * 三条硬约束（否则跨语言必然漂移）
 * -------------------------------
 * 1. **不用正则**。所有词表匹配都是 indexOf 子串循环，Python 侧也一样。
 * 2. **不用浮点做中间计算**。留存用千分比整数推演，只在最后 `/1000` 出现一次浮点；
 *    Python 的 `//` 一律对应这里的 `Math.floor(a / b)`（含负数）。
 * 3. **不排序对象键**。所有遍历都走数组，顺序由 rules_data.js 决定。
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) { module.exports = factory(require('./rules_data.js')); }
  else { root.HookEngine = factory(root.__HL_RULES__); }
}(typeof self !== 'undefined' ? self : this, function (RULES) {
  'use strict';

  var CFG = RULES.config;
  var SIM = CFG.sim;
  var SCORE = CFG.score;
  var CPS2 = CFG.cps2;
  var SENT_END = CFG.sent_end;
  var CLOSERS = CFG.closers;
  var PUNCT = CFG.punct;
  var WHITESPACE = CFG.whitespace;
  var CN_DIGITS = CFG.cn_digits;
  var CN_UNITS = CFG.cn_units;
  var UNIT_CHARS = CFG.unit_chars;
  var MONEY_UNITS = CFG.money_units;
  var TIME_UNITS = CFG.time_units;
  var MAX_BODY_CHARS = CFG.max_body_chars;
  var WINDOW_CS = CFG.window_cs;
  var WINDOWS = RULES.windows;
  var NEGATIVES = RULES.negatives;
  var POSITIVES = RULES.positives;
  var LEX = RULES.lexicons;
  var REMIX = RULES.remix;
  var SB = RULES.storyboard;

  var CN_DIGIT_VAL = {}, CN_UNIT_VAL = {}, CN_BIG_VAL = {};
  CFG.cn_digit_val.forEach(function (kv) { CN_DIGIT_VAL[kv[0]] = kv[1]; });
  CFG.cn_unit_val.forEach(function (kv) { CN_UNIT_VAL[kv[0]] = kv[1]; });
  CFG.cn_big_val.forEach(function (kv) { CN_BIG_VAL[kv[0]] = kv[1]; });

  var PLAT = {};
  RULES.platforms.forEach(function (p) { PLAT[p.key] = p; });
  var NEG_BY_CODE = {}, POS_BY_CODE = {};
  NEGATIVES.forEach(function (r) { NEG_BY_CODE[r.code] = r; });
  POSITIVES.forEach(function (r) { POS_BY_CODE[r.code] = r; });

  // ---------------------------------------------------------------- 整数工具
  function floordiv(a, b) { return Math.floor(a / b); }

  function clamp(v, lo, hi) { return v < lo ? lo : (v > hi ? hi : v); }

  function isDigit(ch) { return ch >= '0' && ch <= '9'; }

  // ---------------------------------------------------------------- 基础匹配
  function spokenChars(text) {
    var c = 0;
    for (var i = 0; i < text.length; i++) {
      var ch = text.charAt(i);
      if (PUNCT.indexOf(ch) >= 0 || WHITESPACE.indexOf(ch) >= 0) continue;
      c++;
    }
    return c;
  }

  function findSpans(text, tokens) {
    var raw = [];
    for (var k = 0; k < tokens.length; k++) {
      var tok = tokens[k];
      if (!tok) continue;
      var start = 0;
      while (true) {
        var i = text.indexOf(tok, start);
        if (i < 0) break;
        raw.push([i, i + tok.length]);
        start = i + tok.length;
      }
    }
    raw.sort(function (a, b) { return (a[0] - b[0]) || (b[1] - a[1]); });
    var out = [];
    for (var j = 0; j < raw.length; j++) {
      if (out.length && raw[j][0] < out[out.length - 1][1]) continue;
      out.push(raw[j]);
    }
    return out;
  }

  function countHits(text, tokens) { return findSpans(text, tokens).length; }

  function hasAny(text, tokens) {
    for (var i = 0; i < tokens.length; i++) {
      if (tokens[i] && text.indexOf(tokens[i]) >= 0) return true;
    }
    return false;
  }

  function hasNumber(text) {
    var n = text.length;
    var i = 0;
    while (i < n) {
      var ch = text.charAt(i);
      if (isDigit(ch)) return true;
      if (CN_DIGITS.indexOf(ch) >= 0) {
        var j = i;
        while (j < n && CN_DIGITS.indexOf(text.charAt(j)) >= 0) j++;
        if (j - i >= 2) return true;
        if (j < n && CN_UNITS.indexOf(text.charAt(j)) >= 0) return true;
        i = j;
        continue;
      }
      i++;
    }
    return false;
  }

  // ---------------------------------------------------------------- 拆句拆窗
  function makeSeg(text, s, e) {
    var body = text.slice(s, e);
    var chars = spokenChars(body);
    var dur = chars > 0 ? floordiv(chars * 200 + 10, CPS2) : 0;
    return { s: s, e: e, chars: chars, dur_cs: dur, text: body };
  }

  function splitSegments(text) {
    var segs = [];
    var n = text.length;
    var i = 0, start = 0;
    while (i < n) {
      var ch = text.charAt(i);
      if (SENT_END.indexOf(ch) >= 0) {
        var j = i + 1;
        while (j < n && CLOSERS.indexOf(text.charAt(j)) >= 0) j++;
        segs.push(makeSeg(text, start, j));
        start = j;
        i = j;
      } else {
        i++;
      }
    }
    if (start < n) segs.push(makeSeg(text, start, n));
    return segs;
  }

  function annotateSegments(segs) {
    var acc = 0;
    for (var k = 0; k < segs.length; k++) {
      var seg = segs[k];
      var w = 0;
      while (w < WINDOWS.length - 1 && acc >= WINDOW_CS[w + 1]) w++;
      seg.start_cs = acc;
      seg.end_cs = acc + seg.dur_cs;
      seg.window = w;
      acc += seg.dur_cs;
    }
    return segs;
  }

  function buildWindows(text, segs, emptyWindows) {
    annotateSegments(segs);
    var buckets = [];
    for (var k = 0; k < WINDOWS.length; k++) buckets.push([]);
    for (var i = 0; i < segs.length; i++) buckets[segs[i].window].push(segs[i]);

    var windows = [];
    var cursor = 0;
    for (var w = 0; w < WINDOWS.length; w++) {
      var meta = WINDOWS[w];
      var items = buckets[w];
      var absStart, absEnd, body, dur;
      if (items.length) {
        absStart = items[0].s;
        absEnd = items[items.length - 1].e;
        body = text.slice(absStart, absEnd);
        cursor = absEnd;
        dur = items[items.length - 1].end_cs - items[0].start_cs;
      } else {
        absStart = cursor;
        absEnd = cursor;
        body = '';
        dur = 0;
      }
      windows.push({
        key: meta.key, label: meta.label, short: meta.short,
        t0: meta.t0, t1: meta.t1, cliff_sec: meta.cliff_sec, goal: meta.goal,
        abs_start: absStart, abs_end: absEnd, text: body,
        segs: items.length, dur_cs: dur,
        negatives: [], positives: [], pen: 0, bo: 0,
        mult: SIM.mult_base, cliff_extra: 0
      });
    }
    return windows;
  }

  // ---------------------------------------------------------------- 特征检测
  function negHit(rule, wi, win, spans, absBase, evidence) {
    var base = (absBase === undefined || absBase === null) ? win.abs_start : absBase;
    var gspans = spans.map(function (p) { return [base + p[0], base + p[1]]; });
    var ev = evidence || '';
    if (!ev && spans.length) ev = win.text.slice(spans[0][0], spans[0][1]);
    return {
      code: rule.code, key: rule.key, label: rule.label, weight: rule.weight,
      scope: rule.scope, window: wi, spans: gspans, evidence: ev,
      advice: rule.advice, fix: rule.fix
    };
  }

  function posHit(rule, wi, win, spans, evidence) {
    var gspans = spans.map(function (p) { return [win.abs_start + p[0], win.abs_start + p[1]]; });
    var ev = evidence || '';
    if (!ev && spans.length) ev = win.text.slice(spans[0][0], spans[0][1]);
    return {
      code: rule.code, key: rule.key, label: rule.label, weight: rule.weight,
      scope: rule.scope, window: wi, spans: gspans, evidence: ev, advice: rule.advice
    };
  }

  function detectNegatives(text, windows) {
    var hits = [];
    for (var r = 0; r < NEGATIVES.length; r++) {
      var rule = NEGATIVES[r];
      var code = rule.code;
      if (rule.scope === 'window' || rule.scope === 'early') {
        for (var wi = 0; wi < windows.length; wi++) {
          if (code === 'D05' && wi !== 0 && wi !== 1) continue;
          var win = windows[wi];
          if (!win.text) continue;
          var spans = findSpans(win.text, rule.tokens);
          if (!spans.length) continue;
          if (code === 'D04') {
            var chars = spokenChars(win.text);
            if (spans.length < rule.min_hits) continue;
            if (chars <= 0 || spans.length * 1000 < rule.density_per_mille * chars) continue;
          }
          hits.push(negHit(rule, wi, win, spans));
        }
      } else if (rule.scope === 'script') {
        if (code === 'D02') {
          var head = text.slice(0, rule.first_chars);
          if (!head) continue;
          if (hasNumber(head)) continue;
          if (hasAny(head, LEX.concrete_nouns) || hasAny(head, LEX.action_verbs)) continue;
          hits.push(negHit(rule, rule.attr_window, windows[rule.attr_window],
            [[0, head.length]], 0, head));
        } else if (code === 'D03') {
          if (hasAny(text, LEX.conflict)) continue;
          hits.push(negHit(rule, rule.attr_window, windows[rule.attr_window], [],
            null, '全篇无冲突/转折词'));
        } else if (code === 'D06') {
          var n = text.length;
          var tailStart = n - floordiv(n * rule.tail_ratio_per_mille, 1000);
          var tail = text.slice(tailStart);
          if (hasAny(tail, LEX.cta)) continue;
          hits.push(negHit(rule, rule.attr_window, windows[rule.attr_window],
            [[tailStart, n]], 0, tail.trim().slice(0, 40)));
        }
      }
    }
    hits.sort(function (a, b) { return (a.window - b.window) || (a.code < b.code ? -1 : (a.code > b.code ? 1 : 0)); });
    hits.forEach(function (h) { windows[h.window].negatives.push(h); });
    windows.forEach(function (w) {
      var s = 0;
      w.negatives.forEach(function (h) { s += h.weight; });
      w.pen = s;
    });
    return hits;
  }

  function numberSpans(text) {
    var n = text.length;
    for (var i = 0; i < n; i++) {
      var ch = text.charAt(i);
      if (isDigit(ch)) {
        var j = i;
        while (j < n) {
          var c2 = text.charAt(j);
          if (isDigit(c2) || './:%-'.indexOf(c2) >= 0) j++;
          else break;
        }
        return [[i, j]];
      }
      if (CN_DIGITS.indexOf(ch) >= 0) {
        var k = i;
        while (k < n && CN_DIGITS.indexOf(text.charAt(k)) >= 0) k++;
        if (k - i >= 2 || (k < n && CN_UNITS.indexOf(text.charAt(k)) >= 0)) return [[i, k]];
      }
    }
    return [];
  }

  function oneDecimal(v) { return v.toFixed(1); }

  function detectPositives(text, windows, segs) {
    var hits = [];
    for (var r = 0; r < POSITIVES.length; r++) {
      var rule = POSITIVES[r];
      var code = rule.code;
      if (rule.scope === 'window') {
        for (var wi = 0; wi < windows.length; wi++) {
          if (rule.windows.indexOf(wi) < 0) continue;
          var win = windows[wi];
          if (!win.text) continue;
          var spans;
          if (code === 'B02') {
            if (!hasNumber(win.text)) continue;
            spans = numberSpans(win.text);
          } else {
            spans = findSpans(win.text, rule.tokens);
            if (!spans.length) continue;
          }
          hits.push(posHit(rule, wi, win, spans));
        }
      } else if (code === 'B06') {
        var real = segs.filter(function (s) { return s.chars > 0; });
        if (!real.length) continue;
        var total = 0;
        real.forEach(function (s) { total += s.chars; });
        if (total > rule.max_avg_chars * real.length) continue;
        var avg = floordiv(total * 10, real.length) / 10.0;
        hits.push(posHit(rule, rule.attr_window, windows[rule.attr_window], [],
          '平均句长 ' + oneDecimal(avg) + ' 字 / ' + real.length + ' 句'));
      }
    }
    hits.sort(function (a, b) { return (a.window - b.window) || (a.code < b.code ? -1 : (a.code > b.code ? 1 : 0)); });
    hits.forEach(function (h) { windows[h.window].positives.push(h); });
    windows.forEach(function (w) {
      var s = 0;
      w.positives.forEach(function (h) { s += h.weight; });
      w.bo = s;
    });
    return hits;
  }

  // ---------------------------------------------------------------- 逐秒推演
  function simulate(windows, base) {
    windows.forEach(function (win) {
      var mult = SIM.mult_base + SIM.mult_pen * win.pen - SIM.mult_boost * win.bo;
      mult = Math.max(SIM.mult_min, Math.min(SIM.mult_max, mult));
      win.mult = mult;
      var extra = 0;
      if (win.negatives.length) {
        var mx = win.negatives[0].weight;
        win.negatives.forEach(function (h) { if (h.weight > mx) mx = h.weight; });
        extra = mx * SIM.cliff_k;
      }
      win.cliff_extra = extra;
    });

    var curve = [1000];
    var drops = [];
    for (var t = 0; t <= 30; t++) drops.push(0);
    for (var sec = 1; sec <= 30; sec++) {
      var wi = windowOf(sec);
      var win = windows[wi];
      var prevBase = base[sec - 1];
      var d0 = prevBase - base[sec];
      if (d0 < 0) d0 = 0;
      var rel = prevBase > 0 ? floordiv(d0 * 1000, prevBase) : 0;
      var drop = floordiv(curve[curve.length - 1] * rel * win.mult + 500000, 1000000);
      if (sec === win.cliff_sec && win.cliff_extra > 0) drop += win.cliff_extra;
      if (drop < 0) drop = 0;
      var nxt = curve[curve.length - 1] - drop;
      if (nxt < SIM.floor_pm) nxt = SIM.floor_pm;
      curve.push(nxt);
      drops[sec] = curve[curve.length - 2] - curve[curve.length - 1];
    }
    return { curve: curve, drops: drops };
  }

  function windowOf(sec) {
    for (var i = 0; i < WINDOWS.length; i++) {
      if (sec <= WINDOWS[i].t1) return i;
    }
    return WINDOWS.length - 1;
  }

  function locateCliffs(windows, drops) {
    var cliffs = [];
    for (var wi = 0; wi < windows.length; wi++) {
      var win = windows[wi];
      if (!win.negatives.length) continue;
      var worst = win.negatives[0];
      win.negatives.forEach(function (h) { if (h.weight > worst.weight) worst = h; });
      var t = win.cliff_sec;
      var dropPm = drops[t];
      cliffs.push({
        t: t, window: wi, window_label: win.short,
        code: worst.code, label: worst.label, weight: worst.weight,
        drop_pm: dropPm, drop_pp: dropPm / 10.0,
        base_drop_pp: (dropPm - win.cliff_extra) / 10.0,
        extra_pp: win.cliff_extra / 10.0,
        mult: win.mult, pen: win.pen, bo: win.bo,
        reason: worst.advice, fix: worst.fix
      });
    }
    return cliffs;
  }

  // ---------------------------------------------------------------- 汇总
  function winPublic(win) {
    return {
      key: win.key, label: win.label, short: win.short,
      t0: win.t0, t1: win.t1, cliff_sec: win.cliff_sec, goal: win.goal,
      text: win.text, abs_start: win.abs_start, abs_end: win.abs_end,
      segs: win.segs, dur_cs: win.dur_cs,
      negatives: win.negatives, positives: win.positives,
      pen: win.pen, bo: win.bo, mult: win.mult, cliff_extra: win.cliff_extra
    };
  }

  function summaryText(label, quality, cliffs, plat) {
    var head;
    if (!cliffs.length) {
      head = '未命中 6 类流失信号';
    } else {
      var worst = cliffs[0];
      cliffs.forEach(function (c) { if (c.weight > worst.weight) worst = c; });
      head = '最重的一次断崖在 ' + oneDecimal(worst.t * 1.0) + 's（' + worst.code + '：'
        + worst.label + '），单秒掉 ' + oneDecimal(worst.drop_pp) + 'pp';
    }
    var verdict = label === 'high' ? '高留存' : '低留存';
    return verdict + ' 综合 ' + Math.round(quality) + ' 分（' + plat + '口径）。' + head + '。';
  }

  function analyze(text, platformKey) {
    var src = text || '';
    var plat = PLAT[platformKey] || RULES.platforms[0];
    var base = plat.curve;

    var segs = splitSegments(src);
    var windows = buildWindows(src, segs);
    var negs = detectNegatives(src, windows);
    var poss = detectPositives(src, windows, segs);
    var sim = simulate(windows, base);
    var curve = sim.curve;
    var cliffs = locateCliffs(windows, sim.drops);

    var penTotal = 0, boTotal = 0, net = 0;
    negs.forEach(function (h) { penTotal += h.weight; });
    poss.forEach(function (h) { boTotal += h.weight; });
    windows.forEach(function (w) { net += w.bo - w.pen; });
    var hook = clamp(SCORE.base + floordiv(net * SCORE.k_num, SCORE.k_den), 0, 100);

    var r3 = curve[3], r8 = curve[8], r15 = curve[15], r30 = curve[30];
    var b3 = base[3] ? base[3] : 1;
    var idx = Math.min(SCORE.idx_cap, floordiv(r3 * 100, b3));
    var adj = floordiv((idx - SCORE.idx_ref) * SCORE.adj_num, SCORE.adj_den);
    var quality = clamp(hook + adj, 0, 100);
    var label = quality >= SCORE.high_cut ? 'high' : 'low';

    var sumPm = 0;
    for (var t = 1; t <= 30; t++) sumPm += curve[t];
    var effRate = sumPm / 30000.0;
    var imp = 100000;
    var effVv = (imp * sumPm) / 30000.0;
    var rev = effVv * plat.rev_per_1k / 1000.0;
    var adRev = effVv * plat.cpm / 1000.0;
    var realSegs = segs.filter(function (s) { return s.chars > 0; });
    var totalCs = realSegs.length
      ? realSegs[realSegs.length - 1].start_cs + realSegs[realSegs.length - 1].dur_cs : 0;

    var marks = [];
    negs.forEach(function (h) {
      h.spans.forEach(function (p) {
        marks.push({ s: p[0], e: p[1], kind: 'neg', code: h.code, label: h.label });
      });
    });
    poss.forEach(function (h) {
      h.spans.forEach(function (p) {
        marks.push({ s: p[0], e: p[1], kind: 'pos', code: h.code, label: h.label });
      });
    });
    marks.sort(function (a, b) {
      return (a.s - b.s) || (b.e - a.e) || (a.kind < b.kind ? -1 : (a.kind > b.kind ? 1 : 0));
    });

    return {
      text: src,
      text_len: src.length,
      platform: {
        key: plat.key, label: plat.label, short: plat.short, note: plat.note,
        rev_per_1k: plat.rev_per_1k, cpm: plat.cpm
      },
      segments: segs.map(function (s) {
        return { s: s.s, e: s.e, chars: s.chars, dur_cs: s.dur_cs,
                 start_cs: s.start_cs, window: s.window };
      }),
      windows: windows.map(winPublic),
      negatives: negs,
      positives: poss,
      marks: marks,
      baseline_pm: base,
      retention_pm: curve,
      retention: curve.map(function (v) { return v / 1000.0; }),
      cliffs: cliffs,
      metrics: {
        retention_3s: r3 / 1000.0, retention_8s: r8 / 1000.0,
        retention_15s: r15 / 1000.0, completion_30s: r30 / 1000.0,
        baseline_3s: base[3] / 1000.0, baseline_15s: base[15] / 1000.0,
        baseline_30s: base[30] / 1000.0,
        avg_watch_sec: sumPm / 1000.0, eff_vv_rate: effRate, sum_pm: sumPm,
        sentences: realSegs.length, duration_sec: totalCs / 100.0
      },
      scores: {
        hook: hook, retention_index: idx, quality: quality, label: label,
        pen_total: penTotal, bo_total: boTotal, net: net
      },
      revenue: {
        impressions: imp, eff_vv: effVv, rev: rev, ad_rev: adRev,
        rev_per_1k: plat.rev_per_1k, cpm: plat.cpm
      },
      summary: summaryText(label, quality, cliffs, plat.short)
    };
  }

  // ---------------------------------------------------------------- 改造器
  function cnToInt(s) {
    var total = 0, section = 0, number = 0;
    for (var i = 0; i < s.length; i++) {
      var ch = s.charAt(i);
      if (CN_DIGIT_VAL.hasOwnProperty(ch)) {
        number = CN_DIGIT_VAL[ch];
      } else if (CN_UNIT_VAL.hasOwnProperty(ch)) {
        if (number === 0) number = 1;
        section += number * CN_UNIT_VAL[ch];
        number = 0;
      } else if (CN_BIG_VAL.hasOwnProperty(ch)) {
        section = (section + number) * CN_BIG_VAL[ch];
        total += section;
        section = 0;
        number = 0;
      }
    }
    return total + section + number;
  }

  function unitAfter(text, j) {
    var n = text.length;
    var k = j;
    while (k < n && WHITESPACE.indexOf(text.charAt(k)) >= 0) k++;
    var out = '';
    while (k < n && out.length < 2 && UNIT_CHARS.indexOf(text.charAt(k)) >= 0) {
      out += text.charAt(k);
      k++;
    }
    return out;
  }

  function extractNumbers(text) {
    var out = [];
    var n = text.length;
    var i = 0;
    while (i < n) {
      var ch = text.charAt(i);
      if (isDigit(ch)) {
        var j = i;
        while (j < n) {
          var c2 = text.charAt(j);
          if (isDigit(c2) || './:%-'.indexOf(c2) >= 0) j++;
          else break;
        }
        var raw = text.slice(i, j);
        var digits = '';
        for (var k = 0; k < raw.length; k++) {
          if (isDigit(raw.charAt(k))) digits += raw.charAt(k);
        }
        if (!digits) { i = j; continue; }
        out.push({ value: parseInt(digits.slice(0, 9), 10), raw: raw,
                   unit: unitAfter(text, j), strong: true, s: i, e: j });
        out[out.length - 1].strong = !isYear(out[out.length - 1].value, out[out.length - 1].unit);
        i = j;
        continue;
      }
      if (CN_DIGITS.indexOf(ch) >= 0) {
        var m = i;
        while (m < n && CN_DIGITS.indexOf(text.charAt(m)) >= 0) m++;
        var raw2 = text.slice(i, m);
        var val = cnToInt(raw2);
        if (val > 0) {
          var unit = unitAfter(text, m);
          out.push({ value: val, raw: raw2, unit: unit,
                     strong: ((unit.length > 0) || val >= 10) && !isYear(val, unit), s: i, e: m });
        }
        i = m;
        continue;
      }
      i++;
    }
    return out;
  }

  function isYear(value, unit) {
    return unit.charAt(0) === '年' && value >= 1900 && value <= 2100;
  }

  function biggestNumber(text) {
    var nums = extractNumbers(text).filter(function (n) { return n.strong; });
    if (!nums.length) return null;
    var best = nums[0];
    nums.forEach(function (it) { if (it.value > best.value) best = it; });
    return best;
  }

  function segTexts(text) {
    return splitSegments(text).filter(function (s) { return s.chars > 0; });
  }

  function pickConflictSentence(text) {
    var best = null, bestScore = -1;
    segTexts(text).forEach(function (seg) {
      var body = seg.text;
      var score = 0;
      score += 2 * countHits(body, LEX.conflict);
      score += hasNumber(body) ? 3 : 0;
      score += 2 * countHits(body, POS_BY_CODE.B03.tokens);
      if (score > bestScore) { bestScore = score; best = seg; }
    });
    if (best === null || bestScore <= 0) {
      var segs = segTexts(text);
      return segs.length ? segs[0] : null;
    }
    return best;
  }

  function pickObject(text) {
    var bestPos = -1, bestWord = '';
    for (var i = 0; i < RULES.object_nouns.length; i++) {
      var word = RULES.object_nouns[i];
      var p = text.indexOf(word);
      if (p >= 0 && (bestPos < 0 || p < bestPos || (p === bestPos && word.length > bestWord.length))) {
        bestPos = p;
        bestWord = word;
      }
    }
    if (bestWord) return bestWord;
    var num = biggestNumber(text);
    if (num) return (num.raw + num.unit).slice(0, 8);
    return '这件事';
  }

  function pickIdentity(text) {
    var found = '', pos = -1;
    for (var i = 0; i < RULES.identity_tokens.length; i++) {
      var tok = RULES.identity_tokens[i];
      var p = text.indexOf(tok);
      if (p >= 0 && (pos < 0 || p < pos)) { pos = p; found = tok; }
    }
    var pair = RULES.identity_pairs[text.length % RULES.identity_pairs.length];
    if (found) {
      for (var j = 0; j < RULES.identity_pairs.length; j++) {
        if (RULES.identity_pairs[j][0] === found) return RULES.identity_pairs[j];
      }
      return [found, pair[1]];
    }
    return pair;
  }

  function metricOf(unit, raw) {
    if (unit && MONEY_UNITS.indexOf(unit.charAt(0)) >= 0) return RULES.metric_words.money;
    if (raw && '万亿'.indexOf(raw.charAt(raw.length - 1)) >= 0) return RULES.metric_words.money;
    if (unit && TIME_UNITS.indexOf(unit.charAt(0)) >= 0) return RULES.metric_words.time;
    return RULES.metric_words.count;
  }

  function stripLead(text, dropFirst) {
    var body = text;
    if (dropFirst) {
      var segs = segTexts(text);
      if (segs.length) body = text.slice(segs[0].e);
    }
    body = body.trim();
    if (body.length <= MAX_BODY_CHARS) return body;
    var idx = -1;
    var limit = Math.min(MAX_BODY_CHARS, body.length);
    for (var i = limit - 1; i >= 0; i--) {
      if (SENT_END.indexOf(body.charAt(i)) >= 0) { idx = i; break; }
    }
    if (idx >= 0) return body.slice(0, idx + 1).trim();
    return body.slice(0, MAX_BODY_CHARS).trim();
  }

  function buildHook(text, base, code) {
    var w0 = base.windows[0];
    var dropFirst = w0.negatives.some(function (h) { return h.code === 'D01' || h.code === 'D02'; });
    var meta = { drop_first: dropFirst };

    if (code === 'A') {
      var seg = pickConflictSentence(text);
      var line = seg ? seg.text.trim() : '结局先给你：我赢了。';
      var body = text;
      if (seg !== null) body = text.slice(0, seg.s) + text.slice(seg.e);
      meta.source = line;
      return { hook: line, body: stripLead(body, dropFirst), meta: meta };
    }
    if (code === 'B') {
      var obj = pickObject(text);
      var twist = RULES.twists[text.length % RULES.twists.length];
      meta.source = obj;
      return { hook: '为什么' + obj + '，反而' + twist + '？', body: stripLead(text, dropFirst), meta: meta };
    }
    if (code === 'C') {
      var num = biggestNumber(text);
      var hook;
      if (num === null) {
        hook = '我花了 3000 块买了个教训，今天一次说清。';
        meta.source = '3000 块';
      } else {
        hook = num.raw + num.unit + '，我' + metricOf(num.unit, num.raw) + '，今天一次说清。';
        meta.source = num.raw + num.unit;
      }
      return { hook: hook, body: stripLead(text, dropFirst), meta: meta };
    }
    var pair = pickIdentity(text);
    meta.source = pair[0];
    return { hook: pair[0] + '，' + pair[1] + '。', body: stripLead(text, dropFirst), meta: meta };
  }

  function snapshot(res) {
    return {
      retention_pm: res.retention_pm,
      retention_3s: res.metrics.retention_3s,
      retention_15s: res.metrics.retention_15s,
      completion_30s: res.metrics.completion_30s,
      quality: res.scores.quality, hook: res.scores.hook, label: res.scores.label,
      eff_vv_rate: res.metrics.eff_vv_rate,
      eff_vv: res.revenue.eff_vv, rev: res.revenue.rev, ad_rev: res.revenue.ad_rev,
      cliffs: res.cliffs.map(function (c) { return c.code; })
    };
  }

  function remixOne(text, code, platformKey) {
    var strat = null;
    for (var i = 0; i < REMIX.length; i++) if (REMIX[i].code === code) strat = REMIX[i];
    if (strat === null) { strat = REMIX[0]; code = strat.code; }

    var base = analyze(text, platformKey);
    var built = buildHook(text, base, code);
    var newText = built.body ? (built.hook + '\n' + built.body).trim() : built.hook;
    var after = analyze(newText, platformKey);

    var b3 = base.retention_pm[3], b15 = base.retention_pm[15], b30 = base.retention_pm[30];
    var a3 = after.retention_pm[3], a15 = after.retention_pm[15], a30 = after.retention_pm[30];

    var gains = {
      d3_pp: (a3 - b3) / 10.0,
      d15_pp: (a15 - b15) / 10.0,
      d30_pp: (a30 - b30) / 10.0,
      d_eff_vv_rate: after.metrics.eff_vv_rate - base.metrics.eff_vv_rate,
      d_eff_vv: after.revenue.eff_vv - base.revenue.eff_vv,
      d_rev: after.revenue.rev - base.revenue.rev,
      d_ad_rev: after.revenue.ad_rev - base.revenue.ad_rev,
      d_hook: after.scores.hook - base.scores.hook,
      d_quality: after.scores.quality - base.scores.quality,
      label_before: base.scores.label,
      label_after: after.scores.label
    };

    return {
      code: code, key: strat.key, label: strat.label, short: strat.short,
      tagline: strat.tagline, why: strat.why, steps: strat.steps.slice(),
      hook: built.hook, text: newText, meta: built.meta,
      before: snapshot(base), after: snapshot(after), gains: gains,
      platform: base.platform
    };
  }

  function remixAll(text, platformKey) {
    var variants = REMIX.map(function (s) { return remixOne(text, s.code, platformKey); });
    var best = variants[0];
    variants.forEach(function (v) { if (v.gains.d3_pp > best.gains.d3_pp) best = v; });
    return {
      variants: variants, best: best.code, best_label: best.label,
      platform: best.platform, baseline: variants[0].before
    };
  }

  // ---------------------------------------------------------------- 分镜
  function fill(tpl, values) {
    var out = tpl;
    SB.prompt_keys.forEach(function (key) {
      out = out.split('{' + key + '}').join(values[key] || '');
    });
    return out;
  }

  function tenths(cs) { return floordiv(cs, 10); }

  function fmtSec(cs) {
    var t = tenths(cs);
    return floordiv(t, 10) + '.' + (t % 10);
  }

  function fmtDur(cs) {
    var t = tenths(cs);
    if (t <= 0) return '1.0';
    return floordiv(t, 10) + '.' + (t % 10);
  }

  function cleanText(text, limit) {
    var s = text.trim();
    while (s.length && (PUNCT.indexOf(s.charAt(0)) >= 0 || WHITESPACE.indexOf(s.charAt(0)) >= 0)) {
      s = s.slice(1);
    }
    s = s.split('\n').join(' ').trim();
    while (s.length && PUNCT.indexOf(s.charAt(s.length - 1)) >= 0) s = s.slice(0, s.length - 1);
    if (s.length > limit) s = s.slice(0, limit);
    return s;
  }

  function charTime(segs, off, isEnd) {
    if (!segs.length) return 0;
    for (var i = 0; i < segs.length; i++) {
      var seg = segs[i];
      if (seg.s <= off && off < seg.e) {
        var span = seg.e - seg.s;
        if (span <= 0) return seg.start_cs;
        return seg.start_cs + floordiv((off - seg.s) * seg.dur_cs, span);
      }
      if (isEnd && seg.e === off) return seg.end_cs;
    }
    if (off <= segs[0].s) return 0;
    return segs[segs.length - 1].end_cs;
  }

  function groupRanges(text, segs) {
    var buckets = [];
    for (var w = 0; w < WINDOWS.length; w++) buckets.push([]);
    segs.forEach(function (seg) { buckets[seg.window].push(seg); });
    var ranges = [];
    buckets.forEach(function (items) {
      if (items.length) ranges.push({ s: items[0].s, e: items[items.length - 1].e });
    });

    var guard = 0;
    while (ranges.length < SB.shot_max && guard < 12) {
      guard++;
      var best = -1, bestLen = 0;
      for (var i = 0; i < ranges.length; i++) {
        var ln = ranges[i].e - ranges[i].s;
        if (ln >= 24 && ln > bestLen) { bestLen = ln; best = i; }
      }
      if (best < 0) break;
      var r = ranges[best];
      var mid = floordiv(r.s + r.e, 2);
      var cut = -1;
      for (var i2 = mid; i2 < Math.min(r.e, mid + 24); i2++) {
        if (SENT_END.indexOf(text.charAt(i2)) >= 0) { cut = i2 + 1; break; }
      }
      if (cut < 0) {
        for (var i3 = mid; i3 > Math.max(r.s, mid - 24); i3--) {
          if (SENT_END.indexOf(text.charAt(i3)) >= 0) { cut = i3 + 1; break; }
        }
      }
      if (cut < 0) cut = mid;
      if (cut <= r.s || cut >= r.e) break;
      ranges.splice(best, 1, { s: r.s, e: cut }, { s: cut, e: r.e });
    }

    while (ranges.length > SB.shot_max) {
      var merged = { s: ranges[ranges.length - 2].s, e: ranges[ranges.length - 1].e };
      ranges.splice(ranges.length - 2, 2, merged);
    }

    ranges.forEach(function (r2) {
      r2.t0_cs = charTime(segs, r2.s, false);
      r2.t1_cs = charTime(segs, r2.e, true);
      if (r2.t1_cs <= r2.t0_cs) r2.t1_cs = r2.t0_cs + 100;
    });
    return ranges;
  }

  function pickMood(body) {
    var order = ['B01', 'B02', 'B04', 'B05'];
    var ok = {
      B01: hasAny(body, LEX.conflict),
      B02: hasNumber(body),
      B04: hasAny(body, POS_BY_CODE.B04.tokens),
      B05: hasAny(body, POS_BY_CODE.B05.tokens)
    };
    for (var i = 0; i < order.length; i++) {
      if (!ok[order[i]]) continue;
      for (var j = 0; j < SB.mood_rules.length; j++) {
        if (SB.mood_rules[j].code === order[i]) return SB.mood_rules[j];
      }
    }
    return SB.mood_default;
  }

  function subjectOf(text) {
    var s = text.trim();
    while (s.length && (PUNCT.indexOf(s.charAt(0)) >= 0 || WHITESPACE.indexOf(s.charAt(0)) >= 0)) {
      s = s.slice(1);
    }
    s = s.split('\n').join(' ');
    var cut = s.length;
    var first = -1;
    for (var i = 0; i < s.length; i++) {
      if (RULES.config.clause_end.indexOf(s.charAt(i)) >= 0) {
        if (first < 0) first = i;
        if (i >= 5) { cut = i; break; }
      }
    }
    if (cut === s.length && first >= 0) cut = first;
    s = s.slice(0, cut).trim();
    while (s.length && PUNCT.indexOf(s.charAt(s.length - 1)) >= 0) s = s.slice(0, s.length - 1);
    if (s.length > RULES.config.subject_max) s = s.slice(0, RULES.config.subject_max);
    return s;
  }

  function compileStoryboard(text, platformKey) {
    var src = text || '';
    var res = analyze(src, platformKey);
    var segs = annotateSegments(splitSegments(src));
    var ranges = groupRanges(src, segs);
    var seq = RULES.config.shot_sequence;

    var shots = ranges.map(function (r, i) {
      var bodyRaw = src.slice(r.s, r.e);
      var line = cleanText(bodyRaw, 60);
      var tplIdx = i < seq.length ? seq[i] : SB.templates.length - 1;
      var tpl = SB.templates[tplIdx];
      var mood = pickMood(bodyRaw);
      var subject = subjectOf(bodyRaw) || '空镜';
      var dur = fmtDur(r.t1_cs - r.t0_cs);
      var values = {
        size: tpl.size, camera: tpl.camera, size_en: tpl.size_en, camera_en: tpl.camera_en,
        subject: subject, mood: mood.zh, mood_en: mood.en,
        light: mood.light_zh, light_en: mood.light_en, dur: dur
      };
      return {
        idx: i + 1,
        t0: fmtSec(r.t0_cs), t1: fmtSec(r.t1_cs),
        time_label: fmtSec(r.t0_cs) + '–' + fmtSec(r.t1_cs) + 's',
        dur: dur, size: tpl.size, camera: tpl.camera, subject: subject,
        line: line, sfx: tpl.sfx, mood: mood.zh,
        prompt_zh: fill(tpl.zh, values), prompt_en: fill(tpl.en, values)
      };
    });

    var zh = shots.map(function (s) {
      return '镜 ' + s.idx + '｜' + s.time_label + '｜' + s.size + ' ' + s.camera + '\n' + s.prompt_zh;
    }).join('\n\n');
    var en = shots.map(function (s) {
      return 'Shot ' + s.idx + ' | ' + s.time_label + ' | ' + s.size + '\n' + s.prompt_en;
    }).join('\n\n');

    return {
      shots: shots, n: shots.length, platform: res.platform, score: res.scores,
      total_sec: ranges.length ? fmtSec(ranges[ranges.length - 1].t1_cs) : '0.0',
      prompt_zh: zh, prompt_en: en,
      tool: { name: '可灵 / 即梦 / Sora', ratio: '9:16',
              note: '逐镜复制即可；同一条视频请固定同一 seed 与同一主体描述，否则镜头之间会换人。' }
    };
  }

  function ruleCatalog() {
    return {
      negatives: NEGATIVES.map(function (r) {
        return { code: r.code, label: r.label, weight: r.weight, scope: r.scope,
                 advice: r.advice, fix: r.fix, token_count: r.tokens.length };
      }),
      positives: POSITIVES.map(function (r) {
        return { code: r.code, label: r.label, weight: r.weight, scope: r.scope,
                 advice: r.advice, token_count: r.tokens.length };
      }),
      windows: WINDOWS.map(function (w) { return { key: w.key, label: w.label, goal: w.goal }; }),
      sim: SIM, score: SCORE
    };
  }

  return {
    version: RULES.version,
    RULES: RULES,
    analyze: analyze,
    remixOne: remixOne,
    remixAll: remixAll,
    storyboard: compileStoryboard,
    ruleCatalog: ruleCatalog,
    // 供页面直接复用的纯函数
    splitSegments: splitSegments,
    annotateSegments: annotateSegments,
    hasNumber: hasNumber,
    findSpans: findSpans,
    platforms: RULES.platforms,
    windows: WINDOWS
  };
}));
