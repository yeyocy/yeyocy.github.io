"""作品集数据（由 rebuild_portfolio_data.py 从 index.html 反向重建）。

注意：此文件曾被 .gitignore 的 `_*.py` 规则误排除，清理时丢失。
现已修正 .gitignore，此文件应纳入版本控制。
"""

FLAGSHIP = {
    "num": 'V4',
    "title": 'ContractAgent · 企业合同智能审查台（桌面版）',
    "tags": ['旗舰', '可逆脱敏上云', '可下载'],
    "one": '面向企业法务与业务方的离线优先合同审查工作台：112 条确定性规则 + 可逆假名脱敏上云语义审查 + 一键导出 Word 审查意见书。',
    "metrics": [('规则 112 条', ''), ('校验法条 33 部', ''), ('Exact F1 98.04%', ''), ('Span 100%', ''), ('强负样本 4/4', ''), ('单测 38/38', '')],
    "points": ['<b>规则与模型严格分工</b>：硬红线、中文大写金额、劳动合同隔离与法条映射全走确定性规则（区分法定依据与实务惯例），模糊霸王条款交语义层并用原文子串校验防幻觉。', '<b>可逆脱敏 + 上云前对照预览</b>：上云前在本地做实体假名替换、保比例金额缩放与日期平移，弹窗左右对照确认后才发送，返回结果在本地无损还原。', '<b>可复现离线评测集</b>：12 份合同基准集（Exact P 100% / R 96.15% / F1 98.04%，7/7 诱饵条款拦截，4/4 强负样本零误报）。', '<b>真正可交付</b>：打包为 Windows 免安装便携桌面端（55.8 MB），直接拖入 .docx/.pdf 审查并导出 Word 批注报告。'],
    "term": '<span class="b">ContractAgent v4 · Offline Eval Benchmark</span>\n数据集  12 份合同（含 4 份强负样本 · 7 处诱饵）\n──────────────────────────────────────────────\nExact Precision    <span class="g">100.00%</span>   (零误报)\nExact Recall       <span class="g">96.15%</span>   (边界漏检已留档归因)\nExact F1           <span class="g">98.04%</span>\nSpan Localization  <span class="g">100.00%</span>\nHard-Negative      <span class="g">4 / 4</span>   | Decoys <span class="g">7 / 7</span>\nUnit Tests         <span class="g">38 / 38</span>  <span class="g">OK</span>',
    "foot": [('源码', 'https://github.com/yeyocy/ContractAgent', 'github.com/yeyocy/ContractAgent'), ('桌面版', 'https://github.com/yeyocy/ContractAgent/releases', 'Releases v4.0（55.8 MB）'), ('验证', None, 'python eval/run_eval.py')],
}

