# 律策（劳动争议案件办理 Agent）· 完整交接说明

> **这份文件怎么用**：新开一个对话，把整份文件贴进去，末尾加一句"按第 9 节开始做"。
> AI 读完就能接手，不需要它自己探索仓库。
>
> **最后核实时间**：2026-12-03 19:30
> **文件位置**：`E:\ai-career\05-legal-agent\交给AI的完整说明.md`

---

# 第 0 节 · 给 AI 的开场指令

你是接手一个**已完成 80%、缺最后一公里交付**的项目的编码助手。请先做完下面三件事再动手：

1. **读** `E:\ai-career\05-legal-agent\README.md`（对外版，246 行）——了解项目对外怎么讲
2. **跑** `cd E:\ai-career\05-legal-agent && python eval.py`——确认基线 12/12，如果不是 12/12，先修好再往下做
3. **报**一句话结论：基线是否通过、当前缺什么

然后按 **第 9 节** 的 P0 → P1 → P2 顺序执行。每一节都写了"怎么做 / 完成标准 / 失败怎么办"，照着做即可，**不要重新设计，不要重构已经跑通的流程**。

---

# 第 1 节 · 这个人是谁、为什么有这个项目

**使用者**：李成业，北京农学院法学本科大四，2027 届，北京。

**这个项目的用途**：**求职作品集**，不是商业产品。

**目标岗位**（按优先级）：
1. AI 产品经理 / AI 产品实习
2. AI 评测 / 数据标注与质量
3. 法律科技（LegalTech）方向

**这意味着评判标准不一样**：不是"代码写得多漂亮"，而是——

> 陌生人点开链接能看懂 → 面试官问细节能答上 → 证明这个人想清楚了产品和取舍。

所以第 9 节的待办里，**没有一条是"再加个功能"**。全是"让别人能看见、能验证"。

**他的短板（客观存在，不要粉饰）**：
- 双非院校
- 法考主观题未过（客观题已过）
- 无正式 AI 产品实习经历
- 项目此前是 demo，无真实用户

**所以这个项目的唯一使命**：把"我有能力"变成"有东西可以验证"。

---

# 第 2 节 · 项目是什么

## 一句话

用户描述劳动纠纷 → 模型自主选择工具办案 → 输出**可主张金额 + 法条依据 + 仲裁申请书**。

## 它和"套壳聊天框"的三个本质区别

| 维度 | 通用聊天助手（豆包/ChatGPT） | 本项目 |
|---|---|---|
| 算钱 | 模型自己算，会错且无法复核 | 走 `04-labor-calc` 确定性公式，每步可验算 |
| 法条 | 可能编造条文号 | 829 条全文库，`check_citations` 校验是否存在/是否废止/条号是否越界 |
| 隐私 | 截图原图直接上传云端 | 身份证/手机/银行卡在**本地正则打码后**才发模型 |

## 硬数字（全部实测，可直接写进简历）

| 指标 | 数值 | 怎么来的 |
|---|---|---|
| 完整办案步数 | 8 步 | `cli.py --case nl01 --planner llm` |
| 案例结论金额 | 84,000 元 | 同上，与人工基线一致 |
| 评测通过率 | 12/12 | `eval.py` |
| 法条全文库 | 829 条 | 劳动合同法 98 + 劳动法 107 + 社保法 98 + 民法典 526 |
| 请求权类别 | 6 类 | 违法解除 / 经济补偿 / 二倍工资 / 加班费 / 年休假 / 代通知金 |
| 单次咨询 token | 946 | `tools/measure_cost.py` |
| 单次办案 token | 16,819（8 次调用） | 同上 |
| 缓存命中率 | 87% | 同上（系统提示词固定在前面） |
| 单次办案成本 | ≈ ¥0.005 | 同上 |
| Agent 工具数 | 14 个 | `agent/tools.py` |
| 后端路由 | 10 个 | `server.py` |

> ⚠️ **12/12 怎么解释**：这是"12 个自建案例与人工基线的金额一致性"，不是模型准确率。样本小，只能说明回归没退化。被问到必须这么说，不能吹成 100% 准确率。

---

# 第 3 节 · 技术架构

## 3.1 三层结构

```
┌─────────────────────────────────────────────────────────┐
│  表现层  web/landing.html · client.html · index.html     │
│          （苹果极简风，无框架，单文件）                    │
├─────────────────────────────────────────────────────────┤
│  服务层  server.py  (FastAPI, 516 行, 10 个路由)          │
│          对话层 / 意图分流 / 上传 OCR / 本地脱敏           │
├─────────────────────────────────────────────────────────┤
│  Agent 层  agent/                                        │
│    planner.py  三级降级：function calling → JSON → 脚本   │
│    loop.py     ReAct 循环 + 参数类型矫正 + 循环防护        │
│    tools.py    14 个工具 + 829 条法条索引                 │
│    memory.py   Facts / drafts / turns                    │
│    materials.py 材料目录 · team.py 团队 · personas.py 人设 │
├─────────────────────────────────────────────────────────┤
│  复用层（同级目录，非本项目代码）                          │
│    04-labor-calc/lc    金额计算 + 要件判断                │
│    08-lawfirm/firm     文书生成                          │
│    02-legal-eval/data  法条语料                          │
│    04-labor-calc/data/laws_full.json  829 条全文          │
└─────────────────────────────────────────────────────────┘
```

