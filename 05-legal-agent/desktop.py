"""律策 · 桌面端入口

把一个 FastAPI 服务包成独立窗口应用：
  双击 → 起本地服务 → 弹出应用窗口（无地址栏、无标签页）

用法：
    python desktop.py            # 正常启动（弹窗口）
    set SKIP_WINDOW=1 && python desktop.py   # 只起服务不开窗口（调试用）
"""
from __future__ import annotations

import os
import socket
import sys
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)                      # 保证 server 能找到 agent 包与 ../04 等兄弟目录
sys.path.insert(0, str(ROOT))

APP_TITLE = "律策 · 企业法务助手"
WINDOW_SIZE = (1200, 840)


def _free_port() -> int:
    """让系统分配一个空闲端口，避免和 8005 冲突。"""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _serve(port: int) -> None:
    import uvicorn

    uvicorn.run("server:app", host="127.0.0.1", port=port, log_level="warning")


def _wait_ready(port: int, timeout: float = 30.0) -> bool:
    """等服务真的能响应，再开窗口，避免白屏。"""
    deadline = time.time() + timeout
    url = f"http://127.0.0.1:{port}/api/health"
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1.5) as r:
                if r.status == 200:
                    return True
        except Exception:
            time.sleep(0.25)
    return False


def main() -> int:
    port = int(os.environ.get("PORT") or 0) or _free_port()
    threading.Thread(target=_serve, args=(port,), daemon=True).start()

    if not _wait_ready(port):
        print("服务启动超时，请检查端口占用或依赖是否齐全。")
        return 1

    if os.environ.get("SKIP_WINDOW"):
        print(f"[debug] 服务已就绪：http://127.0.0.1:{port}/client")
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            return 0

    try:
        import webview
    except ImportError:
        print("缺少 pywebview，请先运行：")
        print(r'  "C:\Users\zhangsan\AppData\Local\Programs\Python\Python312\python.exe" -m pip install pywebview')
        return 1

    webview.create_window(
        APP_TITLE,
        f"http://127.0.0.1:{port}/client",
        width=WINDOW_SIZE[0],
        height=WINDOW_SIZE[1],
        min_size=(900, 620),
        text_select=True,
    )
    webview.start()          # 阻塞，直到用户关窗口
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
