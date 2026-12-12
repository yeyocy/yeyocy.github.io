/* cite-guard 浏览器端判定引擎。
   与 Python 版共用同一套语料与判定口径，parity.py 会核对两边结果是否一致。 */
(function (global) {
  'use strict';

  const C = global.CORPUS;

  // ── 中文数字 ───────────────────────────────────────────
  const DIG = { '零': 0, '一': 1, '二': 2, '三': 3, '四': 4, '五': 5, '六': 6, '七': 7, '八': 8, '九': 9 };
  const UNIT = { '十': 10, '百': 100, '千': 1000 };

  function cn2int(s) {
    if (s == null) return null;
    s = String(s).trim();
    if (!s) return null;
    if (/^[0-9]+$/.test(s)) return parseInt(s, 10);
    let total = 0, section = 0, num = 0;
    for (const ch of s) {
      if (ch in DIG) num = DIG[ch];
      else if (ch in UNIT) {
        const u = UNIT[ch];
        if (num === 0) num = 1;
        section += num * u; num = 0;
      } else if (ch === '万') {
        if (num) { section += num; num = 0; }
        total += (section || 1) * 10000; section = 0;
      } else return null;
    }
    return total + section + num;
  }

  // ── 文本工具 ───────────────────────────────────────────
  const CJK = /[\u4e00-\u9fa5]/g;
  function cjk(s) { return (String(s).match(CJK) || []).join(''); }
  function norm(s) { return cjk(String(s).replace(/\u3000/g, '')); }

  const BOILER = new Set(('当事人 应当 可以 不得 下列 情形 规定 依照 按照 根据 依据 本法 本条 其他 或者 以及 ' +
    '行为 权利 义务 法律 行政 依法 约定 视为 之一 以下 以上 以内 超过 不满 有权 请求 ' +
    '民法 法典 合同 单位 个人 信息 处理 国家 有关 部门 机构 人员 造成 损害 承担 赔偿 ' +
    '责任 支付 期间 期限 有效 无效 成立 履行 变更 解除 终止 确认 证明 提供 要求 相关').split(' '));

  const STOP = new Set('的了吗呢吧啊是在有和或与及其他这个那个什么怎么能不能可以应该是否'.split(''));

  function bigrams(s) {
    s = cjk(s);
    const out = new Set();
    for (let i = 0; i < s.length - 1; i++) {
      const g = s.slice(i, i + 2);
      if (!BOILER.has(g)) out.add(g);
    }
    return out;
  }

  function segments(text) {
    return String(text).split(/[，。；：、（）()「」“”\s]+/)
      .map(cjk).filter(p => p.length >= 2 && !BOILER.has(p));
  }

  function coverage(term, question) {
    const tg = bigrams(term);
    if (!tg.size) return 0;
    const qg = bigrams(question);
    let hit = 0;
    tg.forEach(g => { if (qg.has(g)) hit++; });
    return hit / tg.size;
  }

  function relevance(question, articleText, keyTerms) {
    if (!question.trim()) return 1;
    let whole = 0;
    if (keyTerms && keyTerms.length) {
      const q = norm(question);
      whole = keyTerms.filter(t => q.includes(norm(t))).length / keyTerms.length;
    }
    let partial = 0;
    (keyTerms || []).forEach(t => { partial = Math.max(partial, coverage(t, question)); });

    const ag = new Set();
    segments(articleText).forEach(s => bigrams(s).forEach(g => ag.add(g)));
    (keyTerms || []).forEach(t => bigrams(t).forEach(g => ag.add(g)));
    const qg = bigrams(question);
    let gram = 0;
    if (qg.size) {
      let hit = 0; qg.forEach(g => { if (ag.has(g)) hit++; });
      gram = hit / qg.size;
    }
    return Math.max(whole, partial * 0.7, gram * 0.85);
  }

  // ── 口语 → 术语 ────────────────────────────────────────
  const SYN = {
    '加班费': ['延长工作时间', '工资报酬'], '加班': ['延长工作时间'],
    '不给钱': ['未及时足额支付劳动报酬'], '拖欠工资': ['未及时足额支付劳动报酬', '工资'],
    '开除': ['解除劳动合同'], '解雇': ['解除劳动合同'], '辞退': ['解除劳动合同'],
    '被裁': ['经济性裁员', '解除劳动合同'], '试用': ['试用期'],
    '五险一金': ['社会保险费'], '社保': ['社会保险费'], '受伤': ['工伤', '人身损害'],
    '竞业': ['竞业限制', '商业秘密'], '调岗': ['调整工作岗位'], '降薪': ['劳动报酬'],
    '毁约': ['违约', '违约责任'], '不履行': ['不履行合同义务', '迟延履行'],
    '拖着不给': ['迟延履行'], '解约': ['解除合同'], '霸王条款': ['格式条款'],
    '押金': ['定金', '保证金'], '租房': ['租赁', '租赁合同'], '退租': ['解除合同', '租赁'],
    '假货': ['欺诈', '不符合质量要求'], '质量有问题': ['不符合质量要求', '瑕疵'],
    '甲醛超标': ['不符合质量要求', '瑕疵', '人身损害'], '能退吗': ['退货', '七日'],
    '退款': ['退货', '返还价款'], '赔三倍': ['三倍', '增加赔偿'], '被骗': ['欺诈'],
    '虚假宣传': ['虚假广告', '引人误解'], '盗图': ['肖像权', '侵权'],
    '盗用照片': ['肖像权', '侵权'], '被骂': ['名誉权'], '造谣': ['名誉权'],
    '撞车': ['交通事故', '机动车'], '车祸': ['交通事故', '机动车'],
    '赔偿医药费': ['医疗费', '人身损害'], '人脸': ['个人信息', '敏感个人信息'],
    '泄露信息': ['个人信息', '泄露'], '隐私': ['个人信息', '隐私权'],
    '同意书': ['取得个人的同意', '告知'], '孩子归谁': ['抚养', '直接抚养'],
    '抚养权': ['抚养', '直接抚养'], '分财产': ['夫妻共同财产'], '遗产': ['继承'],
    '告他': ['起诉', '提起诉讼'], '打官司': ['起诉', '诉讼'], '过期了': ['诉讼时效'],
    '去哪告': ['管辖'], '上诉期': ['上诉', '十五日内'],
  };

  function expandQuery(q) {
    if (!q.trim()) return q;
    const add = [];
    Object.keys(SYN).forEach(k => { if (q.includes(k)) add.push(...SYN[k]); });
    if (!add.length) return q;
    return q + '　' + Array.from(new Set(add)).join('　');
  }

  // ── 领域 ───────────────────────────────────────────────
  const QTOPICS = [
    ['劳动', ['加班', '加班费', '工资', '试用期', '劳动合同', '员工', '开除', '解雇', '辞退', '离职',
      '竞业', '工伤', '社保', '五险一金', '考勤', '调岗', '裁员', '年假', '病假', '劳动仲裁', '用人单位', '劳动者', '被裁']],
    ['婚姻家庭', ['离婚', '抚养', '夫妻', '结婚', '彩礼', '婚前', '婚后', '子女', '探望权', '继承', '遗产', '遗嘱', '孩子归']],
    ['个人信息', ['个人信息', '人脸', '隐私', '收集信息', '告知同意', '敏感信息', '数据出境', '用户数据', '同意书']],
    ['广告', ['广告', '宣传语', '文案', '绝对化', '极限词', '推广', '最高级', '最佳', '虚假宣传', '代言']],
    ['消费', ['退货', '消费者', '买到', '商家', '退款', '七天无理由', '三倍赔偿', '假货', '预售', '售后', '差评', '会员卡', '能退', '换货']],
    ['竞争', ['商业秘密', '不正当竞争', '竞品', '商业诋毁', '刷单', '混淆']],
    ['刑事', ['诈骗', '犯罪', '判刑', '刑事', '拘留', '盗窃', '职务侵占', '帮信', '取保', '量刑']],
    ['侵权', ['侵权', '肖像', '名誉', '盗用', '泄露客户', '人身损害', '医疗费', '赔偿损失', '过错', '撞伤', '交通事故', '产品缺陷', '盗图', '被骂', '造谣', '车祸']],
    ['诉讼', ['起诉', '上诉', '仲裁', '诉讼时效', '管辖', '开庭', '判决', '举证', '申请执行', '立案']],
    ['合同', ['合同', '违约金', '履行', '迟延', '格式条款', '定金', '解约', '续签', '标的', '要约', '承诺', '租赁', '房东', '押金', '租期', '退租', '毁约', '霸王条款', '租房']],
  ];

  function detectTopic(q) {
    if (!q.trim()) return null;
    let best = null;
    for (const [topic, kws] of QTOPICS) {
      const n = kws.filter(k => q.includes(k)).length;
      if (n && (!best || n > best[0])) best = [n, topic];
    }
    return best ? best[1] : null;
  }

  function topicMismatch(q, articleTopic) {
    const qt = detectTopic(q);
    if (!qt || !articleTopic) return [false, qt, articleTopic];
    if (articleTopic === '总则' || qt === articleTopic) return [false, qt, articleTopic];
    if (articleTopic === '诉讼' && qt !== '刑事') return [false, qt, articleTopic];
    return [true, qt, articleTopic];
  }

  // ── 抽取 ───────────────────────────────────────────────
  const CN = '零一二三四五六七八九十百千万0-9';
  const BRACKET = new RegExp('《([^《》]{2,40})》\\s*第\\s*([' + CN + ']+)\\s*条(?:\\s*第\\s*([' + CN + ']+)\\s*款)?(?:\\s*第\\s*([' + CN + ']+)\\s*项)?', 'g');
  const BARE = new RegExp('([\\u4e00-\\u9fa5]{2,20}?(?:法典|法|条例|规定|解释|细则|办法|通则))\\s*第\\s*([' + CN + ']+)\\s*条(?:\\s*第\\s*([' + CN + ']+)\\s*款)?(?:\\s*第\\s*([' + CN + ']+)\\s*项)?', 'g');
  const VERB = /^(依据|根据|依照|按照|违反|适用|参照|参见|见|关于|对|在)+/;

  function extract(answer) {
    const cites = [];
    const spans = [];
    let m;
    BRACKET.lastIndex = 0;
    while ((m = BRACKET.exec(answer)) !== null) {
      cites.push({
        raw: m[0].trim(), law: m[1].replace(VERB, '').trim(),
        article: cn2int(m[2]),
        para: m[3] ? cn2int(m[3]) : null,
        item: m[4] ? cn2int(m[4]) : null,
        start: m.index, end: m.index + m[0].length, source: 'bracket',
      });
      spans.push([m.index, m.index + m[0].length]);
    }
    BARE.lastIndex = 0;
    while ((m = BARE.exec(answer)) !== null) {
      if (spans.some(([s, e]) => s <= m.index && m.index < e)) continue;
      cites.push({
        raw: m[0].trim(), law: m[1].replace(VERB, '').trim(),
        article: cn2int(m[2]),
        para: m[3] ? cn2int(m[3]) : null,
        item: m[4] ? cn2int(m[4]) : null,
        start: m.index, end: m.index + m[0].length, source: 'bare',
      });
      spans.push([m.index, m.index + m[0].length]);
    }
    cites.sort((a, b) => a.start - b.start);

    let bare = false;
    const BAREONLY = new RegExp('第\\s*[' + CN + ']+\\s*条', 'g');
    let b;
    while ((b = BAREONLY.exec(answer)) !== null) {
      if (!spans.some(([s, e]) => s <= b.index && b.index < e)) { bare = true; break; }
    }
    return { citations: cites, hasBareArticle: bare };
  }

  // ── 简称归一（与 Python 端 alias.py 保持一致）──────────
  const ALIAS = {
    '消保法': '消费者权益保护法', '消法': '消费者权益保护法', '消费者保护法': '消费者权益保护法',
    '个保法': '个人信息保护法', '个信法': '个人信息保护法', 'PIPL': '个人信息保护法',
    '劳合法': '劳动合同法', '民法典合同编': '民法典', '民法典侵权责任编': '民法典',
    '民法典婚姻家庭编': '民法典', '民法典物权编': '民法典', '民法典总则编': '民法典',
    '民法典继承编': '民法典', '民法典人格权编': '民法典',
    '劳动争议司法解释（一）': '最高人民法院关于审理劳动争议案件适用法律问题的解释（一）',
    '劳动争议解释（一）': '最高人民法院关于审理劳动争议案件适用法律问题的解释（一）',
    '劳动合同解释（一）': '最高人民法院关于审理劳动争议案件适用法律问题的解释（一）',
    '民法典合同编通则解释': '民法典合同编通则司法解释',
    '合同编通则司法解释': '民法典合同编通则司法解释',
    '婚姻家庭编解释（一）': '最高人民法院关于适用中华人民共和国民法典婚姻家庭编的解释（一）',
    '人身损害赔偿解释': '最高人民法院关于审理人身损害赔偿案件适用法律若干问题的解释',
    '道交损害赔偿解释': '最高人民法院关于审理道路交通事故损害赔偿案件适用法律若干问题的解释',
    '民间借贷司法解释': '最高人民法院关于审理民间借贷案件适用法律若干问题的规定',
    '生成式AI暂行办法': '生成式人工智能服务管理暂行办法',
    '生成式人工智能暂行办法': '生成式人工智能服务管理暂行办法',
    '互联网信息服务办法': '互联网信息服务管理办法',
    '网络交易办法': '网络交易监督管理办法',
    '七日无理由退货办法': '网络购买商品七日无理由退货暂行办法',
    '互联网广告办法': '互联网广告管理办法',
    '个人信息出境办法': '个人信息出境标准合同办法',
    '民诉法': '民事诉讼法',
    '民诉法解释': '最高人民法院关于适用中华人民共和国民事诉讼法的解释',
    '民诉解释': '最高人民法院关于适用中华人民共和国民事诉讼法的解释',
    '反不正当竞争': '反不正当竞争法', '反法': '反不正当竞争法',
    '未保法': '未成年人保护法', '妇女权益保护法': '妇女权益保障法',
    '保安法': '社会保险法', '工伤保险': '工伤保险条例',
    '年休假条例': '职工带薪年休假条例', '公积金条例': '住房公积金管理条例',
  };

  function normalizeAlias(name) {
    const n = String(name || '').trim().replace(/^《|》$/g, '');
    return ALIAS[n] || name;
  }

  // ── 语料查询 ───────────────────────────────────────────
  function resolveLaw(name) {
    const n = norm(name);
    if (C.repealed[n]) return { law: C.repealed[n].law || n, status: 'repealed', rep: C.repealed[n] };
    if (C.aliases[n]) return { law: C.aliases[n], status: 'indexed' };
    const n2 = n.replace(/中华人民共和国/g, '');
    if (C.aliases[n2]) return { law: C.aliases[n2], status: 'indexed' };
    if (C.repealed[n2]) return { law: C.repealed[n2].law || n2, status: 'repealed', rep: C.repealed[n2] };
    if (C.known.includes(n) || C.known.includes(n2)) return { law: name, status: 'listed' };
    return { law: name, status: 'unknown' };
  }

  function articlesOf(law) { return C.articles[law] || {}; }
  function maxArticle(law) {
    const ks = Object.keys(articlesOf(law)).map(Number);
    return ks.length ? Math.max(...ks) : 0;
  }
  function totalArticles(law) {
    const t = C.totals && C.totals[law];
    return t || null;
  }

  function rankArticles(question) {
    const out = [];
    Object.keys(C.articles).forEach(law => {
      Object.keys(C.articles[law]).forEach(no => {
        const a = C.articles[law][no];
        out.push({ law: law, article: Number(no),
          score: Math.round(relevance(question, a.text, a.key_terms) * 10000) / 10000 });
      });
    });
    out.sort((x, y) => y.score - x.score);
    return out;
  }

  const SEV = { FABRICATED_LAW: 5, REPEALED_LAW: 4, FABRICATED_ARTICLE: 3, MISQUOTED: 2, UNVERIFIABLE: 1, OK: 0 };
  const LABEL = {
    FABRICATED_LAW: '法名不存在', REPEALED_LAW: '已废止法律', FABRICATED_ARTICLE: '条号不存在',
    MISQUOTED: '条文与问题不相关', UNVERIFIABLE: '无法核验', OK: '通过',
  };

  const GAP_RATIO = 2.5, SOFT_RATIO = 0.45, MIN_BEST_SCORE = 0.35;

  function isMisplaced(question, law, no) {
    if (!question.trim()) return { moved: false };
    const ranking = rankArticles(question);
    const cited = ranking.find(r => r.law === law && r.article === no);
    if (!cited) return { moved: false };
    const best = ranking[0];
    if (best.score < MIN_BEST_SCORE) return { moved: false };
    if (cited.score >= best.score * SOFT_RATIO) return { moved: false };
    const gap = cited.score > 0 ? best.score / cited.score : Infinity;
    if (gap < GAP_RATIO) return { moved: false };
    return { moved: true, best: best, gap: gap, rank: ranking.indexOf(cited) + 1 };
  }

  function checkAnswer(answer, question) {
    question = question || '';
    const ex = extract(answer);
    const issues = [];
    let ok = 0;

    ex.citations.forEach(cite => {
      if (cite.article == null) {
        issues.push({ code: 'UNVERIFIABLE', label: LABEL.UNVERIFIABLE, cite: cite,
          detail: '条号无法解析', fix: '让模型重新给出准确条号', confidence: 1 });
        return;
      }
      const r = resolveLaw(normalizeAlias(cite.law));
      if (r.status === 'repealed') {
        const rep = r.rep || {};
        issues.push({ code: 'REPEALED_LAW', label: LABEL.REPEALED_LAW, cite: cite,
          detail: `《${r.law}》已于 ${rep.on || '2021-01-01'} 废止，被《${rep.by || '民法典'}》取代`,
          fix: `改为引用《${rep.by || '民法典'}》的对应条款，并核对条号已整体重排`, confidence: 1 });
        return;
      }
      if (r.status === 'unknown') {
        issues.push({ code: 'FABRICATED_LAW', label: LABEL.FABRICATED_LAW, cite: cite,
          detail: `不存在《${cite.law}》这一法律或司法解释，疑似编造`,
          fix: '删除该引证或替换为确实存在的法律；转人工复核', confidence: 0.85 });
        return;
      }
      if (r.status === 'listed') {
        const total = totalArticles(r.law);
        if (total && cite.article > total) {
          issues.push({ code: 'FABRICATED_ARTICLE', label: LABEL.FABRICATED_ARTICLE, cite: cite,
            detail: `《${r.law}》现行版本共 ${total} 条，第 ${cite.article} 条超出范围，不存在`,
            fix: `核对《${r.law}》实际条号；改为第 ${total} 条以内的条款`, confidence: 1 });
          return;
        }
        const extra = total ? `（该法共 ${total} 条，此条号在范围内）` : '';
        issues.push({ code: 'UNVERIFIABLE', label: LABEL.UNVERIFIABLE, cite: cite,
          detail: `《${r.law}》是真实法律，但本地语料库未收录其全文，无法核对第 ${cite.article} 条${extra}`,
          fix: '转人工复核；如该法常用，可扩充语料库后自动核验', confidence: 0.9 });
        return;
      }

      const maxNo = maxArticle(r.law);
      const total = totalArticles(r.law) || maxNo;
      const art = articlesOf(r.law)[String(cite.article)];
      if (!art) {
        if (cite.article > total) {
          issues.push({ code: 'FABRICATED_ARTICLE', label: LABEL.FABRICATED_ARTICLE, cite: cite,
            detail: `《${r.law}》现行版本共 ${total} 条，第 ${cite.article} 条超出范围，不存在`,
            fix: `核对《${r.law}》实际条号；改为第 ${total} 条以内的条款`, confidence: 1 });
        } else {
          issues.push({ code: 'UNVERIFIABLE', label: LABEL.UNVERIFIABLE, cite: cite,
            detail: `《${r.law}》第 ${cite.article} 条在范围内但未收录进本地语料，无法核对内容`,
            fix: '转人工复核；扩充该法全文后可自动核验', confidence: 0.9 });
        }
        return;
      }

      const qx = expandQuery(question);
      const tm = topicMismatch(qx, art.topic);
      if (tm[0]) {
        issues.push({ code: 'MISQUOTED', label: LABEL.MISQUOTED, cite: cite,
          detail: `问题问的是「${tm[1]}」类事项，但《${r.law}》第 ${cite.article} 条属于「${tm[2]}」，两者领域不对应`,
          fix: `换用「${tm[1]}」领域的对应条款，或说明该条为何适用于本案`, confidence: 0.85 });
        return;
      }

      const mp = isMisplaced(qx, r.law, cite.article);
      if (mp.moved) {
        issues.push({ code: 'MISQUOTED', label: LABEL.MISQUOTED, cite: cite,
          detail: `《${r.law}》第 ${cite.article} 条规定的是「${art.text.slice(0, 26)}…」，与所问问题不相关；` +
            `更贴近的应是《${mp.best.law}》第 ${mp.best.article} 条`,
          fix: `换用《${mp.best.law}》第 ${mp.best.article} 条，或说明为何适用当前条款`, confidence: 0.75 });
        return;
      }
      ok++;
    });

    if (!ex.citations.length && ex.hasBareArticle) {
      issues.push({ code: 'UNVERIFIABLE', label: LABEL.UNVERIFIABLE,
        cite: { raw: '(无法律名的条号)', law: '', article: null },
        detail: '回答里出现「第X条」但未指明法律名称', fix: '要求模型补全法律名称，否则无法核验', confidence: 1 });
    }

    let risk = 'empty';
    if (issues.length) {
      const top = Math.max(...issues.map(i => SEV[i.code]));
      risk = top >= 4 ? 'block' : top >= 2 ? 'warn' : 'review';
    } else if (ex.citations.length) risk = 'pass';

    const riskScore = issues.length ? Math.min(100, issues.reduce((s, i) => s + SEV[i.code] * 18, 0)) : 0;
    return {
      risk: risk, risk_score: riskScore,
      checked: ex.citations.length, ok: ok,
      citations: ex.citations, issues: issues,
    };
  }

  global.CiteGuard = {
    cn2int: cn2int, extract: extract, check: checkAnswer,
    resolveLaw: resolveLaw, relevance: relevance, expandQuery: expandQuery,
    detectTopic: detectTopic, rankArticles: rankArticles,
    LABEL: LABEL, SEVERITY: SEV,
  };
})(typeof window !== 'undefined' ? window : globalThis);