## 3.2 Planner 的三级降级（核心设计，别动）

```
① 原生 function calling（DeepSeek 官方 deepseek-chat）
   ↓ 端点不支持 tools / 返回空
② JSON 文本模式（要求模型输出 {"tool":...,"args":...}）
   ↓ JSON 解析失败
③ ScriptedPlanner（确定性脚本，永远能跑出结果）
```

**为什么要有第三级**：演示时不能白屏。纯 LLM 不稳定，纯脚本不智能，两级互补。

**关键约束**：目前**只有 DeepSeek 官方 `deepseek-chat` 稳定支持 `tool_calls`**。测过失败的有：DeepSeek 各类中转、GLM、xcmapi、zayu、WB2API（症状：503 no_healthy_account / 502 upstream forbidden / 不遵守 JSON / 输出截断）。

## 3.3 Loop 的三重防护（踩坑换来的，别改回去）

| 防护 | 触发条件 | 行为 |
|---|---|---|
| 参数类型矫正 | 模型把 `top_k` 传成 `"3"` | `_coerce_args()` 用 `inspect.signature` 转 int/float/bool，兼容字符串化注解 |
| 任意历史重复 | 同一 `(tool, args)` 出现过 | 已有文书 → 优雅收尾为 ok；无文书 → `loop_detected` |
| 同工具连发 | 同一工具连续 3 次（参数不同也算） | 强制收尾。**`calc_claim` 除外**（连算多个请求权是合法的） |

## 3.4 14 个工具

**核心办案（8 个）**

| 工具 | 作用 |
|---|---|
| `extract_facts` | 从自然语言抽结构化事实（入职日/月薪/解除方式…） |
| `ask_user` | 追问缺失字段，同一问题只问一次 |
| `analyze_claims` | 六类请求权逐要件分析（成立/不成立/待补证） |
| `calc_claim` | 复核某项请求权金额与计算式 |
| `search_statute` | 829 条全文检索 |
| `get_statute` | 按法律名+条号精确取原文 |
| `check_citations` | 校验引用是否存在/废止/越界 |
| `write_report` | 写最终报告 |

**律师模式 · 材料处理（4 个）**

| 工具 | 作用 |
|---|---|
| `ingest_materials` | 读目录，逐份识别类型（合同/解除通知/工资条/聊天/考勤） |
| `build_timeline` | 抽日期事件，按时间排序 |
| `cross_check` | 同一事实在不同材料里说法不一致 → 标出来 |
| `write_casefile` | 汇总成案卷 |

**程序与文书（2 个）**

| 工具 | 作用 |
|---|---|
| `docket` | 期限推算（答辩/举证/上诉/审限）带法条依据 |
| `draft` | 生成仲裁申请书 / 证据清单 / 案件摘要 |

> 📌 **重要发现**：材料处理的 4 个工具**已经存在且能用**，但"上传文件 → 自动调用 `ingest_materials` → 生成案卷"这条链路**还没串起来**。这是第 9 节 P2 里的一项，价值不低（面试可以说"卷宗整理"）。

## 3.5 十个路由

| 路由 | 方法 | 作用 |
|---|---|---|
| `/` | GET | 落地页 `landing.html` |
| `/client` | GET | 主交互页 `client.html`（31 KB） |
| `/console` | GET | 旧调试页 `index.html` |
| `/api/chat` | POST | **智能入口**：先判意图，咨询直接答 / 案情进 agent |
| `/api/start` | POST | 直接启动 agent 流程（绕过意图判断，内部用） |
| `/api/answer` | POST | 挂起时补答追问 |
| `/api/upload` | POST | 上传文件 → OCR/抽取 → 返回 `text` + `masked` |
| `/api/materials` | GET | 列出材料目录 |
| `/api/cases` | GET | 12 个案例，`nl01` 已映射为真实标题 |
| `/api/health` | GET | 健康检查 `{"planner":"llm","sessions":0}` |

## 3.6 对话层协议（别改回 JSON）

模型输出用**标记协议**，不是 JSON：

```
[MODE] chat
[REPLY] 你想说的话（可以带引号、换行、任意标点）
```

或

```
[MODE] agent
[REPLY] 把用户案情整理成的完整第一人称描述
```

**为什么**：模型回答里带英文引号时，`json.loads` 必崩，前端直接显示 `{"mode":...}` 原文或报 ValueError。标记协议对引号免疫。

---

# 第 4 节 · 文件清单

