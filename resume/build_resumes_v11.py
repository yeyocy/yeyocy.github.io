"""6 版针对性简历生成器（v11）：一份 CSS + 一套共享信息 + 每版差异配置。

为什么用生成器而不是手写 6 份 HTML：
- CSS 一处改，6 版同步
- 内容差异显式写在配置里，改一个 bullet 不用碰 HTML
- 59 个岗位的微调版也能从这里派生
"""

import json
import pathlib

OUT = pathlib.Path(__file__).parent

CSS = """
  @page { size: A4; margin: 9.5mm 11.5mm; }
  * { box-sizing: border-box; }
  html, body { margin: 0; padding: 0; }
  body {
    font-family: "Microsoft YaHei", "PingFang SC", "Source Han Sans SC", sans-serif;
    font-size: 9.5pt; line-height: 1.38; color: #111;
    -webkit-print-color-adjust: exact; print-color-adjust: exact;
  }
  h1 { font-size: 18.5pt; margin: 0 0 2px; letter-spacing: 3px; font-weight: 700; }
  .target { font-size: 10.2pt; font-weight: 700; color: #0b4f9e; margin: 0 0 2px; }
  .meta { font-size: 8.6pt; color: #333; margin: 0 0 4px; }
  .meta span { display: inline-block; margin-right: 7px; white-space: nowrap; }
  .meta a { color: #0b4f9e; text-decoration: none; font-weight: 600; }
  .intro {
    font-size: 9.2pt; color: #222; margin: 0 0 1px; text-align: justify;
    padding: 4px 8px; background: #f4f7fb; border-left: 3px solid #0b4f9e;
  }
  h2 {
    font-size: 10.5pt; margin: 6.5px 0 3px; padding-bottom: 1px;
    border-bottom: 1.2px solid #0b4f9e; color: #0b4f9e;
    letter-spacing: 1px; font-weight: 700;
  }
  h2 .en { font-size: 7.6pt; color: #7a9ac0; font-weight: 400; letter-spacing: 0; margin-left: 6px; }
  .item { margin: 0 0 3px; }
  .row { display: flex; align-items: baseline; }
  .org { font-weight: 700; font-size: 9.9pt; }
  .role { color: #333; margin-left: 6px; font-size: 9.4pt; }
  .plink { margin-left: 6px; font-size: 8.2pt; font-weight: 600; }
  .plink a { color: #0b4f9e; text-decoration: none; }
  .date { margin-left: auto; color: #555; font-size: 9pt; white-space: nowrap; padding-left: 8px; }
  ul { margin: 1px 0 0; padding-left: 13px; }
  li { margin: 0 0 1px; text-align: justify; }
  li::marker { color: #0b4f9e; }
  .sub { font-size: 9pt; color: #555; margin: 0; }
  .todo { color: #c00000; font-weight: 700; }
  .skills p { margin: 0 0 1px; text-align: justify; }
  .skills b { color: #0b4f9e; }
"""

COMMON = {
    "name": "李成业",
    "meta": [
        "男 · 2004.12",
        "北京",
        "19103999136",
        "2910428628@qq.com",
        "微信：yeyocy",
        '作品集：<a href="https://yeyocy.github.io">yeyocy.github.io</a>',
        'GitHub：<a href="https://github.com/yeyocy">github.com/yeyocy</a>',
    ],
    "edu": {
        "org": "北京农学院", "role": "法学（法学学士）", "date": "2023.09 – 2027.06",
        "sub": "",
    },
}