CORE = [
    {
        "num": '15',
        "title": 'cite-guard · 法条引证校验',
        "tags": ['Skill 形态', '在线可玩'],
        "one": '把「模型引的法条到底存不存在」做成可挂进 Agent 的一步：五类判定 + 可回灌的重写提示，双端（Python/JS）结果逐条对齐。',
        "metrics": [('gold 98.5%', ''), ('holdout 91.2%', ''), ('误报 0', ''), ('单测 44', ''), ('双端 166/166', '')],
        "points": ['<b>五类判定 + 一条诚实边界</b>：法名编造 / 引用已废止法 / 条号超出总条数 → 确定错误；条文与问题不相关 → 疑似；真法但本地无全文 → 无法核验，不硬判编造。', '<b>三个真坑，都不是调参能解决的</b>：拿答案比条文等于自证；法条全文充满「当事人/应当」导致相似度虚高；用户说「加班」而法条写「延长工作时间」——最后一坑靠 60+ 条口语→术语映射才压住误报。', '<b>指标带区间，且分开报</b>：受控 gold 集 98.5%（95%CI 96.2–100%），手写 holdout 91.2%（82.3–100%）——holdout 不参与调参，差值就是真实泛化差距。', '<b>可回灌的修复建议</b>：不是「你错了请修正」，而是逐条给出「《合同法》第一百一十四条已废止，改引《民法典》对应条款并核对条号重排」。'],
        "term": '<span class="b">cite-guard · eval/holdout</span>\ngold      n=132  accuracy=<span class="g">98.5%</span>  95%CI [96.2%, 100.0%]\nholdout   n= 34  accuracy=<span class="g">91.2%</span>  95%CI [82.3%, 100.0%]\n──────────────────────────────────────────────\n问题样本拦截  <span class="g">94/96 = 97.9%</span>\n干净样本误伤  <span class="g">0.0%</span>\nPython ↔ JS   <span class="g">166 / 166 一致</span>\nUnit Tests    <span class="g">44 / 44 OK</span>',
        "foot": [('在线试玩', './15-cite-guard/web/index.html', '打开 Demo'), ('源码', 'https://github.com/yeyocy/yeyocy.github.io/tree/main/15-cite-guard', '15-cite-guard'), ('验证', None, 'python tests.py && python eval_holdout.py')],
    },
    {
        "num": '16',
        "title": 'eval-set-builder · 评测集工坊',
        "tags": ['数据全流程', '在线可玩'],
        "one": '从 rubric 到可交付数据集：规格校验 → 双人一致性（Kappa）→ 分歧定位 → 分层切分 → 泄漏检查 → 导出标注任务单。',
        "metrics": [('Kappa 0.836', ''), ('4 维 rubric', ''), ('72 条双标', ''), ('泄漏 0', ''), ('单测 45', '')],
        "points": ['<b>rubric 可校验，不是「写几个等级」</b>：8 项检查含「每级必须有反例」（防过度判定）和「必须划清不适用范围」（否则标注员自作主张），输出 0–100% 完备度。', "<b>一致性算三个指标</b>：百分比一致率会被「碰巧一致」污染（85% 一致可能只对应 0.6 Kappa），所以同时算 Cohen's Kappa 与 Krippendorff's Alpha。", '<b>分歧不是错误，是 rubric 没写清</b>：自动列出所有分歧并保留标注员理由，流程是「讨论 → 改 rubric → 重标 → 看 Kappa 是否上升」。演示数据里 risk 维最弱（0.740），这就是该先改的地方。', '<b>泄漏检查带有效性验证</b>：故意注入 2 条测试样本到训练集，确认检查器能检出来——不做这步，就分不清「真没泄漏」和「检查器没起作用」。'],
        "term": '<span class="b">eval-set-builder · pipeline</span>\n规格完备度        <span class="g">100%</span>  (8/8)\n四维平均 Kappa    <span class="g">0.836</span>\n  citation 0.955｜conclusion 0.757｜risk 0.740｜overreach 0.891\n分歧样本          <span class="y">25 条 / 72</span>  → 开会逐条对齐\n切分              train 50 / dev 10 / test 12\n泄漏检查          <span class="g">0 条</span>（注入 2 条可检出）\nUnit Tests        <span class="g">45 / 45 OK</span>',
        "foot": [('在线试玩', './16-eval-set-builder/web/index.html', '打开 Demo'), ('源码', 'https://github.com/yeyocy/yeyocy.github.io/tree/main/16-eval-set-builder', '16-eval-set-builder'), ('验证', None, 'python pipeline.py && python tests.py')],
    },
    {
        "num": '17',
        "title": '法条幻觉榜 · 真实模型 × 引证核验',
        "tags": ['在线可玩', '真实数据'],
        "one": '把 33 个真实法律咨询问题问给 5 个模型，原样保存 164 条回答，再用 cite-guard 逐条核引证——看它们引的法条到底存不存在。',
        "metrics": [('164 条真实回答', ''), ('确定错 4 条', ''), ('通过率 71–100%', ''), ('四档分类', ''), ('单测 26', '')],
        "points": ['<b>回答不是我写的</b>：只这一点就把它和「自己出题自己判卷」的 demo 区分开。数据原样落盘（含失败），任何人都能 `python judge.py` 复现结论。', '<b>四档分类而非只报错误率</b>：确定错误（编造法名/已废止法/条号越界）才计入错误；「无法核验」单独一档——否则模型越老实给法条越被冤枉，不引法条反而零错误。', '<b>真实数据倒逼引擎改了三处</b>：语料太少导致全是「无法核验」→ 补 52 部法的现行总条数；不认《消法》《民诉法解释》这类简称 → 加简称映射表；「消费引合同条款」被误判错配 → 加跨领域相容规则。误判从 13 条降到 3 条。', '<b>还遇到两个采集坑</b>：推理模型把 800 思考 token 用完、正文为空（被当成「零错误」送分）；断点续跑把失败当完成。都改了并写进 README。'],
        "term": '<span class="b">法条幻觉榜 · 5 个模型 / 164 条回答</span>\n确定错误（计入）    <span class="r">4 条</span>\n疑似（需人工）      <span class="y">11 条</span>\n无法核验（工具限制） <span class="b">64 条</span>\n通过                <span class="g">85 条</span>\n──────────────────────────────────────────────\n最高通过率          <span class="g">100%</span>  (deepseek-v4-pro)\n最低通过率          <span class="r">71%</span>  (deepseek-v4.1-flash)\n排除的模型          3 个（503，样本不足）\nUnit Tests          <span class="g">26 / 26 OK</span>',
        "foot": [('在线看榜', './17-hallucination-board/web/index.html', '打开 Demo'), ('源码', 'https://github.com/yeyocy/yeyocy.github.io/tree/main/17-hallucination-board', '17-hallucination-board'), ('验证', None, 'python judge.py && python tests.py')],
    },
    {
        "num": '20',
        "title": 'Agent 轨迹评测 · 多轮失败模式归因',
        "tags": ['在线可玩', 'Agent 评测'],
        "one": '给多轮 Agent 对话做「尸体解剖」：7 类失败模式，规则式自动检测，能定位到第几轮崩、崩在哪类。',
        "metrics": [('F1 0.917', ''), ('精确 91.7%', ''), ('召回 91.7%', ''), ('7 类失败', ''), ('单测 29', '')],
        "points": ['<b>七类失败模式的共同点：单轮质量都正常，问题只存在于轮与轮之间</b>——目标漂移、上下文丢失、重复追问、工具误用、循环、自相矛盾、不收敛。这就是多轮评测和单轮评测的本质区别。', '<b>面试直接能答「怎么判断第几轮开始崩」</b>：不只回答「它答错了」，而是给出轮次 + 类型 + 证据（「第 5 轮推荐了 4999 元，用户在第 0 轮说过预算 3000」）。', '<b>修了三个真 bug</b>：重复追问检测只认数值约束，漏了「从北京出发」这类实体；自相矛盾阈值设成 1.5 倍，15800→18000 只差 14% 就漏了；上下文丢失只认「推荐」二字，漏了「也可以看 XX，售价 4999」。', '<b>保留了一条误报不调掉</b>：用户说「推荐国产笔记本」、Agent 说「推荐联想小新」是在完成任务，却被判成目标漂移。这类本质需要语义理解，正确做法是「规则初筛 + LLM 复核」。'],
        "term": '<span class="b">Agent 轨迹评测 · 12 条轨迹 / 7 类失败</span>\n整体精确率    <span class="g">91.7%</span>\n整体召回      <span class="g">91.7%</span>\nF1            <span class="g">0.917</span>\n──────────────────────────────────────────────\n循环/工具误用/重复追问  <span class="g">100% 召回</span>\n上下文丢失/自相矛盾    <span class="g">100% 召回</span>\n目标漂移              <span class="y"> 50% 召回</span>（需 LLM 复核）\nUnit Tests    <span class="g">29 / 29 OK</span>',
        "foot": [('在线查看', './20-agent-trajectory/web/index.html', '打开 Demo'), ('源码', 'https://github.com/yeyocy/yeyocy.github.io/tree/main/20-agent-trajectory', '20-agent-trajectory'), ('验证', None, 'python -m traj.evaluate && python tests.py')],
    },
    {
        "num": '19',
        "title": '内容审核规则引擎',
        "tags": ['在线可玩', '内容安全'],
        "one": '13 条规则三层分级 + 58 条标注集：能算精确率/召回/误伤，能做规则归因和消融实验。',
        "metrics": [('精确 92.3%', ''), ('召回 82.8%', ''), ('F1 0.873', ''), ('13 条规则', ''), ('单测 27', '')],
        "points": ['<b>三层结构对应行业里的机审/人审</b>：L1 确定性违规直接拦、L2 累积风险分、L3 转人工队列。每条规则带法规依据与「为什么存在」。', '<b>能回答「这条规则值不值得开」</b>：消融实验显示关掉荐股规则，召回降 6.9%、误伤降 3.5%——召回贡献大于误伤代价，所以该开。这是审核岗日常决策的标准动作。', '<b>第一版精确率 100%、误伤 0%，太完美反而不真实</b>：规则写得太窄，「全国第一座跨海大桥」「最高人民检察院」这些正常内容一个都没命中。真实规则一定比法条宽，宽了就必然误伤。', '<b>还暴露出两个产品级缺陷</b>：阈值定 40 分但单条 L2 权重只有 25-45，48% 的内容直接被放行；正则写死紧邻，真实文本插个「的」就漏判。'],
        "term": '<span class="b">内容审核 · 58 条标注集</span>\n精确率        <span class="g">92.3%</span>\n召回          <span class="g">82.8%</span>\nF1            <span class="g">0.873</span>\n误伤率        <span class="y"> 6.9%</span>\n──────────────────────────────────────────────\n误伤来源      L2_AD_ABSOLUTE（75%）\n              L2_INVEST（67%）\n阈值对比      拦截线 90 → 精确 100% 但召回只剩 38%\nUnit Tests    <span class="g">27 / 27 OK</span>',
        "foot": [('在线试玩', './19-moderation-lint/web/index.html', '打开 Demo'), ('源码', 'https://github.com/yeyocy/yeyocy.github.io/tree/main/19-moderation-lint', '19-moderation-lint'), ('验证', None, 'python pipeline.py && python tests.py')],
    },
    {
        "num": '18',
        "title": 'Prompt Arena · 四版 prompt 实测',
        "tags": ['在线可玩', 'prompt 工程'],
        "one": '同一个模型、同一批问题，只改 system prompt 看能提升多少。结论和预期相反。',
        "metrics": [('80 条回答', ''), ('四版对比', ''), ('2.42→2.49', ''), ('+0.07', ''), ('单测见 README', '')],
        "points": ['<b>V2「要求给法条」反而比基线差</b>：引用分从 1.85 降到 1.75，硬引证错误从 4 条升到 6 条。<b>逼它给依据，它就编</b>——加约束不一定改进，可能只是把「不具体」换成「编造」。', '<b>四版总分只有 2.42→2.49（+0.07）</b>：强模型上 prompt 措辞的边际收益远小于预期。真正决定效果的是给它什么信息、让它做什么判断、怎么验证。', '<b>评分器自己踩过坑</b>：诚实度词表里有「绝对」「必然」，把「连续一个月必然包含休息日」「免责条款绝对无效」这些正确表达也扣了分。改成正则只匹配「承诺结果」后，V2 的诚实分从 2.30 回到 2.85。', '<b>这件事本身就是评测项目的核心教训</b>：指标定义错了，结论就会错。'],
        "term": '<span class="b">Prompt Arena · 80 条 / 4 版</span>\n版本           总分   引用   硬错\n────────────────────────────────\nV1 基线        2.42   1.85    4\nV2 要求法条    2.40   1.75    <span class="r">6</span>\nV3 加结构      2.49   2.05    4\nV4 加不确定性  2.45   2.05    4\n────────────────────────────────\n总分提升       <span class="y">+0.07</span>（四版之和）\n最反直觉       要求给法条 → 硬错反而变多',
        "foot": [('在线查看', './18-prompt-arena/web/index.html', '打开 Demo'), ('源码', 'https://github.com/yeyocy/yeyocy.github.io/tree/main/18-prompt-arena', '18-prompt-arena'), ('验证', None, 'python judge.py')],
    },
    {
        "num": '12',
        "title": '灰产攻防实验室 PolicyWar',
        "tags": ['在线可玩', '策略算账'],
        "one": '6 类灰产红队变异引擎 + 蓝队四旋钮帕累托风控沙盒：不是调参，是把「召回 / 误杀 / 净 GMV」三者的取舍算成一笔账。',
        "metrics": [('召回 +68.3pp', ''), ('误杀 1.7%', ''), ('净 GMV +52 万/天', ''), ('3864 组参数', ''), ('单测 56', '')],
        "points": ['<b>把风控做成可算账的沙盒</b>：120 条标注集（60 灰产 + 60 易误杀好商家），L0/L1/L2 三层检测，网格搜索 3,864 组参数找帕累托前沿。', '<b>指标是「钱」不是「率」</b>：召回 31.7%→100%、误杀 61.7%→1.7%，最终净 GMV 从 -34.7 万/天 翻到 +52.0 万/天——这是唯一能让业务方听懂的口径。', '<b>可交互的取舍演示</b>：四个旋钮实时重算（0.4ms），能直观看到「多抓一个灰产要误杀几个好商家」。'],
        "term": '<span class="b">PolicyWar · Pareto Grid Search</span>\n标注集        120 条（60 灰产 + 60 易误杀好商家）\n参数网格      <span class="g">3,864 组</span>\n──────────────────────────────────────────────\n召回率        31.7%  →  <span class="g">100.0%</span>\n误杀率        61.7%  →  <span class="g">1.7%</span>\n净 GMV        -34.7 万/天  →  <span class="g">+52.0 万/天</span>\n重算耗时      <span class="g">0.4 ms</span>\nUnit Tests    <span class="g">56 / 56 OK</span>',
        "foot": [('在线试玩', './12-policy-war/web/index.html', '打开 Demo'), ('源码', 'https://github.com/yeyocy/yeyocy.github.io/tree/main/12-policy-war', '12-policy-war'), ('验证', None, 'python tests.py && python eval.py')],
    },
    {
        "num": '13',
        "title": 'OfferRadar · 求职 JD 雷达',
        "tags": ['在线可玩', '0 号用户'],
        "one": '给自己做的工具：18 类 JD 高危坑位排雷 + AI 味诊断 + 90 条真实投递的 A/B 漏斗复盘。不是练手，是每天在用。',
        "metrics": [('召回 100%', ''), ('优质岗误报 0%', ''), ('转化 +28.9pp', ''), ('p=0.007', ''), ('单测 37', '')],
        "points": ['<b>0 号用户闭环</b>：因为自己投递被坑，做了 18 类雷区识别；40 条真实 JD 测下来高危全中、优质岗零误报（holdout 80%）。', '<b>把「AI 味」变成可测的数</b>：0–100 诊断台，90 条脱敏 A/B 记录显示自然口语比模板话术回复率提升 28.9pp（p=0.007）。', '<b>含隐私红线</b>：37 项单测里含零隐私扫描与零禁用词扫描，避免工具本身变成简历投递事故。'],
        "term": '<span class="b">OfferRadar · Funnel A/B</span>\nJD 雷区识别    40 条实测｜召回 <span class="g">100%</span>｜误报 <span class="g">0%</span>\nHoldout 20 条  召回 <span class="y">80%</span>\n──────────────────────────────────────────────\nA/B 漏斗       90 条脱敏记录\n自然口语       <span class="g">+28.9pp</span>  回复率\n统计检验       p = 0.007\nUnit Tests     <span class="g">37 / 37 OK</span>',
        "foot": [('在线试玩', './13-offer-radar/web/index.html', '打开 Demo'), ('源码', 'https://github.com/yeyocy/yeyocy.github.io/tree/main/13-offer-radar', '13-offer-radar'), ('验证', None, 'python tests.py && python eval.py')],
    },
    {
        "num": '11',
        "title": '破绽法庭 · AI 庭审博弈',
        "tags": ['在线可玩', '非聊天框范式'],
        "one": '用「物证手牌 + 心理防线 + 拍桌亮证 + 证言时间线冲突」做三栏博弈，反的不是聊天框，是「AI 只能一问一答」这个默认假设。',
        "metrics": [('人设漂移 0%', ''), ('时间线矛盾 0%', ''), ('证据响应 100%', ''), ('36 轨迹 / 216 轮', ''), ('单测 39', '')],
        "points": ['<b>先定评测口径再调产品</b>：定义人设漂移、时间线矛盾、提前剧透三项指标，36 条轨迹 216 轮实跑全部降到 0%。', '<b>证据击穿响应 25%→100%</b>：出示物证后 NPC 必须改口，这个「必须反应」的约束是玩法成立的关键。', '<b>Python↔JS 35 步对齐</b>：判定逻辑双端一致，避免「网页上好玩但算分是假的」。'],
        "term": '<span class="b">破绽法庭 · Persona Eval</span>\n轨迹 36 条 / 216 轮对话\n──────────────────────────────────────────────\n人设漂移        25.0%  →  <span class="g">0.0%</span>\n时间线矛盾      33.3%  →  <span class="g">0.0%</span>\n提前剧透        91.7%  →  <span class="g">0.0%</span>\n证据击穿响应    25.0%  →  <span class="g">100.0%</span>\nUnit Tests      <span class="g">39 / 39 OK</span>',
        "foot": [('在线试玩', './11-courtroom-bluff/web/index.html', '打开 Demo'), ('源码', 'https://github.com/yeyocy/yeyocy.github.io/tree/main/11-courtroom-bluff', '11-courtroom-bluff'), ('验证', None, 'python tests.py && python eval.py')],
    },
    {
        "num": '14',
        "title": '黄金 3 秒实验室 HookLab',
        "tags": ['在线可玩', '短剧'],
        "one": '短剧开头的 X 光片：0–30 秒逐秒留存预测 + 4 种开篇 A/B 双曲线 + 可直接导出的分镜。',
        "metrics": [('准确 91.7%', ''), ('Spearman 0.828', ''), ('断崖召回 94.4%', ''), ('Holdout 0.911', ''), ('单测 44', '')],
        "points": ['<b>把「好不好看」拆成分秒级的可测项</b>：60 集标注 + 12 集 holdout，逐秒留存预测准确率 91.7%，排序相关性 ρ=0.828（holdout 0.911）。', '<b>断崖式流失点识别 94.4%</b>：观众在哪一秒划走，能定位到具体台词与画面。', '<b>能直接用于生产</b>：输出可灵/即梦的分镜格式，不是只给一个分数。'],
        "term": '<span class="b">HookLab · Retention X-Ray</span>\n训练集 60 集｜Holdout 12 集\n──────────────────────────────────────────────\n逐秒留存准确率    <span class="g">91.7%</span>\nSpearman ρ        <span class="g">0.828</span>  (Holdout <span class="g">0.911</span>)\n断崖流失召回      <span class="g">94.4%</span>\nUnit Tests        <span class="g">44 / 44 OK</span>',
        "foot": [('在线试玩', './14-hook-lab/web/index.html', '打开 Demo'), ('源码', 'https://github.com/yeyocy/yeyocy.github.io/tree/main/14-hook-lab', '14-hook-lab'), ('验证', None, 'python tests.py && python eval.py')],
    },
    {
        "num": '23',
        "title": '海桥狂潮 · Bridge Rush 3D',
        "tags": ['在线可玩', '3D 休闲复刻', 'Three.js PBR'],
        "one": 'Three.js r147 PBR + 5 张 AI 贴图复刻 3D 海桥数值门射击玩法：无外链 CDN，双击本地与 GitHub Pages 零报错运行，并配 1500 局 Bot 自动漏斗校准。',
        "metrics": [('s1 80.0%', ''), ('s2 53.8%', ''), ('s3 27.0%', ''), ('RV 空投 +73.0pp', ''), ('200 关质检 100%', ''), ('0.0006ms/帧', '')],
        "points": ['<b>三大 3D 关卡 + 无尽冲分</b>：海桥初战 / 黄金炮台峡谷 / 极光冰川尸潮，含 12 管旋转黄金加特林炮台、红翻蓝冲击波、轨道轰炸与 138→152 BPM 动态电子摇滚配乐。', '<b>AI 生成贴图与纯本地打包</b>：5 张 AI 生成 PBR 贴图与 Three.js 内联进本地脚本，外链 CDN 为 0，支持 PC 拖拽与手机单手触屏。', '<b>1500 局仿真漏斗 + 商业化实验</b>：500 局/档校准出 80.0% / 53.8% / 27.0% 难度梯度；同种子对照实测开局 RV 空投把困难关拉至 100%（+73.0 pp），并在策划案给出收敛成中盘限时支援的建议。', '<b>关卡质检与决策回放</b>：200 关波次初检 49.0% 自动修复至 100%（均 1.295 步），`explain.js` 可打印每步四因子效用评分。'],
        "term": '<span class="b">Bridge Rush 3D · 1500-Game Funnel</span>\n200 关生成质检   49.0% → <span class="g">100.0%</span> (avg 1.295 fixes)\n──────────────────────────────────────────────\ns1 海桥初战        <span class="g">80.0%</span>  (kills 187.1)\ns2 黄金炮台        <span class="g">53.8%</span>  (kills 190.7)\ns3 尸潮绝境        <span class="y">27.0%</span>  → RV空投 <span class="g">100.0%</span> (+73.0pp)\n1000 局耗时        <span class="g">388.9 ms</span> (0.0006 ms/帧)',
        "foot": [('在线试玩', './23-ai-bridge-rush/web/index.html', '打开 Demo'), ('策划案', 'https://github.com/yeyocy/yeyocy.github.io/blob/main/23-ai-bridge-rush/DESIGN_DOC.md', 'DESIGN_DOC.md'), ('源码', 'https://github.com/yeyocy/yeyocy.github.io/tree/main/23-ai-bridge-rush', '23-ai-bridge-rush'), ('验证', None, 'node evaluate.js && node explain.js')],
    },
    {
        "num": '21',
        "title": '三消叠叠乐 · Tile Trinity',
        "tags": ['在线可玩', '立体三消复刻'],
        "one": '纯原生 Canvas 2D 复刻立体半格堆叠三消：含冰冻牌、盲盒暗格、三件套道具与激励复活流程，1500 局 Bot 试跑校准漏斗。',
        "metrics": [('lv1 73.0%', ''), ('lv3 56.6%', ''), ('lv5 23.2%', ''), ('道具提效 +49.4pp', ''), ('200 关质检 100%', ''), ('0.0277ms/步', '')],
        "points": ['<b>完整玩法与微创新</b>：12 套矢量图标 + 7 格消除槽 + 3 格暂存区，加入冰冻牌融化、盲盒翻面、连击五声音阶音效，含 5 关递进拓扑与每日挑战。', '<b>道具转化 A/B 实测</b>：lv5 地狱关无道具通关率 23.2%，允许 1× 移出 + 1× 洗牌后提至 72.6%（+49.4 pp），量化验证卡点道具消耗期望。', '<b>200 关可解校验与回放</b>：初检 67.5% 自动修复至 100%，`explain.js` 逐帧回放 match3 / pair / unlock / trayRisk 四因子效用决策。'],
        "term": '<span class="b">Tile Trinity · 1500-Game Funnel</span>\n200 关可解质检   67.5% → <span class="g">100.0%</span> (avg 0.325 fixes)\n──────────────────────────────────────────────\nlv1 新手爽局       <span class="g">73.0%</span>  (峰值占槽 6.24/7)\nlv3 十字迷阵       <span class="g">56.6%</span>  (峰值占槽 6.53/7)\nlv5 地狱试炼       <span class="y">23.2%</span>  → 道具 <span class="g">72.6%</span> (+49.4pp)\n1000 局耗时        <span class="g">1424.2 ms</span> (0.0277 ms/步)',
        "foot": [('在线试玩', './21-ai-game-trinity/web/index.html', '打开 Demo'), ('策划案', 'https://github.com/yeyocy/yeyocy.github.io/blob/main/21-ai-game-trinity/DESIGN_DOC.md', 'DESIGN_DOC.md'), ('源码', 'https://github.com/yeyocy/yeyocy.github.io/tree/main/21-ai-game-trinity', '21-ai-game-trinity'), ('验证', None, 'node evaluate.js && node explain.js')],
    },
    {
        "num": '22',
        "title": '三体·试炼场 · AI 战术对抗',
        "tags": ['在线可玩', '4 态 FSM + 效用'],
        "one": '20×20 俯视角 1v2 战术对抗原型：双 AI 对手运行 Scout/Chase/Ambush/Retreat 四态状态机与效用评分，棋盘实时标出状态与伏击预测格。',
        "metrics": [('easy 72.6%', ''), ('normal 52.0%', ''), ('hard 27.0%', ''), ('BFS 200 关 100%', ''), ('0.0939ms/回合', '')],
        "points": ['<b>从失衡到校准的实测迭代</b>：初版 1v2 数值失衡导致 Bot 胜率仅 3.8% / 1.4% / 2.2%，重平衡 AI 步速与打断机制后，仅改 `config.json` 权重达成 72.6% / 52.0% / 27.0% 梯度。', '<b>AI 生成关卡 BFS 连通质检</b>：200 关初检 41.5%（含封闭区域与过近刷新），自动修复后通过率 100%（均 0.99 步）。', '<b>可解释决策回放与观战</b>：支持 1x–10x 观战与决策日志导出，`explain.js` 可打印每回合 4 态效用分数明细。'],
        "term": '<span class="b">Trinity Duel · FSM + Utility Eval</span>\n200 关 BFS 质检    41.5% → <span class="g">100.0%</span> (avg 0.99 fixes)\n──────────────────────────────────────────────\neasy   Bot 胜率    <span class="g">72.6%</span>  (AI 11.0% / 平 16.4%)\nnormal Bot 胜率    <span class="g">52.0%</span>  (AI 26.8% / 平 21.2%)\nhard   Bot 胜率    <span class="y">27.0%</span>  (AI 48.6% / 平 24.4%)\n1000 局耗时        <span class="g">2836.8 ms</span> (0.0939 ms/回合)',
        "foot": [('在线试玩', './22-ai-game-duel/web/index.html', '打开 Demo'), ('源码', 'https://github.com/yeyocy/yeyocy.github.io/tree/main/22-ai-game-duel', '22-ai-game-duel'), ('验证', None, 'node evaluate.js && node explain.js')],
    },
]