```
E:\ai-career\                              ← Docker 构建上下文必须是这一层
├── Dockerfile                     ← 已写好，从未实测构建
├── .dockerignore
├── 02-legal-eval\  294K           ← 【依赖】法条语料
├── 04-labor-calc\  879K           ← 【依赖】计算引擎 + 12 案例
│   ├── lc\
│   └── data\
│       ├── laws_full.json  325K   ← 829 条全文（体积小，512MB 内存绰绰有余）
│       └── cases\nl_cases.json    ← 12 个案例 nl01–nl12
├── 08-lawfirm\     125K           ← 【依赖】文书引擎 firm/
└── 05-legal-agent\ 2.6M           ← 本项目
    ├── server.py            516 行
    ├── cli.py               182 行
    ├── eval.py              107 行
    ├── README.md            246 行  ← 对外版，已是成品
    ├── 上传到GitHub.md       89 行  ← 含 6 条 commit 拆分
    ├── HANDOFF-Codex.md            ← 精简版交接（本文件是它的超集）
    ├── 启动服务.bat                ← 双击常驻（重要，见第 10 节坑 1）
    ├── requirements.txt            ← fastapi / uvicorn[standard] / pydantic / python-multipart / pypdf
    ├── endpoints.json              ← 公开模板（只有 key_name）
    ├── endpoints.local.json        ← 【私有·已 gitignore】8 个真实端点
    ├── llm_endpoint.json           ← 【私有·已 gitignore】旧配置
    ├── agent\   （2386 行总计）
    │   ├── planner.py   508   多端点加载 + 三级降级 + usage 埋点
    │   ├── tools.py     533   14 工具 + 法条索引
    │   ├── loop.py      260   ReAct + 三重防护
    │   ├── specialists.py 258 专员角色
    │   ├── materials.py 248   材料目录
    │   ├── team.py      181   团队模式
    │   ├── personas.py  153   人设（当事人 / 律师）
    │   ├── memory.py     97   Facts/drafts/turns
    │   ├── report.py     89   报告渲染
    │   └── usage.py      47   token 计量
    ├── web\  client.html 31K · index.html 13K · landing.html 11K
    ├── docs\
    │   ├── screenshots\  3 张真实截图（Playwright + 本机 Chrome 生成）
    │   ├── make_shots.py
    │   └── product\  ← 产品四件套
    │       ├── 01-PRD.md            107 行
    │       ├── 02-竞品对比.md        48 行
    │       ├── 03-用户测试执行包.md   104 行
    │       ├── 04-成本模型.md        78 行
    │       ├── cost_measured.json   ← 实测原始数据
    │       └── 用户测试记录表.csv     ← 6 行，待填
    ├── tools\measure_cost.py  ← 可复现的 token 实测
    ├── tests\smoke_chat.py    ← 端到端冒烟
    └── data\
        ├── case_demo\  ← 5 份演示材料（合同/解除通知/工资条/聊天/考勤）
        └── uploads\    ← 【运行时·已 gitignore】
```

---

# 第 5 节 · 怎么跑

## 5.1 环境

- Windows 11，**Python 3.12**
- **必须用这个解释器**（PATH 里的 `python` 缺依赖）：
  ```
  C:\Users\zhangsan\AppData\Local\Programs\Python\Python312\python.exe
  ```
- 工作目录必须是 `E:\ai-career\05-legal-agent`（靠相对路径找 02/04/08）
- 或者设环境变量：`set LEGAL_ROOT=E:\ai-career`

## 5.2 起服务

```bash
cd /e/ai-career/05-legal-agent
"C:/Users/zhangsan/AppData/Local/Programs/Python/Python312/python.exe" \
  -m uvicorn server:app --host 127.0.0.1 --port 8005
```

**更可靠的方式**：让用户双击 `启动服务.bat`（原因见第 10 节坑 1）。

## 5.3 三条验证命令（改完代码必跑）

```bash
# ① 回归评测（不需要服务）——必须 12/12
python eval.py

# ② 端到端冒烟（需要服务）——咨询 + 案情两条路径
python tests/smoke_chat.py

# ③ 单跑一个案例（需要服务，观察完整轨迹）
python cli.py --case nl01 --planner llm --simulate
```

> 关于用哪个 Python：`eval.py` 走 scripted planner，只依赖标准库，**PATH 里的 `python` 就能跑**；
> `smoke_chat.py` 和起服务必须用 5.1 那个 Python312 绝对路径（要 fastapi/uvicorn）。
> `cli.py --planner llm` 也需要 Python312。

**基线数字**（低于这个就是改坏了）：

| 检查项 | 期望 |
|---|---|
| `eval.py` | 12/12，金额全一致 |
| `smoke_chat.py` | 案情路径 8 步左右、84,000 元左右、状态 `ok`、0 次追问 |
| `/api/health` | `{"planner":"llm","sessions":N}` |

## 5.4 CLI 参数

```
--text      自然语言案情
--case      内置案例 id（nl01–nl12）
--planner   auto | scripted | llm      （默认 auto）
--simulate  用标注事实模拟用户回答（不需要人交互）
--quiet     不打印轨迹
--max-steps 默认 12
--team      专员团队模式
--chain     person | lawyer            （默认 person）
```

---

# 第 6 节 · 模型与密钥

## 6.1 加载顺序

`endpoints.json`（公开模板）里只写 `key_name`，不写 key。运行期按序读取：

1. 环境变量 `DS_OFFICIAL_API_KEY`
2. `C:\Users\zhangsan\.dsh\.credentials.yaml` 里的同名键