# ── 可复用的 bullet 片段 ─────────────────────────────────────
B = {
    "p1_arch": "<b>双引擎架构与可逆脱敏上云</b>：将合同审查拆成「条款定位 → <b>112 条本地规则</b>（33 部校验法条，区分法定依据与实务建议）→ 可选云端语义层」；为解企业隐私顾虑，设计<b>本机可逆假名化</b>（动态提取主体/简称/人名/自定义词）+ <b>金额等比缩放</b> + <b>日期随机平移</b> + 发送前对照预览，回传后精确还原原文字符区间，已开源并发布 <b>55.8 MB</b> Windows 桌面便携版（38 项单测全过）。",
    "p1_eval": "<b>评测体系与迭代流程</b>：定义定位准确、引用可溯、等级恰当、不越权四维标准；从早期 CLI 版（21 标注点，召回 76.2%）迭代至跨 6 类合同的离线评测集（12 份合同含 4 份强负样本、7 项干扰词用例），精确风险规则<b>准确率 100%、召回 96.15%、强负样本零误报、原文定位 100%</b>；刻意保留 1 处自然语言月度付款漏检作为真实边界样本。",
    "p1_eval_short": "<b>评测验证</b>：构建跨 6 类合同的离线评测集（12 份含 4 份强负样本），精确风险规则<b>准确率 100%、召回 96.15%、强负样本零误报</b>，并支持一键导出分节 Word 审查意见书。",
    "p4_rag": "<b>结构化推理与 RAG 检索落地</b>：829 条法条逐条对账，按「请求权 → 构成要件 → 举证责任 → 金额」确定性算钱（22/22 自测通过）；针对口语问法与法条术语的「语义鸿沟」（BM25 基线低 60 点），通过<b>领域术语映射 + 混合检索</b>将检索命中率提升 <b>+30pp 至 73.3%</b>（15 条标注验证）。",
    "p5_agent": "<b>多专员案件办理 Agent</b>：拆分为 <b>8 个职责独立专员</b>，通过共享 CaseMemory 协作（避免多 Agent 无效对话），覆盖当事人追问算钱与律师多材料交叉找矛盾双流水线；12 项评测全通过、一致性 <b>100%</b>、7 专员链路耗时 <b>73ms</b>。",
    "p6_audit": "<b>大模型回答审计与质量评测器</b>：搭建四维回答评分器（引用准确 / 推理可溯 / 立场恰当 / 越权检查，8/8 回归通过），以确定性引擎作标准答案质检豆包、DeepSeek 输出，实现<b>零误报</b>并反向抓出自身精度与时效 2 处 bug。",
    "p8_lawfirm": "<b>律所办案工作台（ToB 流程工具化）</b>：覆盖 4 类诉讼程序、15+ 条附带法条依据的法定期间推算规则与 3 类文书自动生成，按办案阶段动态收敛告警，替代传统手工台账。",
    "p5_lex": "<b>合规词库</b>：按广告法第九条（绝对化用语）、第二十八条（虚假宣传）、价格欺诈规定建词库，<b>30+ 词条</b>每条带规范依据与替换建议，输出可直接给商家看——宁可少报不可误报，误报多了运营就不看了。",
    "p5_eval": "<b>商品页合规诊断评测</b>：7 个人工标注样本、42 个标注点，<b>召回 93.5%、准确 100%、F1 96.7%</b>；刻意保留 1 处「规则覆盖不到」的委婉功效表述边界样本，避免合规场景编造依据。",
    "p5_three": "<b>三类检查</b>：搜索覆盖（标题长度 / 类目词 / 属性词 / 堆砌）、转化要素（价格锚点 / 信任背书 / 卖点结构）、广告法合规，一次输入三类输出，问题分「必须改」与「可选优化」两层。",
    "p6_struct": "<b>五种内容结构</b>：痛点型 / 对比型 / 清单型 / 故事型 / 反常识型，每种带「适合什么目标」与「容易出什么问题」——结构判断比句式重要。",
    "p6_platform": "<b>平台约束前置</b>：小红书 20 字硬上限、抖音前 3 秒钩子、公众号需小标题、视频号偏中年用户，选题阶段就按平台生成，而不是写完再改。",
    "p6_score": "<b>可执行性评分卡</b>：6 项硬检查（标题长度 / 钩子强度 / 结构完整 / 有 CTA / 无违规词 / 上下文齐全），≥5 分标「可直接用」；缺对比对象或真实结果时标「待补」而不硬凑。",
    "p6_eval": "<b>评测</b>：4 个平台 × 5 场景共 25 条选题，可直接用 22 条、平均 5.4/6、检查项通过率约九成；信息不全场景下 5 条只有 2 条可用，验证工具不会替人编造事实。",
    "i_ai_compliance": "<b>内容权属与 AI 场景检索</b>：就学习机用户上传内容的权属与侵权风险做法律检索，结合 <b>AI 助手等产品场景</b>形成检索报告，涉及训练数据授权、生成内容权属、生成内容标识，供内部合规梳理参考。",
    "i_pip": "<b>个人信息保护</b>：参与学而思网校 App 收集场景梳理，起草上线前合规检查清单（权限与功能对应、告知同意、第三方 SDK 披露、未成年人监护人同意）。",
    "i_contract": "<b>合同初审</b>：完成市场推广、采购类合同初审 <b>80+ 份</b>，整理出审查要点与模板——高频重复风险是后来做审查工具的直接起因。",
    "i_contract_short": "完成市场推广、采购类合同初审 <b>80+ 份</b>，整理出条款审查要点与合同模板。",
    "i_gaotu": "审核多区域主体、多业务线合同，核查条款合规性与履约风险；参与业务风控，输出风险提示与处理建议；参与不同地区主体设立方案的法律论证。",
    "i_byte": "<b>区域招聘执行</b>：参与抖音生活服务 在<b>川渝、广东</b>两地的招聘小组，独立承担初面邀约（日均 6 人）与<b>群面主持</b>（每周 2 场），记录表达、抗压、岗位认知等评价维度；跟进候选人从初面到入职全流程，累计发出 20+ 个 offer，入职率约 80%。",
    "i_law": "整理卷宗 20+ 份，参与 10+ 起案件的资料整理与文书撰写；承担开庭通知传达，成功率 80% 以上。",
    "p1_mt": "<b>业务痛点工具化（ContractAgent）</b>：基于在好未来初审 80+ 份商务合同里反复出现的风险，业余借助 AI 独立落地合同智能审查桌面端（含 112 条审查要点与脱敏保护，已开源），将单份合同初审检查标准化。",
    "p5_mt": "<b>商业合规与效率工具（商品页诊断 / 选题卡）</b>：围绕电商与内容运营场景搭建商品页搜索/转化/广告法合规检查器与四平台选题卡工具，体现较强的商业敏锐度与 把流程写成 SOP 的能力。",
    "p11_court": "<b>破绽法庭（在线可玩 · 非聊天框范式）</b>：设计「物证手牌 + 心理防线 + 拍桌亮证 + SVG 证言时间线冲突红线」三栏博弈与 PM 评测后台；36 轨迹 216 轮实跑人设漂移/时间线矛盾/提前剧透全降 <b>0%</b>、证据击穿响应 <b>25%→100%</b>（39 单测 + Python↔JS 35 步对齐）。",
    "p12_policy": "<b>灰产攻防实验室 PolicyWar（在线可玩 · 策略算账）</b>：搭建 6 类灰产变异引擎 + 120 条标注集（60 灰产 + 60 易误杀好商家）+ L0/L1/L2 三层检测，网格搜索 <b>3,864 组参数</b>，召回 <b>31.7%→100%</b>、误杀 <b>61.7%→1.7%</b>、净 GMV <b>-34.7→+52.0 万/天</b>（56 单测 + 0.4ms 重算）。",
    "p13_radar": "<b>OfferRadar（在线可玩 · 0 号用户验证）</b>：集成 18 类 JD 高危坑位排雷（召回 <b>100%</b>、Holdout <b>80%</b>、优质岗误报 <b>0%</b>）、AI 味 0–100 诊断台与 90 条脱敏 A/B 漏斗复盘（自然口语较模板转化提升 <b>+28.9pp，p=0.007</b>；37 单测含零隐私扫描）。",
    "c_sunshine": "<b>北京农学院阳光心灵社 · 社长（2024.09 – 2025.06）</b>：主持校内读书分享活动、带队开展读书班持续共读，统筹校园音乐会与社团嘉年华等大型校级活动。",
    "c_reporter": "统筹记者团整体工作，负责学校官微选题策划、内容撰写、排版设计与拍摄——<b>内容生产与选题判断</b>的实际训练。",
    "c_reporter_mt": "统筹校级记者团日常运转与排期管理，负责官微选题策划、内容撰写、排版拍摄全流程落地，具备良好的<b>跨人协同、统筹执行与结果交付</b>能力。",

    # ══ v11 新增：评测线（案例体：问题 → 标准 → 数据 → 结论）═════════
    "g_cite": "<b>cite-guard · 法条引证校验（问题：模型引的法条到底存不存在）</b>：定五类判定口径并区分「确定错误」与「无法核验」——只有条号超出该法现行总条数才判编造，范围内但本地无全文一律转人工，避免误判真实条文。132 条受控集准确率 <b>98.5%</b>，34 条手写 holdout <b>91.2%</b>（95%CI 82.3–100%，不参与调参），问题样本拦截 <b>97.9%</b>、干净样本误伤 0%；Python↔JS 166/166 一致，44 项单测。",
    "g_cite_short": "<b>cite-guard 引证校验</b>：五类判定 + 「核不了」与「是错的」严格分开；gold <b>98.5%</b> / holdout <b>91.2%</b> / 拦截 97.9% / 44 单测。",
    "g_evalset": "<b>eval-set-builder · 评测集工坊（问题：怎么保证标注标准可执行）</b>：把 rubric 做成可校验规格（8 项检查含「每级必须有反例」「必须划清不适用范围」），双人交叉标注 72 条、四维平均 Kappa <b>0.836</b>，自动定位 25 处分歧并保留分歧理由（最弱维度 risk 0.740 即下一步要改的地方）；带注入验证的泄漏检查、分层切分与标注任务单导出，45 项单测。",
    "g_evalset_short": "<b>eval-set-builder 评测集工坊</b>：rubric 8 项校验 + 双人 Kappa <b>0.836</b> + 分歧定位 + 泄漏注入验证，45 单测。",
    "g_board": "<b>法条幻觉榜（问题：真实模型的实际引证表现）</b>：33 个真实法律咨询问题 × 8 个模型，原样留存回答后用自研引擎逐条核引证，按「确定错误 / 疑似 / 无法核验 / 通过」四档统计——不把无法核验算成错误，否则模型越老实给法条越被冤枉。",
    "g_hook": "<b>HookLab · 短剧 0–30 秒逐秒留存预测</b>：60 集标注 + 12 集 holdout，准确率 <b>91.7%</b>、排序相关性 ρ <b>0.828</b>（holdout 0.911）、断崖流失召回 <b>94.4%</b>，输出可直接用于可灵/即梦的分镜格式。",
    "g_radar": "<b>OfferRadar · JD 雷区识别与 A/B 漏斗</b>：18 类高危坑位，40 条真实 JD 召回 <b>100%</b>、优质岗误报 0%（holdout 80%）；90 条脱敏投递记录显示自然口语较模板话术回复率提升 <b>+28.9pp（p=0.007）</b>。",
    "g_policy": "<b>PolicyWar · 策略取舍算账</b>：6 类灰产变异 + 120 条标注集，网格搜索 <b>3,864 组</b>参数，召回 31.7%→<b>100%</b>、误杀 61.7%→<b>1.7%</b>、净 GMV -34.7 万→<b>+52 万/天</b>。",
    "g_court": "<b>破绽法庭 · 非聊天框范式 + 人设评测</b>：物证手牌 + 心理防线 + 证言时间线冲突三栏博弈；36 轨迹 216 轮实跑，人设漂移/时间线矛盾/提前剧透全降 <b>0%</b>，证据击穿响应 25%→<b>100%</b>。",
    "i_court_mt": "高频对接案件当事人，独立承担开庭通知传达与情绪安抚工作（传达成功率 <b>80%+</b>），锻炼出极强的<b>高压沟通、突发情况应对与细心履约</b>能力；另在厚坤律所整理卷宗 20+ 份。",
}

