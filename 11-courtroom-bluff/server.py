#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""破绽法庭 · 本地启动脚本（纯标准库，零第三方依赖）

    python server.py              # http://127.0.0.1:8011
    python server.py --port 8020  # 换端口
    python server.py --no-open    # 不自动开浏览器

除了托管 web/ 静态文件，还提供一个 /api/llm 反向代理：
浏览器直连大多数 OpenAI 兼容服务会被 CORS 拦掉，走本地代理即可绕开，
且 API Key 只在本机内存里透传，不落盘。

注意：直接双击 web/index.html 也能完整游玩（数据在 bundle_data.js 与 eval_report.js 里），
server.py 只是让「接入真实 LLM」和「用 fetch 校验报告」这两件事更方便。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import urllib.error
import urllib.request
import webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.abspath(__file__))
WEB_DIR = os.path.join(ROOT, "web")
DEFAULT_PORT = 8011


class Handler(SimpleHTTPRequestHandler):
    server_version = "CourtroomBluff/1.0"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=WEB_DIR, **kwargs)

    def log_message(self, fmt, *args):  # 静音常规访问日志，仅保留错误
        if str(args[1] if len(args) > 1 else "")[:1] in ("4", "5"):
            sys.stderr.write("[%s] %s\n" % (self.log_date_time_string(), fmt % args))

    def _json(self, code: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/health":
            return self._json(200, {"ok": True, "service": "courtroom-bluff", "version": "1.0.0"})
        return super().do_GET()

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
        self.end_headers()

    def do_POST(self):
        if self.path != "/api/llm":
            return self._json(404, {"ok": False, "error": "not found"})
        length = int(self.headers.get("Content-Length") or 0)
        try:
            req = json.loads(self.rfile.read(length).decode("utf-8"))
        except Exception:
            return self._json(400, {"ok": False, "error": "请求体不是合法 JSON"})

        base_url = (req.get("base_url") or "").rstrip("/")
        api_key = req.get("api_key") or ""
        model = req.get("model") or ""
        messages = req.get("messages") or []
        if not base_url or not model or not messages:
            return self._json(400, {"ok": False, "error": "缺少 base_url / model / messages"})

        endpoint = base_url if base_url.endswith("/chat/completions") else base_url + "/chat/completions"
        payload = json.dumps({
            "model": model,
            "messages": messages,
            "temperature": req.get("temperature", 0.7),
            "max_tokens": req.get("max_tokens", 400),
        }).encode("utf-8")
        upstream = urllib.request.Request(
            endpoint,
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": "Bearer %s" % api_key,
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(upstream, timeout=45) as resp:
                raw = resp.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:400]
            return self._json(502, {"ok": False, "error": "上游 HTTP %s" % exc.code, "detail": detail})
        except Exception as exc:
            return self._json(502, {"ok": False, "error": "上游不可达：%s" % exc})

        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw.encode("utf-8"))


def serve(port: int = DEFAULT_PORT, open_browser: bool = True) -> None:
    if not os.path.isdir(WEB_DIR):
        raise SystemExit("找不到 web/ 目录：%s" % WEB_DIR)
    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = "http://127.0.0.1:%d/index.html" % port
    print("破绽法庭 · 本地庭审已开庭")
    print("  主界面     %s" % url)
    print("  评测报告   http://127.0.0.1:%d/eval_report.json" % port)
    print("  LLM 代理   POST http://127.0.0.1:%d/api/llm" % port)
    print("  端口 %d  |  Ctrl+C 结束" % port)
    if open_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n闭庭。")
    finally:
        httpd.server_close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="破绽法庭本地服务")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--no-open", action="store_true")
    args = parser.parse_args()
    serve(args.port, not args.no_open)