## 6.2 当前配置

| 端点 | model | key_name | 状态 |
|---|---|---|---|
| DeepSeek 官方 | `deepseek-chat` | `DS_OFFICIAL_API_KEY` | ✅ **唯一主力**，支持 function calling |
| XCM 中转 | gpt-6.2-sol | `XCM_API_KEY` | ❌ 掺水，弃用 |
| 本地 WB2API | global:deepseek-v4.1-flash | `WB_API_KEY` | ❌ 503 |
| 小旭中转 | gpt-6-sol | `XIAOXV_API_KEY` | ❌ |
| 杂鱼中转 | gpt-6-sol | `ZAYU_API_KEY` | ❌ 502 |
| Codepin | deepseek-v4.1-flash | `DS1_API_KEY` | ❌ |
| 百路中转 | bailu-auto | `BAILU_API_KEY` | ❌ |
| Taiga 中转 | kimi-k3.1-pro | `DS2_API_KEY` | ❌ v1 已退款，**勿启用** |

> ⚠️ **为什么 key 名是 `DS_OFFICIAL_API_KEY` 而不是 `DEEPSEEK_API_KEY`**：
> `~/.dsh/.credentials.yaml` 的 `refs:` 段里有一个旧的 `DEEPSEEK_API_KEY`，key 加载用的是正则匹配，会先命中旧的那个导致 401。**别改回去。**
> `endpoints.json` 公开模板里写的是 `DEEPSEEK_API_KEY`，那是给别人的示例，不影响本地（local 文件优先）。

## 6.3 成本

- 单次咨询 946 tokens ≈ ¥0.0004
- 单次办案 16,819 tokens ≈ ¥0.005（缓存命中 87%）
- 换 V4-Pro 约贵 4.1 倍，仍 < ¥0.02

**结论**：API 成本可忽略。真正的成本是人工复核（按 ¥30/次算是 API 的 6000 倍）和获客。

---

# 第 7 节 · 已经做完了什么（不要重做）

## 阶段 1 · 把"假 agent"变成"真 agent"

- 原状：规则引擎 + 脚本 Planner，`LLMPlanner` 存在但没真正跑通
- 改造：`planner.py` 接通原生 function calling（`tools` + `tool_choice`，解析 `message.tool_calls`）
- 判据：模型自主选工具、有 `tool_calls`、无脚本回退
- 结果：8 步跑完，84,000 元，`finish_reason=tool_calls` 正常

## 阶段 2 · 多端点接入（试错很多，结论重要）

- 试过 8 个端点，**只有 DeepSeek 官方能用**
- `endpoints.json` 改为列表式多端点 + `_probe_endpoint()` 探测 + `get_planner(prefer="auto")`
- Taiga `gpt-6.2-sol` 已按要求退款停用，条目保留但标注"勿启用"

## 阶段 3 · 稳定性修复（这些 bug 真实存在过）

| Bug | 症状 | 修法 |
|---|---|---|
| `top_k` 传成字符串 | `TypeError: slice indices` | `_coerce_args()` 按签名转类型 |
| 注解被字符串化 | 同上（`from __future__ import annotations`） | 兼容 `"int"` 字符串注解 |
| `memory.draft` vs `drafts` | `loop_detected`，空报告 | 统一字段 + state 注 `已生成文书` |
| 模型反复调同一工具 | `max_steps` 耗尽 | 三重防护（见 3.3） |
| JSON 输出带引号 | ValueError 崩溃 | 改标记协议（见 3.6） |

## 阶段 4 · 产品化改造

- **意图分流**：`/api/chat` 先判意图。此前"讲点真实的维权案件"会被当成案情去追问"入职日"，体验极差
- **多轮对话**：`CHATS` 存历史，案情路径带上此前上下文
- **上传 + OCR**：图片走 DeepSeek 读图（实测中文聊天截图逐字正确），txt/docx/pdf 走文本抽取，保存到 `data/uploads/`
- **本地脱敏** `_mask_pii()`：
  - 身份证 `1101**********12`
  - 手机 `138****5678`
  - 座机、邮箱（保留域名）、银行卡（只留后 4 位）
  - 带称谓人名：`申请人：李四` → `申请人：李*`
  - 前端默认展示脱敏稿 + 🛡 徽标 + "查看原文"切换

## 阶段 5 · 发布前工程化

- 拆 `endpoints.json`（模板）+ `endpoints.local.json`（私有，已 gitignore）
- loader 优先读 local
- 全目录扫描：**无明文 key**
- `tools.py` 的 `ROOT` 支持 `LEGAL_ROOT` 环境变量（原来硬编码 `parents[2]`，单独 clone 必崩）
- 新增：`requirements.txt`、双层 `.gitignore`、`Dockerfile`、`.dockerignore`
- `README.md` 重写为对外版（246 行）：3 张真实截图 + 对比表 + 架构图 + 12 案例评测表 + 隐私边界 + 已知边界
- `tests/smoke_chat.py`：端到端冒烟，含"挂起时自动补答"逻辑
- 截图用 Playwright + 本机 Chrome（`channel="chrome"`，因为没下内核）真跑生成

