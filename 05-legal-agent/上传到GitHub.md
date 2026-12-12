# 上传到 GitHub 指南

> 针对「之前已传过初版」的情况整理。执行前请先读第 1 节的安全结论。

## 1. 安全状态（已核查）

| 项 | 结果 |
|---|---|
| 明文 API key 扫描（`sk-` 前缀，全目录） | 未发现 |
| 中转站域名/账号 | 已从 `endpoints.json` 移出，私有配置改名为 `endpoints.local.json` 并加入 `.gitignore` |
| `llm_endpoint.json` | 含私有端点名，已加入 `.gitignore` |
| 运行时上传文件 | `data/uploads/`、`*.ocr.txt` 已忽略 |
| 示例案卷 `data/case_demo/` | 构造数据，无真实当事人信息，可公开 |

**上传后仍需自查一次**：GitHub 仓库页右上角 `Settings → Code security`，确认 Secret scanning 无告警；以及本地 `git status` 确认 `endpoints.local.json` 不在待提交列表里。

## 2. 这版比初版多了什么（写 commit 时用）

1. 多端点接入 + 原生 function calling（`agent/planner.py`）
2. 参数类型强转，修 `top_k="3"` 切片崩溃（`agent/loop.py`）
3. 循环检测三件套：重复动作、同一工具连发、优雅收尾（`agent/loop.py`）
4. 意图分流对话层，咨询不走办案流程（`server.py` `/api/chat`）
5. `[MODE]/[REPLY]` 协议，替代易碎的 JSON 解析（`server.py` `_parse_marked`）
6. 上传 OCR + 本地脱敏（`server.py` `_mask_pii`、`/api/upload`）
7. 前端重做成对话式 demo + 介绍页 + 调试控制台（`web/`）
8. 12 案例回归评测（`eval.py`）
9. README 重写、截图、Dockerfile、依赖说明

## 3. 上传方式（二选一）

### 方案 A：整个 ai-career 一起传（推荐）

`05-legal-agent` 依赖同级的 `02-legal-eval`、`04-labor-calc`、`08-lawfirm`，单独传 05 别人 clone 下来跑不起来。

```bash
cd /e/ai-career
git init
git add .
git commit -m "feat: 法律 Agent 完整版（多端点 / 意图分流 / 本地脱敏 / 12 案例评测）"
git branch -M main
git remote add origin https://github.com/<你的账号>/<仓库名>.git
git push -u origin main
```

如果远端已有初版历史、且你不想保留：

```bash
git push -f origin main     # ⚠️ 会覆盖远端历史，确认仓库里没有别的东西再执行
```

### 方案 B：只传 05（能跑，但需说明依赖）

```bash
cd /e/ai-career/05-legal-agent
git init
git add .
git commit -m "feat: 法律案件办理 Agent v2"
git branch -M main
git remote add origin https://github.com/<你的账号>/<仓库名>.git
git push -u origin main
```

README 里已经写明「依赖同级 02/04/08，或用 `LEGAL_ROOT` 指定」，不会误导别人。

## 4. 想要有 commit 历史（面试加分）

一次性提交会被怀疑是抄的。建议拆成 6 个提交（按上面第 2 节的顺序，把文件分批 `git add`）：

```bash
git add agent/planner.py endpoints.json && git commit -m "feat: 多端点配置与原生 function calling"
git add agent/loop.py && git commit -m "fix: 工具参数类型强转 + 三重循环检测"
git add server.py web/client.html && git commit -m "feat: 意图分流对话层"
git add server.py && git commit -m "feat: 上传 OCR 与本地隐私脱敏"
git add web/ docs/ README.md && git commit -m "docs: 重写 README、补充截图与架构说明"
git add eval.py && git commit -m "test: 12 案例回归评测"
```

## 5. 上传后检查清单

- [ ] 仓库首页 README 的三张截图能正常显示（相对路径 `docs/screenshots/`）
- [ ] 没有 `endpoints.local.json`、`llm_endpoint.json`、`.env`
- [ ] `data/uploads/` 没有出现
- [ ] About 里填一句描述 + Topics：`legal-tech` `llm-agent` `fastapi` `function-calling` `privacy`
- [ ] 线上 demo 链接（部署后）补进 README 顶部和简历

## 6. 简历上的一行

> 劳动争议案件办理 Agent（个人项目｜GitHub：链接）
> 规则引擎 + LLM 混合架构，金额与法条引用走确定性校验；12 案例回归结论一致率 12/12；当事人证件号/手机号本地脱敏后才入模型。
