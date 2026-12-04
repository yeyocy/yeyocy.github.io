# 交接文档 · 律策（劳动争议案件办理 Agent）

> ⚠️ **本文件是精简版，已过时。请用同目录下的 `交给AI的完整说明.md`（806 行，内容为本文超集）。**
> 已知过时点：§5 P0-1 的 GitHub 上传方案（"传整个 ai-career"）已被推翻——根目录 `resume/` 含简历隐私，正确做法是新建发布目录只复制 02/04/08/05。详见完整说明第 9 节。
>
> 以下内容仅作快速浏览用。
> 最后更新：2026-12-03

---

## 0. 一句话说清这是什么

一个**劳动争议案件办理 Agent**：用户描述纠纷 → 模型自主选工具办案 → 输出可主张金额 + 法条依据 + 仲裁申请书。

不是聊天机器人的关键区别：**金额不让模型算**（走确定性公式）、**法条引用可校验**（829 条全文库）、**当事人信息本地脱敏后才送模型**。

**当前归属人**：李成业（北京农学院法学大四，2027 届），这个项目的作用是**求职作品集**，目标岗位是 AI 产品经理 / AI 评测 / 法律科技方向。所以评判标准不只是"能跑"，还要"陌生人能看懂、能验证"。

---

## 1. 现状速览（截至 2026-12-03）

| 项 | 状态 |
|---|---|
| 核心流程 | ✅ 跑通。8 步、可主张 84,000 元、有报告 |
| 评测回归 | ✅ `eval.py` 12/12 全过（金额与人工基线一致） |
| 端到端冒烟 | ✅ `tests/smoke_chat.py` 通过（咨询路径 + 案情路径） |
| Web 交互 | ✅ `/` 落地页、`/client` 对话页、`/console` 调试页 |
| 上传 + OCR | ✅ 图片走模型读图，txt/docx/pdf 走文本抽取 |
| 本地脱敏 | ✅ 身份证/手机/座机/邮箱/银行卡/带称谓人名 |
| 对外 README | ✅ 已重写为对外版（246 行，含 3 张真实截图） |
| 工程化 | ✅ requirements.txt / .gitignore ×2 / Dockerfile / .dockerignore |
| 产品文档 | ✅ `docs/product/` 四份（PRD、竞品、用户测试包、成本模型） |
| **Git 仓库** | ❌ **没有。一次 commit 都没有。这是最大缺口** |
| **公网部署** | ❌ **没有。现在只有 localhost:8005，别人打不开** |
| 真实用户测试 | ❌ 没有。执行包已备好，等人去跑 |

---

## 2. 目录地图

```
E:\ai-career\                          ← 构建上下文（Docker 需要这一层）
├── Dockerfile                         ← 构建上下文必须是本目录
├── .dockerignore
├── 02-legal-eval\                     ← 【依赖】法条语料
├── 04-labor-calc\                     ← 【依赖】金额计算引擎 + 12 案例集
│   ├── lc\                            ← claims/elements/extract 等
│   └── data\
│       ├── laws_full.json             ← 829 条法条全文
│       └── cases\nl_cases.json        ← 12 个评测案例（nl01–nl12）
├── 08-lawfirm\                        ← 【依赖】文书生成引擎
└── 05-legal-agent\                    ← 本项目
    ├── server.py           516 行     ← FastAPI：路由 + 对话层 + 脱敏 + OCR
    ├── cli.py                         ← 命令行入口
    ├── eval.py             107 行     ← 12 案例回归
    ├── README.md           246 行     ← 对外版（已可直接上传）
    ├── 上传到GitHub.md      89 行     ← 含 6 段 commit 拆分命令
    ├── 启动服务.bat                    ← 双击常驻启动（重要，见 §6）
    ├── requirements.txt                ← 5 个依赖
    ├── endpoints.json                 ← 公开模板（只有 key_name，无 key）
    ├── endpoints.local.json           ← 【私有·已 gitignore】真实端点
    ├── llm_endpoint.json              ← 【私有·已 gitignore】旧配置
    ├── agent\
    │   ├── planner.py      508 行     ← 多端点加载 + function calling + 两级降级
    │   ├── loop.py         260 行     ← ReAct 循环 + 参数类型矫正 + 循环防护
    │   ├── tools.py        533 行     ← 工具集 + 法条索引
    │   ├── memory.py        97 行     ← Facts / drafts / turns
    │   ├── materials.py    248 行     ← 材料目录
    │   ├── specialists.py  258 行     ← 分角色
    │   ├── team.py         181 行     ← 团队模式
    │   ├── personas.py     153 行     ← 人设
    │   ├── report.py        89 行     ← 报告渲染
    │   └── usage.py         47 行     ← token 计量埋点
    ├── web\
    │   ├── landing.html    11 KB      ← 项目落地页
    │   ├── client.html     31 KB      ← 主交互页（苹果极简风）
    │   └── index.html      13 KB      ← 旧调试页（/console）
    ├── docs\
    │   ├── screenshots\               ← 3 张真实截图（Playwright 生成）
    │   ├── make_shots.py              ← 截图脚本（用本机 Chrome）
    │   └── product\                   ← 4 份产品文档 + CSV + 实测原始数据
    ├── tools\measure_cost.py          ← token 实测脚本（可复现）
    ├── tests\smoke_chat.py            ← 端到端冒烟
    └── data\
        ├── case_demo\                 ← 5 份演示材料（合同/解除通知/工资条/聊天/考勤）
        └── uploads\                   ← 【运行时产物·已 gitignore】
```

