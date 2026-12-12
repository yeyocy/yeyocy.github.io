# CDP 使用约定（给 Antigravity / 任何要接管 Chrome 的 agent）

> 直接整段复制给 Antigravity。它按这个执行就不会再让 BOSS 页面刷。

---

## 你连这个

| 项 | 值 |
|---|---|
| 调试端口 | **9223** |
| user-data-dir | `C:\Users\zhangsan\AppData\Local\ChromeCDP-Antigravity` |
| 发现地址 | `GET http://127.0.0.1:9223/json/version` |
| 连接 | `connect_over_cdp("http://127.0.0.1:9223")` ← **用 http 端点，不要硬编码 ws 地址** |

> 不要写死 `ws://127.0.0.1:9223/devtools/browser/<id>`——那个 id 每次 Chrome 重启都会变。传 http 端点，客户端会自己请求 `/json/version` 拿到当前 ws。

实例已启动，冷启动完成。它是一个独立 profile，**和你之前用的那个不共享任何东西**。

---

## 你不许碰这个

| 项 | 值 |
|---|---|
| 端口 | **9222** |
| user-data-dir | `C:\Users\zhangsan\AppData\Local\ChromeCDP` |

**原因**：9222 是 DSH 专用实例，里面有 BOSS 直聘的登录态。BOSS 页面有反调试检测，**任何 CDP 客户端一旦启用 `Runtime.enable`（你的 `list_console_messages` 需要它），页面就会进入 `location.reload()` 死循环，1.5 秒一轮。**

---

## 三条硬规则

1. **不要 `Target.attachToTarget` 到 9222 上的任何页面**
2. **不要通过 9222 发 `Runtime.enable` / `Page.enable` / `Debugger.enable` / `Network.enable`**
3. **要看 zhipin.com，在 9223 里看**（需要你自己登录一次，那个 profile 是空的）

---

## 为什么（一句话原理）

BOSS 检测的是「**有没有 CDP 订阅**」，不是「有没有 WebSocket 连接」：

- 只 attach + `Runtime.evaluate`（一次性执行）→ **安全**。实测 16 秒 6 次采样，页面长度、`performance.now()`、`navType` 全部稳定
- 一旦发 `Runtime.enable` → **页面立刻开始自我重载**。实测：第 1 次读取成功，第 2 次就报 `Session with given id not found`（target 被销毁）

所以「连接」没问题，「订阅」才是触发器。

---

## 自检

不确定自己连的是哪个，跑这两条，返回值里的 `webSocketDebuggerUrl` 不同就对了：

```bash
curl http://127.0.0.1:9222/json/version
curl http://127.0.0.1:9223/json/version
```

如果两个都返回同一个 ws 地址，说明你连错了实例，立刻断开并改 9223。