## 阶段 6 · 产品侧证据（转行必需的，不是工程）

`docs/product/` 四件套：

| 文件 | 内容 | 为什么值钱 |
|---|---|---|
| `01-PRD.md` | 主用户（请不起律师、争议 5 千–10 万的劳动者）、核心场景、MVP 范围、**明确砍掉的 4 项及理由**、4 条待验证假设 | 面试问"为什么不做 XX"，答案在这 |
| `02-竞品对比.md` | 法蝉 2,998 元/年、北大法宝法规库 3,600 元/年起、律爱多 1,500 元/年、法宝 MCP 900 次免费；含 3 条"未核实"标注 | 法学背景做的竞品分析，比一般产品候选人深 |
| `03-用户测试执行包.md` | 5 人画像、3 张任务卡、逐字主持脚本、汇总口径、5 个坑 | 把"demo"变"产品"的唯一路径 |
| `04-成本模型.md` | 实测 token 数据 + 定价测算 | 证明想过商业闭环 |

---

# 第 8 节 · 已知边界（诚实清单，不要粉饰）

| 边界 | 实情 | 定性 |
|---|---|---|
| 人名脱敏只覆盖带称谓场景 | "申请人：李四"能打码，聊天记录昵称罩不住 | **设计取舍**，不是缺陷（见 11.2） |
| 只做劳动争议 | 其他领域没接 | 数据结构支持扩展 |
| 12 案例自建 | 非公开基准 | 承认样本小 |
| 无账号体系 | 会话在内存，重启丢 | 刻意砍掉（PRD 有理由） |
| Dockerfile 未实测 | 本机无 Docker | 部署时顺手验证 |
| 上传→案卷链路未串 | 4 个材料工具已存在但没自动调用 | P2 待做 |
| 07-legal-rag 未接入 | 检索增强没接到 05 | 优先级低 |

---

# 第 9 节 · 待办（按顺序做）

> **总原则**：P0 不做完，第 7 节所有工作等于白做。
> 这不是"再优化"，是"把已经做好的东西变成别人能看见的东西"。

---

## P0-1 · 建 git 仓库并上传 GitHub

### 现状

`E:\ai-career` 和 `05-legal-agent` **都没有 `.git`**，一次 commit 都没有。
面试官看到"无提交历史"，第一反应是"是不是套壳/别人写的"。

### 关键决策：传什么？

**不能传整个 `ai-career`**。原因：根目录有 `resume/`（4 MB，含简历预览图 `preview_p1.png`）、`build/`、`deploy/`、`09-ecom-diagnose`、`10-content-workflow` 等，含个人隐私和无关作品。

**推荐方案：新建干净的发布目录，只放 4 个必需目录。**

已扫描确认：这 4 个目录里只有 `02-legal-eval/docs/demo.png` 一张无害图，无 docx/pdf/真实材料，无明文 key。

### 执行步骤

```bash
# ① 建发布目录（不要在原目录 git init，会污染工作区）
mkdir -p /e/ai-career-publish
cd /e/ai-career

# ② 复制依赖四件套 + 构建文件
cp -r 02-legal-eval 04-labor-calc 08-lawfirm 05-legal-agent /e/ai-career-publish/
cp Dockerfile .dockerignore /e/ai-career-publish/

cd /e/ai-career-publish

# ③ 清理：私有配置 + 运行时产物 + 缓存（这一步不能省）
rm -f 05-legal-agent/endpoints.local.json
rm -f 05-legal-agent/llm_endpoint.json
rm -rf 05-legal-agent/data/uploads
rm -rf 05-legal-agent/build */build        # build/ 里是 5 个开发期调试脚本，无 import 引用，可删
find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null
find . -type f -name "*.pyc" -delete

# ④ 安全自查（必须全空）
grep -rn "sk-[A-Za-z0-9]\{28,\}" . 2>/dev/null
ls 05-legal-agent/endpoints.local.json 2>/dev/null

# ⑤ 初始化
git init
git add -A
git status --short | head -30
```

**第 ⑤ 步看着 `git status` 输出，必须确认**：
- ❌ 没有 `endpoints.local.json`
- ❌ 没有 `llm_endpoint.json`
- ❌ 没有 `data/uploads/`
- ❌ 没有 `__pycache__`

### 分模块提交（7 条）

> **诚实说明**：历史已经没有了，这是把"一个已有快照"按模块分组提交，**不是伪造开发历史**。如果面试被问"commit 怎么这么整齐"，就答："最初是本地写的，整理上传时按模块补的提交。"——这句话是实话，且不丢分。