SUPPORT = [('04', '劳动争议请求权引擎', '案情 → 逐要件判断 → 金额精确到分。829 条法条全文、6 类请求权要件模型、Decimal 精确计算。', '829 条法条 · 22/22 单测 · 检索 73.3%', 'https://github.com/yeyocy/yeyocy.github.io/tree/main/04-labor-calc'), ('05', '案件办理 Agent（8 专员）', '拆成 8 个职责独立专员，共享 CaseMemory 协作；当事人追问算钱与律师多材料交叉找矛盾两条流水线。', '12/12 评测 · 一致性 100% · 7 专员链路 73ms', 'https://github.com/yeyocy/yeyocy.github.io/tree/main/05-legal-agent')]

OTHERS = [('03', '法律 AI 工作流编排', 'Skill 契约 + 声明式 DAG + 失败降级', '10 Skill / 3 流程'), ('08', '律所办案工作台', '4 类诉讼程序期限推算 + 文书生成', '15+ 条期间规则'), ('09', '商品页诊断器', '搜索覆盖 / 转化要素 / 广告法合规三类检查', '召回 93.5% · F1 96.7%'), ('10', '内容选题工作流', '主题+人群+痛点 → 5 条可执行选题卡', '25 选题 · 通过率 90%'), ('07', '法条检索选型实验', 'BM25 基线 / 语义鸿沟量化 / 混合检索增益', '+30pp 至 73.3%'), ('01', '合同条款风险审查（早期）', 'ContractAgent 的前身，15 条规则版', '召回 76.2%'), ('02', '法律 AI 回答评测（早期）', '四维体检：引用/推理/立场/越权', '8/8 回归'), ('06', '大模型回答审计（早期）', '给豆包/DeepSeek 做金额与引用质检', '零误报')]