---

## 3. 怎么跑起来

### 3.1 环境

- Windows 11，Python 3.12
- **必须用这个解释器**（PATH 里的 `python` 缺依赖）：
  ```
  C:\Users\zhangsan\AppData\Local\Programs\Python\Python312\python.exe
  ```
- 工作目录必须是 `E:\ai-career\05-legal-agent`（它靠相对路径找 02/04/08）
- 或用环境变量指定：`set LEGAL_ROOT=E:\ai-career`

### 3.2 起服务

```bash
cd /e/ai-career/05-legal-agent
"C:/Users/zhangsan/AppData/Local/Programs/Python/Python312/python.exe" -m uvicorn server:app --host 127.0.0.1 --port 8005
```

或者让用户**双击 `启动服务.bat`**（更可靠，原因见 §6 坑 1）。

页面：
- `http://127.0.0.1:8005/` → 落地页
- `http://127.0.0.1:8005/client` → 主交互页
- `http://127.0.0.1:8005/console` → 旧调试页
- `http://127.0.0.1:8005/api/health` → 健康检查

### 3.3 验证（改完代码必跑）

```bash
# 不需要服务：12 案例回归，必须 12/12
python eval.py

# 需要服务：端到端冒烟（咨询 + 案情两条路径）
python tests/smoke_chat.py

# 命令行单跑一个案例
python cli.py --case nl01 --planner llm --simulate
```

**基线**：`eval.py` 输出 12/12；`smoke_chat.py` 显示 8 步左右、84,000 元左右、状态 ok。如果低于这个数就是你改坏了。

### 3.4 模型配置

`endpoints.json`（公开模板）只写 `key_name`，不写 key。运行期读取顺序：

1. 环境变量
2. `~/.dsh/.credentials.yaml` 里的对应 key_name

当前主力：`DeepSeek 官方`，`key_name = DS_OFFICIAL_API_KEY`，base_url `https://api.deepseek.com`，model `deepseek-chat`。

> ⚠️ **为什么叫 `DS_OFFICIAL_API_KEY` 而不是 `DEEPSEEK_API_KEY`**：`~/.dsh/.credentials.yaml` 里有一个 `refs:` 段含旧的 `DEEPSEEK_API_KEY`，而 key 加载用的是正则，会先匹配到旧的那个。别改回去。

---

## 4. 已经做完的事（不用重做）

按时间倒序，只说结论：

1. **发布前整理**（12-03）
   - 拆出 `endpoints.json`（公开模板）和 `endpoints.local.json`（私有）
   - loader 改成优先读 local，读不到再读模板
   - 全目录扫过，**无明文 key**
   - `endpoints.local.json`、`llm_endpoint.json`、`data/uploads/`、`*.ocr.txt`、`build/` 全进 gitignore
   - `tools.py` 的 `ROOT` 支持 `LEGAL_ROOT` 环境变量（原来硬编码 `parents[2]`，单独 clone 会崩）
2. **对外 README 重写**：3 张真实截图 + 对比表 + 架构图 + 12 案例评测表 + 隐私边界 + 已知边界
3. **产品文档四件套** `docs/product/`
   - `01-PRD.md`：用户、场景、MVP 范围、**明确砍掉的 4 项及理由**、指标、4 条待验证假设
   - `02-竞品对比.md`：法蝉 2,998 元/年、北大法宝法规库 3,600 元/年、律爱多 1,500 元/年、法宝 MCP 900 次免费；含 3 条"未核实"标注（故意留的，面试时说"这个我没核实"比胡编可信）
   - `03-用户测试执行包.md`：5 人画像、3 张任务卡、逐字主持脚本、汇总口径（104 行）
   - `04-成本模型.md`：实测数字（见下）