```bash
# 1 基础骨架
git add 05-legal-agent/agent/memory.py 05-legal-agent/agent/report.py \
        05-legal-agent/agent/tools.py 05-legal-agent/cli.py \
        05-legal-agent/requirements.txt
git commit -m "feat: Agent 骨架 - 14 个工具、记忆、报告渲染"

# 2 计算/文书依赖（复用的同级项目）
git add 02-legal-eval 04-labor-calc 08-lawfirm
git commit -m "feat: 接入金额计算引擎、文书引擎与 829 条法条库"

# 3 多端点 + function calling
git add 05-legal-agent/agent/planner.py 05-legal-agent/endpoints.json
git commit -m "feat: 多端点配置与原生 function calling（三级降级）"

# 4 循环稳定性
git add 05-legal-agent/agent/loop.py 05-legal-agent/agent/team.py
git commit -m "fix: 工具参数类型强转 + 三重循环防护"

# 5 Web 与对话层
git add 05-legal-agent/server.py 05-legal-agent/web
git commit -m "feat: 意图分流对话层、上传 OCR 与本地隐私脱敏"

# 6 评测与测试
git add 05-legal-agent/eval.py 05-legal-agent/tests 05-legal-agent/tools
git commit -m "test: 12 案例回归评测与端到端冒烟"

# 7 文档与工程化
git add -A
git commit -m "docs: README、产品文档四件套、截图与部署配置"
```

### 推送到 GitHub

```bash
# 先在 GitHub 网页端建空仓库（不要勾 README/.gitignore）
git remote add origin https://github.com/<用户名>/<仓库名>.git
git branch -M main
git push -u origin main
```

### 完成标准

- [ ] GitHub 页面能看到 7 条 commit
- [ ] 仓库里搜不到 `endpoints.local.json`
- [ ] README 页面能正常显示 3 张截图
- [ ] 在**另一台机器/新目录** clone 下来，`pip install -r 05-legal-agent/requirements.txt` 后 `python eval.py` 能跑出 12/12

### 失败怎么办

| 症状 | 原因 | 处理 |
|---|---|---|
| `git push` 要求密码 | GitHub 已不支持密码 | 用 Personal Access Token 当密码 |
| clone 后 eval 报找不到文件 | `LEGAL_ROOT` 没设 | 在 05 目录下跑就自动找同级；否则 `set LEGAL_ROOT=<根>` |
| 截图不显示 | 用了相对路径但文件没提交 | `git ls-files docs/screenshots` 确认 |

---

## P0-2 · 公网部署（简历上那一行链接）

### 为什么必须做

面试官会当场点开。`localhost:8005` 等于没有。这一行链接的价值 > 再加三个功能。

### 平台选择（已核实 2026-12 政策）

| 平台 | 免费额度 | 休眠 | 适合度 |
|---|---|---|---|
| **Render** | 512MB / 0.1 CPU / 750h 月 | 闲置 15 分钟休眠，冷启动约 1 分钟 | ✅ 推荐，支持 Docker |
| Koyeb | 512MB / 0.1vCPU | 免费档不休眠 | ✅ 备选，更稳 |
| CloudBase 云托管 | 按量计费 | 不休眠 | 用户熟悉，但要配置 |

**内存够不够**：`laws_full.json` 只有 325 KB，加载后占用很小，512MB 完全够。这不是风险点。

### Render 部署步骤

1. https://render.com 用 GitHub 账号登录
2. `New` → `Web Service` → 选刚上传的仓库
3. **Runtime 选 `Docker`**（不用选 Python，因为项目依赖同级目录，纯 Python 环境跑不起来）
4. Dockerfile Path 填 `Dockerfile`（在仓库根）
5. 加环境变量：
   ```
   DEEPSEEK_API_KEY = <用户的 DeepSeek 官方 key>
   ```
   > 注意：`endpoints.json` 模板里写的 key_name 是 `DEEPSEEK_API_KEY`，部署环境用这个名最省事。如果坚持用 `DS_OFFICIAL_API_KEY`，就在 Render 里也用这个名。
6. Create → 等构建（首次 3–8 分钟，因为要装依赖 + 拷三个目录）

> 若注册时被要求绑卡预授权：部分账号会触发风控。**不要为 demo 绑卡**，直接换 Koyeb（同样支持 Docker，免费档不休眠）。

### 完成标准

- [ ] 访问 `https://<域名>/api/health` 返回 `{"planner":"llm",...}`
- [ ] 访问 `https://<域名>/client` 页面正常
- [ ] 在页面上真发一句"讲点真实的维权案件"，能返回自然语言回答
- [ ] 真发一段案情，能跑到出金额

### 必须处理的坑：冷启动

免费实例闲置 15 分钟休眠，下次访问要等约 1 分钟。**面试前 2 分钟先自己打开一次预热**。

可选：用 UptimeRobot / cron-job.org 每 10 分钟 ping 一次 `/api/health` 保活（会消耗免费小时，自行确认平台条款）。

### 失败怎么办

| 症状 | 原因 | 处理 |
|---|---|---|
| 构建失败 `COPY failed` | 构建上下文不是仓库根 | 确认 Dockerfile 用了 `COPY 05-legal-agent/...` 这种带前缀的路径，且仓库结构是根下四个目录 |
| 启动后 502 | uvicorn 没监听 `$PORT` | 检查 Dockerfile 的 CMD 是否 `--port ${PORT}` 且 `--host 0.0.0.0` |
| `/api/health` 返回 planner 不是 llm | 环境变量没生效 | Render 里改环境变量会自动重启，确认 key 名拼对 |
| 运行时 `No module named lc` | 依赖目录没打进去 | 检查 `.dockerignore` 是不是误排除了 `04-labor-calc` |

