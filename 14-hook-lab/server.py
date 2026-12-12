# -*- coding: utf-8 -*-
"""HookLab 本地服务（纯标准库，默认 8014）。

    python server.py                 # 起服务并自动打开浏览器
    python server.py --port 9000
    python server.py --no-open

前端本身双击 web/index.html 就能跑（零 CORS、零依赖）。这个服务只提供三件事：
  1. 省得每次去文件管理器里找 index.html；
  2. 给 curl / 脚本 / 别的 agent 一个编程入口（拆镜、改装、分镜）；
  3. 把「页面上点出来的结论」暴露成 HTTP 接口，方便接进 CI 或面试演示。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
WEB = os.path.join(ROOT, "web")

from hooklab import analyzer as A          # noqa: E402
from hooklab import remixer as RX          # noqa: E402
from hooklab import rules as R             # noqa: E402
from hooklab import storyboard as SB       # noqa: E402

MIME = {
    ".html": "text/html; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".png": "image/png",
    ".svg": "image/svg+xml",
    ".md": "text/markdown; charset=utf-8",
}


class Handler(BaseHTTPRequestHandler):
    server_version = "HookLab/1.0"

    def log_message(self, fmt, *args):
        if "--verbose" in sys.argv:
            sys.stderr.write("  %s - %s\n" % (self.address_string(), fmt % args))

    # -- helpers ---------------------------------------------------------
    def _send(self, body: bytes, ctype: str, code: int = 200):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code: int = 200):
        self._send(json.dumps(obj, ensure_ascii=False, indent=1).encode("utf-8"),
                   "application/json; charset=utf-8", code)

    def _static(self, name: str):
        path = os.path.normpath(os.path.join(WEB, name))
        if not path.startswith(WEB) or not os.path.isfile(path):
            return self._json({"error": "missing asset: %s" % name}, 404)
        with open(path, "rb") as fh:
            body = fh.read()
        ext = os.path.splitext(path)[1].lower()
        self._send(body, MIME.get(ext, "application/octet-stream"))

    # -- routes ----------------------------------------------------------
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = urllib.parse.unquote(parsed.path)
        qs = urllib.parse.parse_qs(parsed.query)

        if path in ("/", "/index.html"):
            return self._static("index.html")
        if path == "/api/health":
            return self._json({
                "ok": True, "version": "1.0.0",
                "negatives": len(R.NEGATIVES), "positives": len(R.POSITIVES),
                "rules": len(R.NEGATIVES), "platforms": len(R.PLATFORMS),
                "presets": len(R.PRESETS),
            })
        if path == "/api/report":
            return self._static("eval_report.json")
        if path == "/api/presets":
            return self._json({"presets": [{"id": p["id"], "title": p["title"],
                                            "expect": p["expect"], "platform": p["platform"],
                                            "text": p["text"]} for p in R.PRESETS]})
        if path == "/api/rules":
            return self._json(A.rule_catalog())

        if path == "/api/analyze":
            text = (qs.get("text") or [""])[0]
            plat = (qs.get("platform") or ["kuaishou"])[0]
            res = A.analyze(text, plat)
            res.pop("text", None)
            return self._json(res)

        if path == "/api/remix":
            text = (qs.get("text") or [""])[0]
            plat = (qs.get("platform") or ["kuaishou"])[0]
            rx = RX.remix_all(text, plat)
            for v in rx["variants"]:
                v.pop("text", None)
            return self._json(rx)

        if path == "/api/storyboard":
            text = (qs.get("text") or [""])[0]
            plat = (qs.get("platform") or ["kuaishou"])[0]
            return self._json(SB.compile_storyboard(text, plat))

        if path.startswith("/") and path != "/":
            return self._static(path.lstrip("/"))
        return self._json({"error": "not found", "path": path}, 404)

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = urllib.parse.unquote(parsed.path)
        try:
            length = int(self.headers.get("Content-Length") or 0)
            payload = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}
        except (ValueError, UnicodeDecodeError):
            return self._json({"error": "body 必须是 JSON"}, 400)

        text = str(payload.get("text") or "")
        plat = str(payload.get("platform") or "kuaishou")
        if path == "/api/analyze":
            res = A.analyze(text, plat)
            res.pop("text", None)
            return self._json(res)
        if path == "/api/remix":
            return self._json(RX.remix_all(text, plat))
        if path == "/api/storyboard":
            return self._json(SB.compile_storyboard(text, plat))
        return self._json({"error": "not found", "path": path}, 404)


def build_server(port: int = 8014, host: str = "127.0.0.1") -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), Handler)


def main() -> int:
    ap = argparse.ArgumentParser(description="HookLab 本地服务")
    ap.add_argument("--port", type=int, default=8014)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--no-open", action="store_true")
    args = ap.parse_args()

    httpd = build_server(args.port, args.host)
    url = "http://%s:%d/" % (args.host, httpd.server_address[1])
    print("HookLab 已启动：%s" % url)
    print("  · 页面      %s" % url)
    print("  · 报告      %sapi/report" % url)
    print("  · 拆镜      %sapi/analyze?text=大家好今天我来分享一下&platform=douyin" % url)
    print("  · 改装      %sapi/remix?text=大家好今天我来分享一下" % url)
    print("  · 分镜      %sapi/storyboard?text=婚礼进行到一半，红酒泼在我婚纱上。" % url)
    print("  · 规则库    %sapi/rules" % url)
    print("  Ctrl+C 停止")
    if not args.no_open:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