4. **成本实测**：加了 `agent/usage.py` 埋点 + `tools/measure_cost.py`
   - 单次咨询 **946 tokens**，$0.0004
   - 一次完整办案 **16,819 tokens**（8 次调用），约 **¥0.005**
   - **缓存命中 87%**（系统提示词固定在前面，这是结构性省钱点）
   - 结论：API 成本可忽略，真正的成本是人工复核
5. **智能对话层**（12-02）
   - `/api/chat`：模型先判意图 → 咨询直接答 / 案情进 agent 流程
   - 用 `[MODE]/[REPLY]` 标记协议替代 JSON（JSON 会被模型输出里的未转义引号搞崩）
   - 多轮历史 `CHATS`
6. **本地脱敏**：`_mask_pii()`，`/api/upload` 4 个返回点都返回 `text` + `masked`；前端默认展示脱敏稿 + 🛡 徽标 + "查看原文"切换
7. **Agent 核心修过的坑**（这些别改回去）
   - `_coerce_args()`：模型会把 `top_k` 传成 `"3"`，切片报错；用 `inspect.signature` 转类型，并兼容 `from __future__ import annotations` 导致的字符串注解
   - 状态字段 `memory.draft` → `memory.drafts` 不一致导致的 `loop_detected`，已统一
   - 循环防护两层：任意历史 `(tool,args)` 重复 → 有文书则优雅收尾；同一工具连发 3 次（参数不同也算）→ 强制收尾。**`calc_claim` 除外**（连续算多个请求权是合法的）

---

## 5. 还缺什么 —— 接下来要做的

按优先级排，**P0 不做完，前面所有工作等于白做**。

### P0-1　建 git 仓库并分 commit（没有人能替，必须做）

现在 `E:\ai-career` 和 `05-legal-agent` 都**没有 `.git`**，一次 commit 都没有。面试官看到"无提交历史"，第一反应是"是不是套壳"。

做法见 `上传到GitHub.md` 第 3 节，已经拆好 6 条 commit：

```
feat: 多端点配置与原生 function calling
fix: 工具参数类型强转 + 三重循环检测
feat: 意图分流对话层
feat: 上传 OCR 与本地隐私脱敏
docs: 重写 README、补充截图与架构说明
test: 12 案例回归评测
```

> 补一条建议：`docs/product/` 四件套是在这之后做的，指南里没覆盖，可以再加一条
> `git add docs/product && git commit -m "docs: PRD / 竞品对比 / 用户测试包 / 成本模型"`。

**上传前必须确认**：`git status` 里**不能出现** `endpoints.local.json` 和 `llm_endpoint.json`。

**还有一个待决策的问题**：这个仓库该传什么？
- 方案 A：只传 `05-legal-agent` → 别人 clone 跑不起来（缺 02/04/08），README 得写清依赖，说服力打折
- 方案 B：传整个 `ai-career`（10 个项目）→ 能跑，但会把其他作品一起公开，且要再扫一遍全目录有无隐私数据
- **建议**：如果只想要这一个项目能被跑起来，**方案 C** 更稳 —— 传整个 `ai-career`，但在 README 顶部说明"本项目位于 `05-legal-agent/`，其余目录是历史作品"

### P0-2　公网部署

现在只有 `localhost:8005`。简历上写链接、面试官当场点开，打不开就等于没有。

- `Dockerfile` 已写好（在 `E:\ai-career\Dockerfile`），**但从未实测构建过**（本机没装 Docker）
- 构建上下文必须是 `ai-career` 根目录：`docker build -f Dockerfile -t legal-agent .`
- 平台建议 Render（免费额度够、能直接读 Dockerfile、支持 `$PORT` 注入）
- 部署时**必须配环境变量** `DEEPSEEK_API_KEY`（或 `DS_OFFICIAL_API_KEY`），不要打进镜像
- **首次部署时要盯着的点**：`04-labor-calc/data/laws_full.json` 体积较大，注意构建时间；`.dockerignore` 已排除 `endpoints.local.json`

### P1-1　用户测试（只有本人能做）

材料全备好了：`docs/product/03-用户测试执行包.md` + `用户测试记录表.csv`。

找 5 个人，各做 3 个任务（问咨询 / 传聊天截图 / 描述纠纷），只记录**卡在哪、说了什么**，不解释功能。

测完把数据给我（或下一个 Agent），要产出的是 **1 页测试报告**：完成率、卡点、2 条改进。这份报告是面试"有没有用户反馈"的唯一答案。

### P1-2　60 秒录屏

双击 `启动服务.bat` → Win+G 录三段：
1. 问一句咨询（展示不像机器）
2. 传一张微信截图（展示 OCR + 脱敏打码）
3. 输一段案情（展示 84,000 元 + 报告）

### P2　已知边界（可以优化，但不阻塞投递）