### 部署成功后要做的

把链接填进 `05-legal-agent/README.md` 顶部，再 commit 一次：
```bash
git commit -am "docs: 补充在线体验链接"
```

---

## P1-1 · 用户测试（只有本人能做）

### 材料已备好

`docs/product/03-用户测试执行包.md`（104 行）+ `用户测试记录表.csv`（6 行空表）

### 要做的事

1. 找 **5 个人**：有纠纷经历的 / 普通上班族 / 法学同学 / HR / 40 岁以上长辈
2. 每人做 3 个任务，**照任务卡念，不许解释功能**：
   - 问一句劳动纠纷（如"公司不给我签合同怎么办"）
   - 传一张微信聊天截图
   - 描述一段自己的/编的纠纷
3. 只记录三样：**完成没完成 / 卡在哪 / 说了什么原话**
4. 填进 CSV

### 完成标准

- [ ] 5 份记录填完
- [ ] 产出 1 页测试报告：完成率、Top 3 卡点、2 条改进
- [ ] 改进至少落地 1 条（改完要重跑 `eval.py` + `smoke_chat.py`）

### 为什么这条最重要

面试必问"有没有真实用户反馈"。没有这个，前两轮技术聊得再好，第三轮也会崩。

---

## P1-2 · 60 秒录屏

### 三步

1. 双击 `启动服务.bat`（浏览器自动开）
2. `Win + G` 开始录
3. 录三段，每段约 15 秒：
   - 问咨询 → 展示自然语言回答，不像机器
   - 传微信截图 → 展示 OCR 结果 + **脱敏打码**（这是差异点，一定要拍到 🛡 徽标和打码前后对比）
   - 输案情 → 展示 84,000 元 + 报告

### 完成标准

- [ ] 60 秒以内
- [ ] 打码前后对比拍到了
- [ ] 无账号、无 key、无真实人名出现在画面里

---

## P2 · 可选优化（不阻塞投递，按兴趣做）

| 项 | 价值 | 工作量 |
|---|---|---|
| 串通"上传 → 自动 `ingest_materials` → 案卷" | 高（能讲"卷宗整理"） | 中 |
| 接入 `07-legal-rag` 做检索增强 | 中 | 中 |
| Dockerfile 本地实测构建 | 中（避免部署时才发现问题） | 小 |
| 案例集扩充到 30 个 | 中（样本更有说服力） | 大 |
| 前端加"本次耗时/token 消耗"展示 | 低但讨喜（证明有成本意识） | 小 |

---

# 第 10 节 · 坑（血泪，别重复踩）

**坑 1 · 工具起的后台进程会被回收。**
用工具后台起 uvicorn，命令一结束进程就被杀，表现为"昨天好的，今天 8005 拒绝连接"。
→ 交付演示用 `启动服务.bat` 让用户双击，**不要依赖后台进程**。

**坑 2 · Git Bash 的 `curl` 走系统代理，健康检查假报错（502 / 10061）。**
→ 验证服务用 Python 直连：
```bash
python -c "import urllib.request,json;print(json.loads(urllib.request.urlopen('http://127.0.0.1:8005/api/health',timeout=10).read()))"
```

**坑 3 · 模型输出 JSON 必崩。**
回答里带英文引号 → `json.loads` 失败 → 前端显示原始 JSON 或 ValueError。
→ 已换 `[MODE]/[REPLY]` 标记协议，**不要改回 JSON**。

**坑 4 · 中转站几乎都不支持 function calling。**
测过 8 个，只有 DeepSeek 官方 `deepseek-chat` 稳定。别在端点上浪费时间。

**坑 5 · Taiga 的 `gpt-6.2-sol` 已退款，不要启用。**
`endpoints.local.json` 里条目还在（标了"已弃用勿启用"）。

**坑 6 · `05` 不是独立项目。**
依赖 `04-labor-calc/lc`、`04/data/laws_full.json`、`02/data/*.json`、`08-lawfirm/firm`。
单独 clone 05 必崩，`LEGAL_ROOT` 是唯一解药。

**坑 7 · `data/uploads/` 会累积真实材料。**
已 gitignore，但**每次上传 GitHub 前都要再确认一次**。

**坑 8 · 循环防护不要"一刀切"。**
`calc_claim` 连续调用多个请求权是合法的，加限制会算漏钱。

---

# 第 11 节 · 设计决策与面试话术

## 11.1 四个必须能解释的决策

**① 为什么金额不让模型算？**
> 大模型算钱会错，且错了没人能复核。金额走确定性公式，模型只负责判断题和调度工具。可复核 = 可信。

**② 为什么有 ScriptedPlanner（脚本兜底）？**
> 纯 LLM 不稳定，纯脚本不智能。三级降级保证演示时永远有结果。工程上叫 graceful degradation。

**③ 为什么咨询不进办案流程？**
> 早期所有消息都进流程，用户问"讲点维权案例"被当成案情去追问"入职日"。这是把卷宗流程硬套在闲聊上。现在先判意图。

