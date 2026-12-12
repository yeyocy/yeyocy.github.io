/* 去 AI 味话术诊断的 JS 同构引擎。
 *
 * 与 radar/ai_smell.py 逐条对齐：同一个输入必须得到同一个 score / parts / hits / rewrite。
 * 词库不在这里手抄——全部来自 `web/rules_data.js`（由 tools/build_bundle.py 从 Python 导出），
 * 所以「改词库」只有一处入口，两边不可能走散。
 *
 * 加载顺序：rules_data.js → smell_engine.js → xray_engine.js
 * 在 Node 里 require 也可以（tools/parity_check.js 就是这么用的）。
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory(require('./rules_data.js'));
  } else {
    root.SmellEngine = factory(root.__OR_RULES__);
  }
}(typeof self !== 'undefined' ? self : this, function (RULES) {
  'use strict';

  if (!RULES) throw new Error('rules_data.js 没有先加载');

  var R = RULES.smell;
  var BUZZ = R.buzzwords;            // [[term, penalty, why], ...] 保持 Python 的插入顺序
  var TEMPLATE = R.template_phrases; // [[pattern, penalty, why], ...]
  var STRUCT = R.struct_patterns;
  var JD_JARGON = R.jd_jargon;
  var SELF_PRAISE = R.self_praise;
  var PLAIN = R.plain_map;           // [[term, plain], ...]
  var REWRITE = R.rewrite_rules;     // [[pattern, repl, label], ...]
  var LEVELS = R.levels;
  var TOOLS = R.concrete_tools;
  var REPEAT_SALUTE = R.repeat_salute;
  var TEACHER = R.teacher;
  var QUANTITY = new RegExp(R.quantity);

  // ---------------------------------------------------------------- 基础工具
  function roundHalfUp(x) { return x >= 0 ? Math.floor(x + 0.5) : -Math.floor(-x + 0.5); }

  function escapeReg(s) { return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'); }

  function find(text, pattern) {
    var out = [];
    var re = new RegExp(pattern, 'gm');
    var m;
    while ((m = re.exec(text)) !== null) {
      if (m[0].length === 0) { re.lastIndex += 1; continue; }
      out.push([m.index, m.index + m[0].length]);
    }
    return out;
  }

  function stripChars(s, chars) {
    var set = {};
    for (var i = 0; i < chars.length; i++) set[chars[i]] = 1;
    var a = 0, b = s.length;
    while (a < b && set[s[a]]) a++;
    while (b > a && set[s[b - 1]]) b--;
    return s.slice(a, b);
  }

  function sub1(text, pattern, repl, flags) {
    // Python re.sub 的全量替换（repl 为字符串时，纯字面替换，不解析 $1 之类）
    return text.replace(new RegExp(pattern, flags || 'gm'), function () { return repl; });
  }

  function countOf(hay, needle) {
    if (!needle) return 0;
    var n = 0, i = 0;
    while (true) {
      var j = hay.indexOf(needle, i);
      if (j < 0) break;
      n++; i = j + needle.length;
    }
    return n;
  }

  function bigrams(text) {
    var s = text.replace(/[^\u4e00-\u9fa5A-Za-z0-9]/g, '');
    var set = {};
    for (var i = 0; i < s.length - 1; i++) set[s.substr(i, 2)] = 1;
    return set;
  }

  function echoRatio(text, jd) {
    if (!jd) return 0;
    var t = bigrams(text);
    var keys = Object.keys(t);
    if (!keys.length) return 0;
    var j = bigrams(jd);
    var hit = 0;
    for (var i = 0; i < keys.length; i++) if (j[keys[i]]) hit++;
    return roundHalfUp(hit / keys.length * 10000) / 10000;
  }

  // ---------------------------------------------------------------- 打分主体
  function diagnose(text, jd) {
    var src = text || '';
    jd = jd || '';
    var low = src.toLowerCase();
    var hits = [];
    var parts = { buzz: 0, structure: 0, echo: 0, salute: 0, empty: 0, length: 0 };
    var i, spans, add, sp, term, pen, why;

    // -- buzz 第一层：套话词库
    for (i = 0; i < BUZZ.length; i++) {
      term = BUZZ[i][0]; pen = BUZZ[i][1]; why = BUZZ[i][2];
      spans = find(src, escapeReg(term));
      if (!spans.length) continue;
      var take = pen <= 5 ? 1 : spans.length;
      add = Math.min(pen * take, 24);
      parts.buzz += add;
      hits.push({ part: 'buzz', term: term, spans: spans, penalty: add, why: why,
                  suggest: plainOf(term) });
    }
    // -- buzz 第二层：整句模板骨架
    for (i = 0; i < TEMPLATE.length; i++) {
      pen = TEMPLATE[i][1]; why = TEMPLATE[i][2];
      spans = find(src, TEMPLATE[i][0]);
      if (!spans.length) continue;
      add = Math.min(pen * spans.length, 16);
      parts.buzz += add;
      hits.push({ part: 'buzz', term: '模板句：「' + src.slice(spans[0][0], spans[0][1]) + '」',
                  spans: spans, penalty: add, why: why,
                  suggest: '这句整句拿掉，换成你做过的具体一件事' });
    }

    // -- structure
    for (i = 0; i < STRUCT.length; i++) {
      sp = STRUCT[i];
      spans = find(src, sp.re);
      if (!spans.length) continue;
      add = Math.min(sp.per * spans.length, sp.cap);
      if (sp.key === 'numbered' && spans.length < 2) add = Math.min(add, 5);
      parts.structure += add;
      hits.push({ part: 'structure', term: sp.label, spans: spans, penalty: add, why: sp.why,
                  suggest: '拆成两三句自然的话，把分点变成一个具体的例子' });
    }
    var longSent = find(src, '[^。！？!?\\n]{55,}');
    if (longSent.length) {
      add = Math.min(6 * longSent.length, 10);
      parts.structure += add;
      hits.push({ part: 'structure', term: '超长句（>55 字不断句）', spans: longSent.slice(0, 3),
                  penalty: add, why: '手机上超过三行不换气，读到一半就滑走了',
                  suggest: '在「但是 / 所以 / 结果」处断开，一句一个信息' });
    }

    // -- echo
    if (jd) {
      var r = echoRatio(src, jd);
      add = 0;
      if (r > 0.30) add = Math.min(30, roundHalfUp((r - 0.30) / 0.70 * 30));
      if (add) {
        parts.echo += add;
        hits.push({ part: 'echo', term: '与 JD 原文重合 ' + roundHalfUp(r * 100) + '%', spans: [],
                    penalty: add, why: '整句复读岗位要求 = 把 HR 自己写的话还给他',
                    suggest: '改成「我做过 X，结果是 Y」，让重合的只有技能名' });
      }
    } else {
      var jar = 0;
      for (i = 0; i < JD_JARGON.length; i++) {
        spans = find(src, JD_JARGON[i][0]);
        if (!spans.length) continue;
        add = JD_JARGON[i][1] * Math.min(spans.length, 2);
        jar += add;
        hits.push({ part: 'echo', term: 'JD 腔：「' + src.slice(spans[0][0], spans[0][1]) + '」',
                    spans: spans, penalty: add, why: JD_JARGON[i][2],
                    suggest: '把要求改成你做过的动作' });
      }
      if (jar) parts.echo += Math.min(jar, 20);
    }

    // -- salute
    var rep = find(src, REPEAT_SALUTE);
    if (rep.length >= 2) {
      add = Math.min(8 * (rep.length - 1), 20);
      parts.salute += add;
      hits.push({ part: 'salute', term: '每轮都喊「老师好」（' + rep.length + ' 次）', spans: rep.slice(0, 4),
                  penalty: add, why: '已经聊上了还每句都喊老师好，等于把对话重置回第一次',
                  suggest: '第一句问好后就直接说事，后面的回复不用再喊' });
    }
    var teachers = find(src, TEACHER);
    if (teachers.length >= 2) {
      add = Math.min(4 * (teachers.length - 1), 10);
      parts.salute += add;
      hits.push({ part: 'salute', term: '重复称呼「XX老师」（' + teachers.length + ' 次）',
                  spans: teachers.slice(0, 4), penalty: add,
                  why: '同一个称呼在一段话里出现三次以上，像客服话术',
                  suggest: '一段话里叫一次就够' });
    }

    // -- empty
    if (!QUANTITY.test(src)) {
      parts.empty += 8;
      hits.push({ part: 'empty', term: '没有任何数量', spans: [], penalty: 8,
                  why: '没有数量就没有证据，HR 无法判断你说的是真是假',
                  suggest: '补一个数量：做过多长时间、多少条、提升了多少' });
    }
    var hasTool = false;
    for (i = 0; i < TOOLS.length; i++) if (low.indexOf(TOOLS[i].toLowerCase()) >= 0) { hasTool = true; break; }
    if (!hasTool) {
      parts.empty += 6;
      hits.push({ part: 'empty', term: '没有具体工具 / 作品名', spans: [], penalty: 6,
                  why: '具体名词是可信度的来源，比形容词有用得多',
                  suggest: '写上你用的工具或做出来的东西（Excel / Figma / 一份 XX 表）' });
    }
    for (i = 0; i < SELF_PRAISE.length; i++) {
      spans = find(src, SELF_PRAISE[i][0]);
      if (!spans.length) continue;
      add = Math.min(SELF_PRAISE[i][1] * spans.length, 10);
      parts.empty += add;
      hits.push({ part: 'empty', term: '自我评价形容词', spans: spans, penalty: add,
                  why: '「认真负责」这类词人人都会写，写它等于不写',
                  suggest: '换成一件能证明它的小事' });
    }

    // -- length
    var n = src.replace(/\s/g, '').length;
    if (n > 400) {
      parts.length += 8;
      hits.push({ part: 'length', term: '打招呼写了 ' + n + ' 字', spans: [], penalty: 8,
                  why: 'BOSS / 邮件里超过 200 字基本没人读完',
                  suggest: '压到 120 字以内：一句身份 + 一句证据 + 一句提问' });
    } else if (n > 0 && n < 12) {
      parts.length += 6;
      hits.push({ part: 'length', term: '只有 ' + n + ' 字', spans: [], penalty: 6,
                  why: '太短等于没投，HR 无法判断你和别人的区别',
                  suggest: '至少说清：投什么岗 + 你做过什么 + 想问什么' });
    }

    var total = Math.min(100, parts.buzz + parts.structure + parts.echo + parts.salute + parts.empty + parts.length);
    var boost = 1 + Math.min(0.5, Math.max(0, (120 - n) / 240));
    var final = Math.min(100, roundHalfUp(total * boost));
    var level = LEVELS[LEVELS.length - 1];
    for (i = 0; i < LEVELS.length; i++) {
      if (final >= LEVELS[i].lo && final <= LEVELS[i].hi) { level = LEVELS[i]; break; }
    }

    hits.sort(function (a, b) { return b.penalty - a.penalty; });

    return {
      text: src, score: final, raw_score: total,
      boost: roundHalfUp(boost * 1000) / 1000,
      level: level.name, level_range: [level.lo, level.hi], advice: level.advice, color: level.color,
      parts: parts, hits: hits, chars: n,
      echo_ratio: jd ? echoRatio(src, jd) : 0,
      rewrite: rewrite(src, jd)
    };
  }

  function plainOf(term) {
    for (var i = 0; i < PLAIN.length; i++) if (PLAIN[i][0] === term) return PLAIN[i][1];
    return '';
  }

  // ---------------------------------------------------------------- 改写
  function clean(src, changes) {
    var out = src;
    for (var i = 0; i < REWRITE.length; i++) {
      var pat = REWRITE[i][0], repl = REWRITE[i][1], label = REWRITE[i][2];
      if (new RegExp(pat).test(out)) {
        out = out.replace(new RegExp(pat, 'g'), function () { return repl; });
        changes.push({ from: label, to: repl || '（删除）' });
      }
    }
    for (var k = 0; k < PLAIN.length; k++) {
      var term = PLAIN[k][0], plain = PLAIN[k][1];
      if (out.indexOf(term) >= 0) {
        var before = out;
        out = out.split(term).join(plain);
        if (out !== before) changes.push({ from: term, to: plain || '（删除）' });
      }
    }

    var counter = 0;
    var repCount = find(out, REPEAT_SALUTE).length;
    if (repCount >= 2) {
      out = out.replace(new RegExp(REPEAT_SALUTE, 'g'), function (m) {
        counter += 1;
        return counter === 1 ? m : '';
      });
      changes.push({ from: '重复「老师好」', to: '只保留第一次问好' });
    }
    out = sub1(out, '(您好|你好)[，,]?\\s*(您好|你好)[，,]?', '您好，');

    if (find(out, '(^|[；;\\n])\\s*[1-9][.、)）]\\s*\\S').length) {
      var items = out.split(/(^|[；;\n])\s*[1-9][.、)）]\s*/m);
      var kept = [];
      for (var q = 0; q < items.length; q++) {
        var t = stripChars(items[q], ' \n；;。');
        if (t) kept.push(t);
      }
      if (kept.length) {
        out = kept.slice(0, 3).join('，');
        changes.push({ from: '1.2.3. 分点结构', to: '连成一句话' });
      }
    }
    if (out.indexOf('首先') >= 0 || out.indexOf('其次') >= 0) {
      out = out.replace(new RegExp('[，,]?\\s*(首先|其次|再次|最后)[，,]?', 'g'), function (m, w) {
        return w === '最后' ? '，另外，' : '，';
      });
      changes.push({ from: '首先/其次/最后', to: '直接说事' });
    }

    out = out.replace(/[ \t]+/g, ' ');
    out = out.replace(/\n{2,}/g, '\n');
    out = out.split('。，').join('。').split('，。').join('。').split('，,').join('，');
    out = out.replace(/([，,、；;])\s*([，,、；;。])+/g, '$1');
    out = out.replace(/[，,]+\s*([！!？?])/g, '$1');
    out = out.replace(/^[，,、；;。！!\s]+/, '');
    out = out.replace(/[，,、；;]\s*(。)/g, '$1');
    out = out.replace(/(我|本人)\s*[、，]\s*/g, '');
    out = out.replace(/[（(]\s*[)）]/g, '');
    out = out.replace(/(^|[。！？])\s*(谢谢|感谢)[。！]?$/g, '');
    return stripChars(out, ' ，,、；;。\n');
  }

  function extractFacts(src) {
    var clauses = src.split(/[。；;！!？?\n]/);
    var facts = [];
    for (var i = 0; i < clauses.length; i++) {
      var c = stripChars(clauses[i], ' ，,、；;。！!\n\t');
      if (c.length < 8) continue;
      c = c.replace(/^\s*[0-9]+[.、)）]\s*/, '');
      c = c.replace(/^(您好|你好|老师好|老师您好|尊敬的[^，,：:]{0,8})[，,：:]?\s*/, '');
      if (!c || c.length < 8) continue;
      var hasQ = QUANTITY.test(c);
      var hasTool = false;
      for (var k = 0; k < TOOLS.length; k++) if (c.toLowerCase().indexOf(TOOLS[k].toLowerCase()) >= 0) { hasTool = true; break; }
      if (!hasQ && !hasTool) continue;
      facts.push(c);
    }
    facts.sort(function (a, b) {
      var qa = QUANTITY.test(a) ? 0 : 1, qb = QUANTITY.test(b) ? 0 : 1;
      if (qa !== qb) return qa - qb;
      return b.length - a.length;
    });
    var out = [];
    for (var j = 0; j < facts.length; j++) {
      var dup = false;
      for (var m = 0; m < out.length; m++) {
        if (out[m].indexOf(facts[j]) >= 0 || facts[j].indexOf(out[m]) >= 0) { dup = true; break; }
      }
      if (!dup) out.push(facts[j]);
    }
    return out.slice(0, 2);
  }

  function rewrite(text, jd) {
    var src = (text || '');
    if (src.trim() !== src.replace(/^\s+|\s+$/g, '')) src = src.replace(/^\s+|\s+$/g, '');
    var changes = [];
    var cleaned = clean(src, changes);
    var facts = extractFacts(src);

    var role = '';
    if (jd) {
      var m = /【岗位名称】([^\n]+)/.exec(jd);
      if (m) role = m[1].replace(/^\s+|\s+$/g, '');
      else {
        var first = [];
        var ls = jd.split('\n');
        for (var i = 0; i < ls.length; i++) if (ls[i].trim()) first.push(ls[i].trim());
        if (first.length && first[0].length <= 24) role = first[0].replace(/[（(].*?[)）]/g, '').trim();
      }
    }

    var line1 = '您好，' + (role ? '看到你们在招' + role + '。' : '看到这个岗位。');
    var line2 = facts.length ? facts[0] + '。'
      : '（这里换成你做过的一件事 + 一个数字，比如「用 Excel 把日报从两小时压到二十分钟」）。';
    var line3 = '想先问一下，这个岗位现在最急的是哪一块？';
    var skeleton = line1 + line2 + line3;

    if (cleaned.replace(/\s/g, '').length < 16) {
      changes.push({ from: '套话删完没剩信息', to: '骨架里留了事实空位，需要你自己填' });
    }

    return {
      text: (cleaned && !/[。！？!?]$/.test(cleaned)) ? cleaned + '。' : cleaned,
      skeleton: skeleton, facts: facts, role: role,
      changes: changes.slice(0, 10),
      note: '骨架只用三句：问好 → 你的一条事实 → 一个具体问题。中间那条事实必须是你自己填的，工具不替你编经历。'
    };
  }

  function score(text, jd) { return diagnose(text, jd); }

  return {
    diagnose: diagnose, score: score, rewrite: rewrite,
    echoRatio: echoRatio, roundHalfUp: roundHalfUp,
    levels: LEVELS
  };
}));