# ══════════════════════════════════════════════════════════
# 渲染函数（原文件的一部分，反向重建时补回）
# ══════════════════════════════════════════════════════════

def esc(s: str) -> str:
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _foot_html(foot: list) -> str:
    out = []
    for item in foot:
        label, href, text = item
        if href:
            out.append(f'<span>{esc(label)}：<a href="{href}" target="_blank">{esc(text)}</a></span>')
        else:
            out.append(f'<span>{esc(label)}：<code>{esc(text)}</code></span>')
    return "".join(out)


def _metrics_html(metrics: list) -> str:
    return "".join(f'<span class="m">{esc(m)}</span>' for m, *_ in metrics)


def _tags_html(tags: list) -> str:
    return "".join(f'<span class="p-tag">{esc(t)}</span>' for t in tags)


def _points_html(points: list) -> str:
    # points 里含 <b> 等标签，不能再 esc
    return "".join(f"<li>{p}</li>" for p in points)


def render_flagship() -> str:
    f = FLAGSHIP
    return f"""    <div class="proj core">
      <div class="p-hd">
        <span class="p-num">{f['num']}</span>
        <span class="p-title">{esc(f['title'])}</span>
        {_tags_html(f['tags'])}
      </div>
      <p class="p-one">{f['one']}</p>
      <div class="p-metrics">{_metrics_html(f['metrics'])}</div>
      <div class="p-body">
        <ul class="points">{_points_html(f['points'])}</ul>
        <pre class="term">{f['term']}</pre>
      </div>
      <div class="p-foot">{_foot_html(f['foot'])}</div>
    </div>
"""


def render_core(p: dict) -> str:
    return f"""    <div class="proj core">
      <div class="p-hd">
        <span class="p-num">{p['num']}</span>
        <span class="p-title">{esc(p['title'])}</span>
        {_tags_html(p['tags'])}
      </div>
      <p class="p-one">{p['one']}</p>
      <div class="p-metrics">{_metrics_html(p['metrics'])}</div>
      <div class="p-body">
        <ul class="points">{_points_html(p['points'])}</ul>
        <pre class="term">{p['term']}</pre>
      </div>
      <div class="p-foot">{_foot_html(p['foot'])}</div>
    </div>
"""