**④ 为什么脱敏只做确定性字段？**
> 身份证/手机/银行卡是正则能穷举的，能做到 100%。人名要全量识别就得上 NER，而 NER 要把原文发给模型——那就破坏了"模型全程不见原文"这个卖点。所以刻意只做确定性字段。**这是取舍，不是能力不足。**

## 11.2 三句红线话术（体制内/国企法务岗必背）

> 它是辅助工具，不替代律师判断：金额走确定性公式、法条引用可校验、当事人信息本地脱敏后才进模型，输出仅供参考。

> 我不追求"AI 判案"，我追求"把算钱和查法条这两件最容易出错的活做对"。

> 这个项目最大的价值不是模型有多聪明，是我知道哪些活不能交给模型。

## 11.3 简历文案（两版，按岗位选）

**投体制内法务/合规**（重"可控"）
> 劳动争议案件办理辅助系统（个人项目｜在线体验：<链接>）
> 规则引擎 + LLM 混合架构：金额计算与法条引用走确定性规则，模型仅负责意图理解与工具调度，避免大模型算错钱；内置 12 案例回归评测，结论一致性 12/12。
> 隐私设计：当事人身份证/手机号/银行卡在本地正则脱敏后才送模型，模型全程不见敏感字段原文。

**投 AI 产品岗**（重"判断"）
> 劳动争议 Agent（个人项目｜在线体验：<链接>｜产品文档）
> 从 0 到 1 定义 MVP：明确砍掉多领域、全量 NER 脱敏、代写可提交文书、账号体系四项，理由见 PRD；建立 12 案例回归评测集与端到端冒烟，覆盖意图分流、材料 OCR、隐私脱敏三条主链路。
> 实测单次办案 16,819 tokens / ¥0.005，缓存命中 87%，验证了 C 端定价可行性。

## 11.4 面试必被问、提前想好

**"准确率 100%？"**
> 不是模型准确率。是我自建的 12 个案例与人工基线的**金额一致性**。样本小，只能说明回归没退化。

**"脱敏可靠吗？"**
> 号码类是确定性正则，人名只覆盖带称谓场景。全量人名要上 NER，但那样原文就得外发，和设计目标冲突，所以刻意没做。

**"有没有用户？"**
> （P1-1 做完后答）跑了 5 人测试，完成率 X/5，最大卡点是 __，据此改进了 __。

**"为什么不做多领域？"**
> 劳动争议是"法条少、计算规则明确、C 端需求真实"的交集。扩领域会让评测成本指数上升，MVP 阶段不划算。

---

# 第 12 节 · 硬约束（不许做）

1. **不许动** `endpoints.local.json`、`llm_endpoint.json`（含私有端点与 key 名）
2. **不许**把任何 `sk-` 开头的字符串写进代码/文档/配置模板/提交信息
3. **不许**把 `data/uploads/`、`resume/` 里的内容提交进仓库
4. 改完代码**必须**跑 `eval.py` 要求 12/12；改了对话层再加跑 `tests/smoke_chat.py`
5. **不许**把 `/api/chat` 改回"所有消息必进 agent 流程"（会退回"不智能"的老问题）
6. **不许**把标记协议改回 JSON
7. **不许**去掉 `_coerce_args`
8. **不许**给 `calc_claim` 加连发限制
9. **不许**改 `DS_OFFICIAL_API_KEY` 这个名字
10. 涉及删除/重命名用户文件，先问

---

# 第 13 节 · 验收清单

全部做完后，逐项打勾，这份清单可以直接当"我做了什么"汇报：

## 已具备（无需再做）

- [x] 真 agent：模型自主选工具，8 步跑完 84,000 元
- [x] 三级降级：function calling → JSON → 脚本
- [x] 14 个工具，含材料处理 4 个 + 文书 2 个
- [x] 829 条法条全文检索 + 引用校验
- [x] 意图分流：咨询直接答 / 案情进流程
- [x] 上传 + OCR（图片/PDF/Word/txt）
- [x] 本地脱敏（身份证/手机/座机/邮箱/银行卡/带称谓人名）
- [x] 12 案例回归 12/12
- [x] 端到端冒烟通过
- [x] 对外 README（246 行，3 张真实截图）
- [x] 产品文档四件套
- [x] 成本实测（946 / 16,819 tokens，¥0.005/次）
- [x] 安全扫描：无明文 key
- [x] 依赖与 Dockerfile 就位

## 待完成（第 9 节）

- [ ] **P0-1** git 仓库建好，7 条 commit 推到 GitHub
- [ ] **P0-2** 公网部署，`/api/health` 可访问，链接填进 README
- [ ] **P1-1** 5 人用户测试，记录表填完，产出 1 页报告
- [ ] **P1-2** 60 秒录屏，含脱敏前后对比
- [ ] **P2**（可选）上传→案卷链路串通

## 最终判断标准

> 把这行字发给一个陌生人，他能不能自己点开、自己用、自己看懂？
>
> `https://<域名>/client` —— **能，就够投了。**