VERSIONS = {
    "v1_ai_pm": {
        "fs": "9.1pt",
        "title": "AI 产品经理",
        "file": "李成业_AI产品经理_2027届_v11",
        "target": "求职意向：AI 产品经理（2027 届 · 实习 / 校招）",
        "intro": "法学背景，在好未来、高途做过法务实习（涉及 AI 产品内容与个人信息合规），在字节做过业务招聘实习。业余独立完成并开源 <b>11 个可运行项目（300+ 项单测）</b>：合同审查桌面端（可下载，F1 98.04%）、法条引证校验（holdout 91.2%）、评测集工坊（标注 Kappa 0.836）、策略沙盒（净 GMV +52 万/天）与两个非聊天框交互实验。习惯先定评测口径再写产品，每个项目都留可复现的数字与一条能跑的命令。求职 AI 产品经理。",
        "projects": [
            {"org": "ContractAgent · 企业合同审查台（桌面版 · 可逆脱敏）", "role": "独立完成", "date": "2026.11 – 至今",
             "links": [("GitHub", "https://github.com/yeyocy/ContractAgent"), ("v4.0桌面版", "https://github.com/yeyocy/ContractAgent/releases/tag/v4.0")],
             "bullets": ["p1_arch", "p1_eval"]},
            {"org": "cite-guard · 法条引证校验（可挂进 Agent 的校验步骤）", "role": "独立完成", "date": "2026.12",
             "links": [("在线试玩", "https://yeyocy.github.io/15-cite-guard/web/index.html")],
             "bullets": ["g_cite"]},
            {"org": "eval-set-builder · 评测集工坊（rubric → 可交付数据集）", "role": "独立完成", "date": "2026.12",
             "links": [("在线试玩", "https://yeyocy.github.io/16-eval-set-builder/web/index.html")],
             "bullets": ["g_evalset"]},
            {"org": "PolicyWar · 策略取舍沙盒 / 破绽法庭 · 非聊天框交互", "role": "独立完成", "date": "2026.12",
             "links": [("PolicyWar", "https://yeyocy.github.io/12-policy-war/web/index.html"), ("破绽法庭", "https://yeyocy.github.io/11-courtroom-bluff/web/index.html")],
             "bullets": ["g_policy", "g_court"]},
        ],
        "internships": [
            {"org": "字节跳动 · 抖音生活服务", "role": "HR 招聘方向实习生", "date": "2026.01 – 2026.03", "bullets": ["i_byte"]},
            {"org": "好未来（学而思）", "role": "法务实习生 · AI 产品合规方向", "date": "2025.09 – 2025.12",
             "bullets": ["i_ai_compliance", "i_pip", "i_contract"]},
            {"org": "高途", "role": "法务实习生", "date": "2025.03 – 2025.06", "bullets": ["i_gaotu"]},
        ],
        "campus": None,
        "skills": [
            ("基础资质", "<b>CET-4（502 分）</b> · <b>C1 驾驶证</b> · Word / Excel / PPT · Python（AI 辅助全栈与评测工程）"),
            ("AI 生态与 Agent", "深度使用 <b>Gemini Pro / ChatGPT Plus / DeepSeek API</b>，熟悉多模型推理/长文本/成本选型边界；长期实战 <b>Antigravity / DeepSeek Harness / Codex / Claude Code</b> 等多款 AI Agent（300+ 次协作），具备 MCP、CDP 自动化与多模型排错能力"),
            ("AI 产品方法", "非聊天框交互范式设计 · 策略帕累托算账 · RAG 检索调优 · 多 Agent 边界设计 · 可逆脱敏上云 · 评测集构建与 Bad Case 归因"),
        ],
    },
    "v2_ai_ops": {
        "fs": "9.0pt",
        "title": "AI 产品运营",
        "file": "李成业_AI产品运营_2027届_v11",
        "target": "求职意向：AI 产品运营 / 增长运营 / 综合运营（2027 届 · 实习 / 校招）",
        "intro": "做过校官微与阳光心灵社组织统筹，也在字节、好未来、高途做过招聘与法务合规实习。业余围绕增长、合规、内容与 C 端交互独立完成并开源 14 个 AI 产品（190+ 单测，3 款支持浏览器免登录在线体验，见 GitHub 主页总览）。求职 AI 产品运营。",
        "projects": [
            {"org": "在线可玩 AI 产品（PolicyWar / OfferRadar / 破绽法庭）", "role": "独立完成", "date": "2026.12",
             "links": [("PolicyWar", "https://yeyocy.github.io/12-policy-war/web/index.html"), ("OfferRadar", "https://yeyocy.github.io/13-offer-radar/web/index.html"), ("破绽法庭", "https://yeyocy.github.io/11-courtroom-bluff/web/index.html")],
             "bullets": ["p12_policy", "p13_radar", "p11_court"]},
            {"org": "内容选题工作流 & ContractAgent 桌面端", "role": "独立完成", "date": "2026.11 – 至今",
             "links": [("GitHub总览", "https://github.com/yeyocy")],
             "bullets": ["p6_platform", "p6_score", "p1_eval_short"]},
        ],
        "internships": [
            {"org": "字节跳动 · 抖音生活服务", "role": "HR 招聘方向实习生", "date": "2026.01 – 2026.03", "bullets": ["i_byte"]},
            {"org": "好未来（学而思）", "role": "法务实习生 · 合规与流程方向", "date": "2025.09 – 2025.12",
             "bullets": ["i_ai_compliance", "i_pip", "i_contract"]},
            {"org": "高途", "role": "法务实习生", "date": "2025.03 – 2025.06", "bullets": ["i_gaotu"]},
        ],
        "campus": {"org": "北京农学院阳光心灵社 · 校大学生记者团", "role": "社长 / 团长", "date": "2024.09 – 2025.06", "bullets": ["c_sunshine", "c_reporter"]},
        "skills": [
            ("基础资质", "<b>CET-4（502 分）</b> · <b>C1 驾驶证</b> · Python（AI 辅助）· Word / Excel / PPT"),
            ("内容与增长", "选题策划 · 文案撰写 · 社群与活动统筹 · 多平台适配（小红书/抖音/公众号/视频号）· A/B 漏斗复盘与指标定义"),
            ("AI 生态与工具", "深度使用 <b>Gemini Pro / ChatGPT Plus / DeepSeek API</b> 与多款 AI Agent（300+ 次协作），独立上线并开源 14 个 AI 工具与作品集站点"),
        ],
    },
    "v3_ai_eval": {
        "fs": "8.4pt",
        "title": "AI 评测与研究",
        "file": "李成业_AI评测研究_2027届_v11",
        "target": "求职意向：AI 评测 / 内容质量 / AI 策略评估（2027 届 · 实习 / 校招）",
        "intro": "法学背景，在好未来、高途做过法务实习。独立搭建并开源多套带标注集、Holdout 泛化集与双端对齐校验的 AI 评测体系（11 个项目 / 300+ 单测）：引证校验 gold 98.5% / holdout 91.2%、标注一致性 Kappa 0.836、短剧留存 ρ 0.828。习惯先定口径再跑数据，并把「核不了」和「是错的」严格分开。求职 AI 评测与研究。",
        "projects": [
            {"org": "cite-guard · 法条引证校验（五类判定 + 双数据集分开报）", "role": "独立完成", "date": "2026.12",
             "links": [("在线试玩", "https://yeyocy.github.io/15-cite-guard/web/index.html")],
             "bullets": ["g_cite"]},
            {"org": "eval-set-builder · 评测集工坊（一致性 / 分歧 / 泄漏）", "role": "独立完成", "date": "2026.12",
             "links": [("在线试玩", "https://yeyocy.github.io/16-eval-set-builder/web/index.html")],
             "bullets": ["g_evalset", "g_board"]},
            {"org": "在线可玩评测矩阵（破绽法庭 / PolicyWar / HookLab）", "role": "独立完成", "date": "2026.12",
             "links": [("破绽法庭", "https://yeyocy.github.io/11-courtroom-bluff/web/index.html"), ("PolicyWar", "https://yeyocy.github.io/12-policy-war/web/index.html"), ("HookLab", "https://yeyocy.github.io/14-hook-lab/web/index.html")],
             "bullets": ["g_court", "g_policy", "g_hook"]},
            {"org": "ContractAgent v4 · 离线评测集与 RAG 检索落地", "role": "独立完成", "date": "2026.11 – 至今",
             "links": [("GitHub", "https://github.com/yeyocy/ContractAgent")],
             "bullets": ["p1_eval", "p4_rag"]},
        ],
        "internships": [
            {"org": "字节跳动 · 抖音生活服务", "role": "HR 招聘方向实习生", "date": "2026.01 – 2026.03", "bullets": ["i_byte"]},
            {"org": "好未来（学而思）", "role": "法务实习生 · AI 产品合规方向", "date": "2025.09 – 2025.12",
             "bullets": ["i_ai_compliance", "i_pip", "i_contract"]},
            {"org": "高途", "role": "法务实习生", "date": "2025.03 – 2025.06", "bullets": ["i_gaotu"]},
        ],
        "campus": None,
        "skills": [
            ("基础资质", "<b>CET-4（502 分，可读英文 benchmark 文档）</b> · <b>C1 驾驶证</b> · Excel（透视表/函数）· Python 评测脚本 · 结构化数据清洗"),
            ("评测体系", "评测集与 Holdout 泛化集构建 · 强负样本与对抗样本设计 · Precision/Recall/F1 与卡方检验 · Python↔JS 跨语言对齐 · Bad Case 归因"),
            ("AI 生态与工具", "深度使用 <b>Gemini Pro / ChatGPT Plus / DeepSeek API</b>（300+ 次协作），熟悉多模型能力边界；熟练使用多款 AI Agent 做回归脚本与自动化验证"),
        ],
    },
    "v4_ec_ops": {
        "fs": "10.2pt",
        "title": "电商运营",
        "file": "李成业_电商运营_2027届_v11",
        "target": "求职意向：电商运营 / 店铺运营（2027 届 · 实习）",
        "intro": "法学背景，做过 80+ 份合同的逐条核对和字节业务招聘，也在校官微做过选题、撰写和拍摄。独立做了电商商品页诊断工具（搜索覆盖、转化要素、广告法合规）与多平台选题卡工具（见作品集）。求职电商运营。",
        "projects": [
            {"org": "商品页诊断器：搜索 / 转化 / 合规三类检查", "role": "独立完成", "date": "2026.11 – 至今",
             "links": [("GitHub 源码", "https://github.com/yeyocy/yeyocy.github.io/tree/main/09-ecom-diagnose")],
             "bullets": ["p5_three", "p5_lex", "p5_eval"]},
            {"org": "内容选题工作流：多平台选题卡生成器", "role": "独立完成", "date": "2026.11 – 至今",
             "links": [("GitHub 源码", "https://github.com/yeyocy/yeyocy.github.io/tree/main/10-content-workflow")],
             "bullets": ["p6_platform", "p6_score"]},
        ],
        "internships": [
            {"org": "好未来（学而思）", "role": "法务实习生（合同与合规）", "date": "2025.09 – 2025.12",
             "bullets": ["i_contract", "i_pip"]},
            {"org": "字节跳动 · 抖音生活服务", "role": "HR 招聘方向实习生", "date": "2026.01 – 2026.03", "bullets": ["i_byte"]},
            {"org": "校大学生记者团", "role": "团长（内容运营）", "date": "2024.09 – 2025.02", "bullets": ["c_reporter"]},
        ],
        "campus": {"org": "高途 · 法务实习生", "role": "多业务线合同与风控", "date": "2025.03 – 2025.06", "bullets": ["i_gaotu"]},
        "skills": [
            ("基础资质", "<b>CET-4</b> · <b>C1 驾驶证</b> · 广告法与价格表述合规"),
            ("电商运营", "商品上下架 · 标题与详情优化 · 活动提报 · 订单与库存核对 · 数据报表 · 竞品与价格监控"),
            ("内容", "选题策划 · 文案撰写 · 排版设计 · 拍摄 · 小红书/抖音内容形态"),
            ("数据与工具", "Excel（透视表 / VLOOKUP / 条件格式）· 后台数据整理 · 飞书多维表格 · AI 办公提效工具（累计 300+ 次协作）"),
        ],
    },
    "v5_ec_content": {
        "fs": "10.2pt",
        "title": "内容电商与跨境",
        "file": "李成业_内容电商跨境_2027届_v11",
        "target": "求职意向：内容电商 / 直播运营 / 跨境电商运营（2027 届 · 实习）",
        "intro": "在校做过官微的选题、撰写、排版和拍摄（记者团团长），也在字节抖音生活服务做过区域招聘、在好未来做过内容合规。把选题拆解做成了四平台选题卡工具和商品页合规诊断器（见作品集）。求职内容电商方向。",
        "projects": [
            {"org": "内容选题工作流：四平台选题卡生成器", "role": "独立完成", "date": "2026.11 – 至今",
             "links": [("GitHub 源码", "https://github.com/yeyocy/yeyocy.github.io/tree/main/10-content-workflow")],
             "bullets": ["p6_struct", "p6_platform", "p6_eval"]},
            {"org": "商品页诊断器：选品与详情页的合规/转化检查", "role": "独立完成", "date": "2026.11 – 至今",
             "links": [("GitHub 源码", "https://github.com/yeyocy/yeyocy.github.io/tree/main/09-ecom-diagnose")],
             "bullets": ["p5_three", "p5_lex"]},
        ],
        "internships": [
            {"org": "校大学生记者团", "role": "团长（内容运营）", "date": "2024.09 – 2025.02", "bullets": ["c_reporter"]},
            {"org": "字节跳动 · 抖音生活服务", "role": "HR 招聘方向实习生", "date": "2026.01 – 2026.03", "bullets": ["i_byte"]},
            {"org": "好未来（学而思）", "role": "法务实习生（内容合规与合同）", "date": "2025.09 – 2025.12",
             "bullets": ["i_ai_compliance", "i_contract_short"]},
        ],
        "campus": {"org": "北京厚坤律师事务所 · 昌平区人民法院", "role": "律师助理 / 实习", "date": "2024.07–2024.09 / 2026.04–2026.06",
                   "bullets": ["i_law"]},
        "skills": [
            ("基础资质", "<b>CET-4（可读英文产品资料）</b> · <b>C1 驾驶证</b> · Excel · AI 效率工具（累计 300+ 次协作）"),
            ("内容", "选题策划 · 文案撰写 · 排版设计 · 拍摄 · 爆款结构拆解 · 多平台适配（小红书/抖音/公众号/视频号）"),
            ("电商", "商品页与详情优化 · 达人对接 · 直播跟播流程 · 选品与竞品分析 · 跨境平台基础（B2B/B2C）"),
            ("合规", "广告法极限词 · 价格表述 · 功效宣称 · 内容标识（可直接用于素材初审）"),
        ],
    },
    "v6_ops_strategy": {
        "fs": "9.1pt",
        "title": "产品运营与策略",
        "file": "李成业_产品运营策略_2027届_v11",
        "target": "求职意向：产品运营 / 策略运营 / 内容与社区运营（2027 届 · 实习 / 校招）",
        "intro": "做过字节区域招聘、好未来/高途合规风控与校级社团/官微统筹。习惯把复杂业务拆成可算账的策略模型与自动化工具，独立完成并开源 14 个项目（190+ 单测，3 款可浏览器免登录直接体验，见作品集与 GitHub 总览）。求职产品运营与策略方向。",
        "projects": [
            {"org": "在线可玩策略矩阵（PolicyWar / OfferRadar / 破绽法庭）", "role": "独立完成", "date": "2026.12",
             "links": [("PolicyWar", "https://yeyocy.github.io/12-policy-war/web/index.html"), ("OfferRadar", "https://yeyocy.github.io/13-offer-radar/web/index.html"), ("破绽法庭", "https://yeyocy.github.io/11-courtroom-bluff/web/index.html")],
             "bullets": ["p12_policy", "p13_radar", "p11_court"]},
            {"org": "ContractAgent · 企业合同审查台（流程拆解 + 可逆脱敏 + 评测）", "role": "独立完成", "date": "2026.11 – 至今",
             "links": [("GitHub", "https://github.com/yeyocy/ContractAgent"), ("桌面版", "https://github.com/yeyocy/ContractAgent/releases/tag/v4.0")],
             "bullets": ["p1_arch", "p1_eval_short"]},
        ],
        "internships": [
            {"org": "字节跳动 · 抖音生活服务", "role": "HR 招聘方向实习生", "date": "2026.01 – 2026.03", "bullets": ["i_byte"]},
            {"org": "好未来（学而思）", "role": "法务实习生 · 流程与合规", "date": "2025.09 – 2025.12",
             "bullets": ["i_contract", "i_pip", "i_ai_compliance"]},
            {"org": "高途", "role": "法务实习生", "date": "2025.03 – 2025.06", "bullets": ["i_gaotu"]},
        ],
        "campus": {"org": "北京农学院阳光心灵社 · 校大学生记者团", "role": "社长 / 团长", "date": "2024.09 – 2025.06", "bullets": ["c_sunshine", "c_reporter"]},
        "skills": [
            ("基础资质", "<b>CET-4（502 分）</b> · <b>C1 驾驶证</b> · Python（AI 辅助）· Word / Excel / PPT"),
            ("策略与运营", "风控/合规帕累托算账 · 增长 A/B 漏斗分析 · SOP 整理 · 大型校园活动与内容统筹 · 跨团队协作"),
            ("AI 生态与工具", "深度使用 <b>Gemini Pro / ChatGPT Plus / DeepSeek API</b> 与多款 AI Agent（300+ 次协作），独立开源 14 个 AI 工具与在线作品集"),
        ],
    },
    "v7_mt_bd": {
        "fs": "9.3pt",
        "title": "管培生与商业拓展",
        "file": "李成业_管培生商业拓展_2027届_v11",
        "target": "求职意向：管培生 / 新零售运营管理 / 商业拓展与策略（2027 届 · 实习 / 校招）",
        "intro": "具备字节跳动抖音生活服务招聘、好未来与高途商务法务及基层法院多段一线实践，熟悉业务目标对齐、合同风控与高压高频沟通。大二任阳光心灵社社长与校记者团团长统筹大型活动落地，并独立开源 14 个商业效率与策略工具（见 GitHub 主页总览）。抗压强、执行力强、持有 C1 驾照，愿扎根一线快速成长。",
        "internships_first": True,
        "projects": [
            {"org": "商业效率与风控工具集（ContractAgent / PolicyWar）", "role": "独立完成", "date": "2026.11 – 至今",
             "links": [("GitHub总览", "https://github.com/yeyocy"), ("作品集", "https://yeyocy.github.io")],
             "bullets": ["p1_mt", "p12_policy"]},
        ],
        "internships": [
            {"org": "字节跳动 · 抖音生活服务", "role": "HR 招聘方向实习生（业务对接）", "date": "2026.01 – 2026.03", "bullets": ["i_byte"]},
            {"org": "好未来（学而思）", "role": "法务实习生 · 商务合同与合规", "date": "2025.09 – 2025.12",
             "bullets": ["i_contract", "i_pip", "i_ai_compliance"]},
            {"org": "高途", "role": "法务实习生 · 多业务线合同与风控", "date": "2025.03 – 2025.06", "bullets": ["i_gaotu"]},
            {"org": "北京市昌平区人民法院 / 北京厚坤律师事务所", "role": "一线办案与当事人沟通实习", "date": "2026.04–06 / 2024.07–09", "bullets": ["i_court_mt"]},
        ],
        "campus": {"org": "北京农学院阳光心灵社 · 校大学生记者团", "role": "社长 / 团长", "date": "2024.09 – 2025.06", "bullets": ["c_sunshine", "c_reporter_mt"]},
        "skills": [
            ("基础资质", "<b>CET-4（502 分）</b> · <b>C1 驾驶证（可出差/跑客户/接受轮岗）</b>"),
            ("商业与沟通", "业务需求对齐 · 群面组织与表达 · 高压情绪沟通 · 商务合同与经营损益测算 · 大型活动统筹排期"),
            ("数据与办公", "Excel（数据透视表 / VLOOKUP）· 飞书多维表格 · Word / PPT · 主流 AI 办公提效工具（300+ 次实战）"),
        ],
    },
}


