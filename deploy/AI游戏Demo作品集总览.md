# AI 游戏 Demo 作品集总览（三款可玩游戏 + 策划案 + 离线评测体系）

> 面向 **趣海互联游戏（Funsea）· 游戏策划实习生** 及游戏 AI 岗的完整作品集汇总：包含 **1 款 Three.js PBR + AI 贴图 3D 买量休闲复刻**、**1 款立体叠牌三消休闲复刻**、**1 款 1v2 状态机战术对抗原型**。全部真实可玩、零外网 CDN 依赖，并附带 `evaluate.js` 离线实测数据与 `explain.js` 决策回放验证。

---

## 一、三款作品总览与 JD 匹配矩阵

| 项目目录 | 游戏名称 | 赛道定位 | 渲染与技术栈 | 实测漏斗校准（500局/档） | 200关质检（修复后） | 单帧/步耗时 |
| :--- | :--- | :--- | :--- | :--- | :---: | :---: |
| [23-ai-bridge-rush](file:///E:/ai-career/deploy/23-ai-bridge-rush/README.md) | **《海桥狂潮 · Bridge Rush 3D》** | **主打**：3D 海桥数值门射击买量副玩法复刻 | **Three.js PBR** + **5 张 AI 贴图** + `2048` 软阴影 + 四轨 `138/152 BPM` WebAudio BGM | `80.0%` / `53.8%` / `27.0%`（RV 空投 `+73.0 pp`） | `49%` → **`100%`** | `0.0008 ms` |
| [21-ai-game-trinity](file:///E:/ai-career/deploy/21-ai-game-trinity/README.md) | **《三消叠叠乐 · Tile Trinity》** | **休闲复刻**：立体半格堆叠三消 + 道具复活 | 纯原生 **Canvas 2D**（12 套矢量图标、飞行动效、五声音阶音效） | `73.0%` / `56.6%` / `23.2%`（道具提效 `+49.4 pp`） | `67.5%` → **`100%`** | `0.0335 ms` |
| [22-ai-game-duel](file:///E:/ai-career/deploy/22-ai-game-duel/README.md) | **《三体·试炼场》** | **AI 算法向**：20×20 俯视角 1v2 战术对抗 | 纯原生 **Canvas 2D**（4 态 FSM + 4 因子效用 + 伏击预测可视化） | `72.6%` / `52.0%` / `27.0%`（初版失衡 `3.8%/1.4%/2.2%`） | `41.5%` → **`100%`** | `0.1073 ms` |

### 如何直接对应「趣海互联游戏 · 游戏策划实习生」四条要求
1. **「能用 AI 复刻完整游戏」**：`23-ai-bridge-rush` 完整复刻当前买量爆款《Last War / 向僵尸开炮》3D 数值门割草玩法；`21-ai-game-trinity` 完整复刻《羊了个羊 / Triple Tile》立体三消堆叠玩法，均包含音效、BGM/动效、关卡切换、道具与激励复活闭环。
2. **「立志打造爆款休闲产品，关注业务数据」**：三款游戏全部接入 **Bot 玩家自动试跑漏斗校准**（简单 `70~85%` / 普通 `45~60%` / 困难 `20~35%`），并在两款休闲游戏上做了同批 500 种子 **道具 / RV 激励视频转化提升对照实验**（`+49.4 pp` 与 `+73.0 pp`）。
3. **「喜欢用 AI 发散玩法创意，用 AI 直接输出策划方案」**：两款休闲项目均产出直接可交付的 studio 风格一页纸策划案（`DESIGN_DOC.md`），并在核心循环上落地了微创新（冰冻三消破冰、盲盒暗格、爆破油桶、轨道轰炸 + 2× 狂暴过载、无尽模式）。
4. **「重度休闲游戏爱好者，懂玩家喜好」**：重点围绕“3 秒看懂、10 秒上头”调优操作与反馈——单手拖拽/触屏走位、12 管旋转黄金加特林炮台、红翻蓝冲击波、连击升调音阶与 `138→152 BPM`  Boss 战动态配乐。

---

## 二、主打项目：`23-ai-bridge-rush` — 《海桥狂潮 · Bridge Rush 3D》

### 1. 迭代与技术架构（为什么最终选择 Three.js + AI 贴图本地打包）
- **视觉演进**：从初版 2D 透视 → 原生 WebGL2 程序化网格 → **Three.js r147 PBR 3D + 5 张 AI 生成贴图**；同时移除第 1 关遮挡海景的尖锥山，将第 2/3 关升级为平滑多频置换的**连续峡谷/冰川崖壁**。
- **双端 0 报错运行方案**：[three.min.js](file:///E:/ai-career/deploy/23-ai-bridge-rush/web/lib/three.min.js)（607 KB）与 AI 贴图压缩打包文件 [assets_inline.js](file:///E:/ai-career/deploy/23-ai-bridge-rush/web/assets_inline.js)（271 KB）全部以普通 `<script>` 本地加载，**外链 CDN 为 0**，因此在 **GitHub Pages（HTTPS）** 和 **本地双击 `file://`** 下均无跨域（CORS）或断网问题。

### 2. 核心玩法与丰富机制
- **三大 3D 主题关卡 + 无尽模式**：`s1` 海桥初战（碧海落日开阔海景）、`s2` 黄金炮台（荒漠峡谷崖壁）、`s3` 尸潮绝境（极光冰川崖壁）及「无尽模式 · 极限冲分」。
- **精细 3D 模型与动画**：
  - 蓝色装甲小队：`CapsuleGeometry` 双腿摆动奔跑、球形护肩、发光全景护目镜、背包、手持步枪与枪口锥形火舌；
  - 红色重甲敌兵：奔跑动画、圆锥尖刺护肩、牛角头盔黄眼、盾牌与战斧、受击白闪；
  - **12 管旋转黄金加特林炮台**：包裹 `armor_gold` PBR 凹凸贴图的八角底座 + 弹药鼓 + 内外双圈 **12 根独立金色圆筒炮管**实时旋转锁敌；
  - 巨型装甲 Boss（黄金胸甲边框 + 熔炉核心 + 披风 + 双肩炮 + 战锤）、带 `TorusGeometry` 加强筋的**爆破红油桶**、军用装甲箱与脉冲能量门。
- **爽感系统**：击杀充能释放 **「⚡ 轨道轰炸（3 发天降导弹）+ 4 秒 2× 狂暴过载」**、连杀横幅、4 轨动态 WebAudio 电子摇滚 BGM（日常 `138 BPM`，Boss 降临或狂暴过载自动提速至 `152 BPM`），右上「策划面板」支持 AI 托管观战与 JSON 日志导出。

### 3. 文件清单
- 游戏入口：[web/index.html](file:///E:/ai-career/deploy/23-ai-bridge-rush/web/index.html)（`1047` 行）
- 本地引擎与内联资产：[web/lib/three.min.js](file:///E:/ai-career/deploy/23-ai-bridge-rush/web/lib/three.min.js) | [web/assets_inline.js](file:///E:/ai-career/deploy/23-ai-bridge-rush/web/assets_inline.js)
- AI 生成原始 PBR 贴图：[bridge_stone.jpg](file:///E:/ai-career/deploy/23-ai-bridge-rush/web/assets/bridge_stone.jpg) | [canyon_rock.jpg](file:///E:/ai-career/deploy/23-ai-bridge-rush/web/assets/canyon_rock.jpg) | [ocean_water.jpg](file:///E:/ai-career/deploy/23-ai-bridge-rush/web/assets/ocean_water.jpg) | [armor_gold.jpg](file:///E:/ai-career/deploy/23-ai-bridge-rush/web/assets/armor_gold.jpg) | [sky_horizon.jpg](file:///E:/ai-career/deploy/23-ai-bridge-rush/web/assets/sky_horizon.jpg)
- 配置 / 核心 / 评测 / 回放 / 文档：[config.json](file:///E:/ai-career/deploy/23-ai-bridge-rush/config.json) | [engine.js](file:///E:/ai-career/deploy/23-ai-bridge-rush/engine.js) | [evaluate.js](file:///E:/ai-career/deploy/23-ai-bridge-rush/evaluate.js) | [explain.js](file:///E:/ai-career/deploy/23-ai-bridge-rush/explain.js) | [metrics.json](file:///E:/ai-career/deploy/23-ai-bridge-rush/metrics.json) | [DESIGN_DOC.md](file:///E:/ai-career/deploy/23-ai-bridge-rush/DESIGN_DOC.md) | [README.md](file:///E:/ai-career/deploy/23-ai-bridge-rush/README.md)

### 4. 离线实测数据（来自 `metrics.json`）
- **200 关波次校验**：初次通过率 `49.0%`（`openingFairness: 69, laneBalance: 96, bossReachable: 20`）→ 修复后 **`100%`**（平均修复 `1.295` 步，最大 `7` 步）。
- **500 局/档无空投漏斗**：`s1` **`80.0%`**（局均击杀 `187.13`，终局兵力 `93.6`）｜ `s2` **`53.8%`**（局均击杀 `190.68`，终局兵力 `62.66`）｜ `s3` **`27.0%`**（局均击杀 `135.64`，终局兵力 `31.65`）。
- **困难关 `s3` RV 空投对比（500 同种子）**：无空投 `27.0%` → 开局空投黄金加特林+8兵力 **`100.0%`**（提升 **`+73.0 pp`**；`DESIGN_DOC.md` 中据此给出商业化收敛为“限时支援/中盘续命”的建议）。
- **1000 局性能**：总耗时 `465.59 ms`（`2147.81` 局/秒，共 `547,592` 帧），单帧均值 `0.0008 ms`，P95 `0.0017 ms`，最大 `1.2975 ms`。
- **`explain.js` 真实回放片段**：
  ```text
  --- 决策 #42 | 时间 t=10.25s | 当前位置 x=-0.36 -> 目标 左中 (-0.36) ---
    战力状态: 兵力 ×27 | 武器「突击步枪」| 已部署黄金炮台 0 座
    战术意图: 对齐前方红色尸潮/爆破油桶集火
    四项效用评分 (加权总分 = 2.1582):
      1. 数值门收益 (gateValue)  : 原始=0.09 × 权重(2.4) = +0.2057
      2. 武器箱收益 (crateValue) : 原始=0.32 × 权重(2.1) = +0.6723
      3. 清兵防漏   (threatClear): 原始=0.49 × 权重(2.6) = +1.2802
      4. 避险惩罚   (dodgeRisk)  : 原始=0.00 × 权重(-3) = +0.0000
    次优泳道对比: 左翼 (-0.72) 总分 2.1438 (被本步反超 +0.0144)
  ```

---

## 三、休闲三消复刻：`21-ai-game-trinity` — 《三消叠叠乐 · Tile Trinity》

### 1. 核心玩法与机制亮点
- **立体半格堆叠三消**：12 套 Canvas 矢量图标、底部 **7 格消除槽**（同花色插队聚拢）与顶部 **3 格暂存区**。
- **三大微创新**：**冰冻牌（❄️）**需通过常规三消融化；**盲盒暗格（`?`）**揭开压牌后翻面；连续消除触发 `COMBO xN` 倍率、五声音阶音高爬升与微震屏。
- **道具与 RV 闭环**：`撤回 / 移出3格 / 洗牌` 三件套 + 满槽失败弹出**「看激励广告复活（移出3格）」**，内置 5 关渐进拓扑（双塔/金字塔/十字/螺旋/地狱堆叠）+ 按日期固定种子的「每日挑战」。

### 2. 文件清单与实测数据
- 游戏入口：[web/index.html](file:///E:/ai-career/deploy/21-ai-game-trinity/web/index.html)（`1094` 行，0 外链）
- 配置 / 核心 / 评测 / 回放 / 文档：[config.json](file:///E:/ai-career/deploy/21-ai-game-trinity/config.json) | [engine.js](file:///E:/ai-career/deploy/21-ai-game-trinity/engine.js) | [evaluate.js](file:///E:/ai-career/deploy/21-ai-game-trinity/evaluate.js) | [explain.js](file:///E:/ai-career/deploy/21-ai-game-trinity/explain.js) | [metrics.json](file:///E:/ai-career/deploy/21-ai-game-trinity/metrics.json) | [DESIGN_DOC.md](file:///E:/ai-career/deploy/21-ai-game-trinity/DESIGN_DOC.md) | [README.md](file:///E:/ai-career/deploy/21-ai-game-trinity/README.md)
- **200 关生成校验**：初次 `67.5%`（`typeMultiples: 65`）→ 修复后 **`100%`**（平均修复 `0.325` 步）。
- **500 局/档无道具漏斗**：`lv1` **`73.0%`**（峰值占槽 `6.24/7`）｜ `lv3` **`56.6%`**（峰值占槽 `6.53/7`）｜ `lv5` **`23.2%`**（峰值占槽 `6.93/7`）。
- **困难关 `lv5` 道具转化实测**：无道具 `23.2%` → 允许 `1× 移出 + 1× 洗牌` 后 **`72.6%`**（提升 **`+49.4 pp`**，局均消耗 `移出=0.768 / 洗牌=0.500`）。
- **1000 局性能**：总耗时 `1726.28 ms`（`579.28` 局/秒），单步均值 `0.0335 ms`，P95 `0.0724 ms`，最大 `0.5492 ms`。
- **`explain.js` 真实回放片段**：
  ```text
  --- 第 3 步 | 选牌 #3「铃铛」(来源: board, 层数 z=4) ---
    槽位变化: [铃铛, 铃铛] -> [空]
    决策结论: 槽内已有 2 张「铃铛」，点击立即触发三消清槽
    效用分解 (4 因子加权总分 = 4.2000):
      1. 凑三消   (match3)  : 原始=1.00 × 权重(4.2) = +4.2000
      2. 凑对子   (pair)    : 原始=0.00 × 权重(1.45) = +0.0000
      3. 压层解锁 (unlock)  : 原始=0.00 × 权重(1.15) = +0.0000 (解锁下方 0 张)
      4. 槽位风险 (trayRisk): 原始=0.00 × 权重(-3.1) = +0.0000
    次优候选对比: #2「火苗」总分 0.0958 (被本步反超 +4.1042)
    本步结果: 触发三消! 连击 x1, 得分 100 | 融化冰冻牌 #25
  ```

---

## 四、AI 算法决策向：`22-ai-game-duel` — 《三体·试炼场》

### 1. 核心玩法与可解释 AI
- **20×20 俯视角 1v2 对抗**：玩家操控青色三角形（走 `1~2` 格、冷却 `3` 回合冲刺 `3` 格），对抗红色追击型与橙色伏击型 AI，每 `3` 回合刷新试炼点，站够 `2` 回合得分，先到 `5` 分或 `30` 回合高分者胜（在 `README.md` 中说明了对原提示词“3回合拿5分”数学不可行约束的修正）。
- **4 态 FSM + 4 因子效用**：AI 实时在 `Scout / Chase / Ambush / Retreat` 之间切换，棋盘直接标出当前状态字样及「伏击预测格」虚线框；支持键盘 `WASD`/方向键、鼠标点选、手机横屏虚拟摇杆及 `1x~10x` 观战导出。

### 2. 文件清单与实测数据
- 游戏入口：[web/index.html](file:///E:/ai-career/deploy/22-ai-game-duel/web/index.html)（`834` 行，0 外链）
- 配置 / 核心 / 评测 / 回放 / 文档：[config.json](file:///E:/ai-career/deploy/22-ai-game-duel/config.json) | [engine.js](file:///E:/ai-career/deploy/22-ai-game-duel/engine.js) | [evaluate.js](file:///E:/ai-career/deploy/22-ai-game-duel/evaluate.js) | [explain.js](file:///E:/ai-career/deploy/22-ai-game-duel/explain.js) | [metrics.json](file:///E:/ai-career/deploy/22-ai-game-duel/metrics.json) | [README.md](file:///E:/ai-career/deploy/22-ai-game-duel/README.md)
- **200 关 BFS 质检**：初次 `41.5%`（`connectivity: 44, spawnTrialDist: 77, trialAccessibility: 3, trialSpacing: 39`）→ 修复后 **`100%`**（平均 `0.99` 步）。
- **500 局/档校准**：初版 1v2 失衡导致 Bot 胜率仅 `3.8% / 1.4% / 2.2%`；重平衡 AI 步速与对称打断机制后，仅调 `config.json` 权重实测达到：`easy` **`72.6%`** ｜ `normal` **`52.0%`** ｜ `hard` **`27.0%`**（四态 `Scout / Chase / Ambush / Retreat` 均有稳定占比）。
- **1000 局性能**：总耗时 `3240.84 ms`（`308.56` 局/秒，共 `29,049` 回合），单回合均值 `0.1073 ms`，P95 `0.1775 ms`，最大 `2.05 ms`。

---

## 五、本地运行、离线验真与 GitHub Pages 部署命令

### 1. 直接试玩（无需任何构建或服务器）
- 主打 3D 版：`E:\ai-career\deploy\23-ai-bridge-rush\web\index.html`
- 三消叠牌版：`E:\ai-career\deploy\21-ai-game-trinity\web\index.html`
- 战术 AI 版：`E:\ai-career\deploy\22-ai-game-duel\web\index.html`

### 2. 一键重跑离线评测与决策回放（Node 无依赖）
```powershell
node E:\ai-career\deploy\23-ai-bridge-rush\evaluate.js
node E:\ai-career\deploy\23-ai-bridge-rush\explain.js

node E:\ai-career\deploy\21-ai-game-trinity\evaluate.js
node E:\ai-career\deploy\21-ai-game-trinity\explain.js

node E:\ai-career\deploy\22-ai-game-duel\evaluate.js
node E:\ai-career\deploy\22-ai-game-duel\explain.js
```

### 3. GitHub Pages 推送说明
三个项目的 `web/` 目录均为纯静态资源（无 `npm`、无打包步骤、无外网 CDN），直接随 `deploy/` 推送到 `yeyocy.github.io` 仓库即可通过浏览器在线试玩与查看源码。

---

## 六、局限性与投递话术参考

### 诚实局限性（面试被追问时可直接坦诚说明）
1. **3D 美术资源深度**：`23-ai-bridge-rush` 已接入 Three.js PBR 光影、软阴影与 5 张 AI 贴图，但士兵/Boss 仍由程序化几何体拼接与刚体摆动驱动，尚未接入外部 `.glb` 骨骼蒙皮动画。
2. **Bot 代表基准能力而非人类极限**：三款游戏的 Bot 均为单步/短视效用评分器，未做深层前瞻搜索（如 MCTS），用于横向校准难度漏斗有效，但人类高手可通过运营/卡位打出更高上限。
3. **商业激励参数需收敛**：`23-ai-bridge-rush` 仿真中“开局直接空投黄金加特林+8兵力”将困难关胜率拉至 `100%`，实际商业版需收敛为“中盘限时支援”以平衡付费深度。

### 给 HR（王女士）的发送话术参考（可直接微调使用）
> 王女士您好！看到贵司游戏策划实习生岗位看重「用 AI 复刻完整休闲游戏」「关注业务数据」和「用 AI 输出策划方案」。我最近专门用 AI 协作跑通了 2 个完整可玩的休闲项目（无需下载，网页直接试玩）：  
> 1）**《海桥狂潮 3D》**：对标《Last War / 向僵尸开炮》海桥数值门割草玩法，用 Three.js PBR + AI 生成贴图做出 3D 跨海桥、12 管黄金加特林炮台和动态 BGM，并用 1500 局自动仿真校准出三关 `80.0% / 53.8% / 27.0%` 的通关率漏斗（附 RV 空投提效测算与一页纸策划案）；  
> 2）**《三消叠叠乐》**：立体叠牌三消复刻（含冰冻、盲盒、激励复活），用仿真校准出 `73.0% / 56.6% / 23.2%` 难度梯度并测出道具可将卡点关通关率提升 `+49.4 pp`。  
> 附上在线试玩链接和对应策划案，期待有机会进一步交流！