| 边界 | 说明 | 优化方向 |
|---|---|---|
| 人名脱敏只覆盖带称谓场景 | "申请人：李四"能打码，聊天记录里的昵称罩不住 | 上 NER 就得把原文外发，和"本地脱敏"卖点冲突，**刻意没做**。这是设计取舍，不是缺陷 |
| 只做劳动争议 | 其他领域没接 | 数据结构和 tool 注册已支持扩展 |
| 12 案例是自建的 | 不是公开基准 | 想升级可以找真实裁判文书构造 |
| 无用户账号体系 | 会话存在内存里，重启丢 | 刻意砍掉的，见 PRD |
| Dockerfile 未实测 | 本机无 Docker | 部署时顺手验证 |
| `07-legal-rag` 未接入 | 检索增强还没接到 05 | 可做，但优先级低于部署 |

---

## 6. 坑（血泪，别重复踩）

**坑 1：Bash 工具起的后台进程会被回收。**
用工具后台起 uvicorn，命令一结束进程就被杀，表现为"昨天好的，今天 8005 拒绝连接"。所以交付演示要用 `启动服务.bat` 让用户双击，别依赖后台进程。

**坑 2：Git Bash 的 `curl` 走系统代理，健康检查会假报错（502 / 10061）。**
验证服务请用 Python 直连：
```bash
python -c "import urllib.request,json;print(json.loads(urllib.request.urlopen('http://127.0.0.1:8005/api/health',timeout=10).read()))"
```

**坑 3：模型输出 JSON 必崩。**
回答里带英文引号就会让 `json.loads` 失败。已换成 `[MODE]/[REPLY]` 标记协议，**不要再改回 JSON**。

**坑 4：中转站大多不支持 function calling。**
已测过：DeepSeek 中转、GLM、xcmapi、zayu、WB2API 全部失败（503 no_healthy_account / 502 upstream forbidden / 不遵守 JSON / 截断）。**只有 DeepSeek 官方 `deepseek-chat` 稳定支持 `tool_calls`**。

**坑 5：`taiga` 的 `gpt-6.2-sol` 已经退款停用，不要启用。**
`endpoints.local.json` 里还留着条目（带"已弃用勿启用"标注），别手贱打开。

**坑 6：`05` 不是独立项目。**
它 import `04-labor-calc/lc`、读 `04/data/laws_full.json`、`02/data/*.json`、`08-lawfirm/firm`。单独 clone 05 必崩。`LEGAL_ROOT` 是唯一解药。

---

## 7. 关键设计决策（面试会问，别改）

**为什么金额不让模型算？**
大模型算钱会错，且错了没人能复核。金额走 `04-labor-calc` 的确定性公式，模型只负责判断题和调度工具。可复核 = 可信。

**为什么有 ScriptedPlanner？**
纯 LLM 不稳定，纯脚本不智能。两级降级：function calling → JSON 文本 → 脚本兜底。演示时永远有东西能跑出来。

**为什么咨询不进办案流程？**
早期版本所有消息都进流程，用户问"讲点维权案例"被当成案情去追问"入职日"。这是把卷宗流程硬套在闲聊上，体验极差。现在先判意图。

**为什么脱敏只做确定性字段？**
身份证/手机/银行卡是正则能穷举的，做得到 100%。人名要全量识别就得用 NER，而 NER 要把原文发给模型 —— 那就破坏了"模型全程不见原文"这个卖点。所以刻意只做确定性字段。**这个边界在面试时是加分项，说明知道取舍。**

---

## 8. 给接手 Agent 的硬约束

1. **不要动** `endpoints.local.json`、`llm_endpoint.json`（含私有端点和 key 名）
2. **不要**把任何 `sk-` 开头的字符串写进代码、文档、配置模板
3. **不要**把 `data/uploads/` 里的真实材料提交进仓库
4. 改完任何代码**必须**跑 `eval.py`，要求 12/12；改了对话层再加跑 `tests/smoke_chat.py`
5. **不要**把 `/api/chat` 改回必走 agent 流程（会退回到"不智能"的老问题）
6. **不要**改回 JSON 协议、不要去掉 `_coerce_args`、不要放开 `calc_claim` 的连发限制
7. 涉及删除/重命名用户文件的操作，先问

---

## 9. 一句话总结缺口

> 技术上已经不缺东西了。缺的是**三件"让别人能看见、能验证"的事**：
> ① 建 git 仓库并上传（20 分钟，但没做等于零）
> ② 公网部署（半小时，收益最大）
> ③ 5 个人的真实测试（半天，只有本人能做）
>
> 做完这三件，这个作品就从"自己电脑里能跑"变成"能拿去面试"。