def render(key: str, v: dict) -> str:
    meta = "".join(f"<span>{m}</span>" for m in COMMON["meta"])
    edu = COMMON["edu"]
    fs = v.get("fs", "9.5pt")
    css = CSS.replace("font-size: 9.5pt", f"font-size: {fs}")
    parts = [
        "<!doctype html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\">",
        f"<title>李成业 - {v['title']} - 简历</title><style>{css}</style></head><body>",
        f"<h1>{COMMON['name']}</h1>",
        f"<p class=\"target\">{v['target']}</p>",
        f"<p class=\"meta\">{meta}</p>",
        f"<p class=\"intro\">{v['intro']}</p>",
        "<h2>教育背景<span class=\"en\">EDUCATION</span></h2>",
        f"<div class=\"item\"><div class=\"row\"><span class=\"org\">{edu['org']}</span>"
        f"<span class=\"role\">{edu['role']}</span><span class=\"date\">{edu['date']}</span></div>"
        + (f"<p class=\"sub\">{edu['sub']}</p>" if edu["sub"] else "") + "</div>",
    ]

    def append_projects():
        parts.append("<h2>项目经历<span class=\"en\">PROJECTS</span></h2>")
        for p in v["projects"]:
            link_html = ""
            if p.get("links"):
                anchors = " · ".join(f'<a href="{u}">{lbl}</a>' for lbl, u in p["links"])
                link_html = f'<span class="plink">[{anchors}]</span>'
            parts.append(
                f"<div class=\"item\"><div class=\"row\"><span class=\"org\">{p['org']}</span>"
                f"<span class=\"role\">{p['role']}</span>{link_html}<span class=\"date\">{p['date']}</span></div><ul>"
            )
            for b in p["bullets"]:
                parts.append(f"<li>{B[b]}</li>")
            parts.append("</ul></div>")

    def append_internships():
        parts.append("<h2>实习经历<span class=\"en\">INTERNSHIP</span></h2>")
        for it in v["internships"]:
            date = "<span class=\"todo\">【待填时间】</span>" if it["date"] == "TODO" else it["date"]
            parts.append(
                f"<div class=\"item\"><div class=\"row\"><span class=\"org\">{it['org']}</span>"
                f"<span class=\"role\">{it['role']}</span><span class=\"date\">{date}</span></div><ul>"
            )
            for b in it["bullets"]:
                parts.append(f"<li>{B[b] if b in B else b}</li>")
            parts.append("</ul></div>")

    if v.get("internships_first"):
        append_internships()
        append_projects()
    else:
        append_projects()
        append_internships()

    c = v.get("campus")
    if c:
        parts.append("<h2>校园与其他<span class=\"en\">CAMPUS</span></h2>")
        parts.append(
            f"<div class=\"item\"><div class=\"row\"><span class=\"org\">{c['org']}</span>"
            f"<span class=\"role\">{c['role']}</span><span class=\"date\">{c['date']}</span></div><ul>"
        )
        for b in c["bullets"]:
            parts.append(f"<li>{B[b] if b in B else b}</li>")
        parts.append("</ul></div>")

    parts.append("<h2>技能<span class=\"en\">SKILLS</span></h2><div class=\"skills\">")
    for label, text in v["skills"]:
        parts.append(f"<p><b>{label}：</b>{text}</p>")
    parts.append("</div></body></html>")
    return "".join(parts)


def main():
    made = []
    for key, v in VERSIONS.items():
        html = render(key, v)
        path = OUT / f"{v['file']}.html"
        path.write_text(html, encoding="utf-8")
        made.append(str(path))
        print("wrote", path)
    (OUT / "_versions.json").write_text(json.dumps(
        [{"key": k, "title": v["title"], "file": v["file"]} for k, v in VERSIONS.items()],
        ensure_ascii=False, indent=1), encoding="utf-8")
    return made


if __name__ == "__main__":
    main()
