# -*- coding: utf-8 -*-
"""OfferRadar 本地服务（纯标准库，默认 8013）。

    python server.py                 # 起服务并自动打开浏览器
    python server.py --port 9000
    python server.py --no-open

前端本身双击 web/index.html 就能跑（零 CORS、零依赖）。这个服务只提供三件事：
  1. 省得每次去文件管理器里找 index.html；
  2. 给 curl / 脚本 / 别的 agent 一个编程入口（体检、话术打分、漏斗统计）；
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

from radar import ai_smell, funnel as FN, jd_xray  # noqa: E402

MIME = {
    ".html": "text/html; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".png": "image/png",
    ".svg": "image/svg+xml",
    ".md": "text/markdown; charset=utf-8",
}

_cache: dict = {}


def funnel_rows() -> list[dict]:
    if "rows" not in _cache:
        with open(os.path.join(ROOT, "data", "funnel_90.json"), "r", encoding="utf-8") as fh:
            _cache["rows"] = json.load(fh)["samples"]
    return _cache["rows"]


def campus_rows() -> list[dict]:
    if "campus" not in _cache:
        with open(os.path.join(ROOT, "data", "campus_top120.json"), "r", encoding="utf-8") as fh:
            _cache["campus"] = json.load(fh)["samples"]
    return _cache["campus"]


class Handler(BaseHTTPRequestHandler):
    server_version = "OfferRadar/1.0"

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
                "rules": len(jd_xray.RULES), "gates": len(jd_xray.HARD_GATES),
                "funnel": len(funnel_rows()), "campus": len(campus_rows()),
            })
        if path == "/api/report":
            return self._static("eval_report.json")
        if path == "/api/presets":
            return self._json({"presets": jd_xray.PRESETS})

        if path == "/api/xray":
            text = (qs.get("text") or [""])[0]
            res = jd_xray.inspect(text)
            res.pop("text", None)
            return self._json(res)

        if path == "/api/smell":
            text = (qs.get("text") or [""])[0]
            jd = (qs.get("jd") or [""])[0]
            res = ai_smell.diagnose(text, jd)
            res.pop("text", None)
            return self._json(res)

        if path == "/api/funnel":
            rows = funnel_rows()
            stage = (qs.get("stage") or ["read"])[0]
            if stage not in ("read", "resume_req", "interview"):
                return self._json({"error": "stage 必须是 read / resume_req / interview"}, 400)
            s = FN.summarize(rows)
            if stage != "read":
                s["comparisons"] = [c for block in s["stage_matrix"] if True for c in block["rows"] if c["stage"] == stage]
            return self._json(s)

        if path == "/api/campus":
            rows = campus_rows()
            track = (qs.get("track") or [""])[0]
            city = (qs.get("city") or [""])[0]
            kw = (qs.get("q") or [""])[0]
            out = []
            for s in rows:
                if track and s["track"] != track:
                    continue
                if city and city not in s["cities"]:
                    continue
                if kw and kw not in (s["company"] + s["roles_short"] + s["industry"] + s["major"]):
                    continue
                out.append(s)
            return self._json({"n": len(out), "samples": out})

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

        if path == "/api/xray":
            res = jd_xray.inspect(str(payload.get("text") or ""))
            res.pop("text", None)
            return self._json(res)
        if path == "/api/smell":
            res = ai_smell.diagnose(str(payload.get("text") or ""), str(payload.get("jd") or ""))
            res.pop("text", None)
            return self._json(res)
        return self._json({"error": "not found", "path": path}, 404)


def build_server(port: int = 8013, host: str = "127.0.0.1") -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), Handler)


def main() -> int:
    ap = argparse.ArgumentParser(description="OfferRadar 本地服务")
    ap.add_argument("--port", type=int, default=8013)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--no-open", action="store_true")
    args = ap.parse_args()

    httpd = build_server(args.port, args.host)
    url = "http://%s:%d/" % (args.host, httpd.server_address[1])
    print("OfferRadar 已启动：%s" % url)
    print("  · 页面        %s" % url)
    print("  · 报告        %sapi/report" % url)
    print("  · JD 体检     %sapi/xray?text=需现场走访并跟进案件回款" % url)
    print("  · 话术打分    %sapi/smell?text=非常荣幸能与您沟通" % url)
    print("  · 漏斗统计    %sapi/funnel?stage=read" % url)
    print("  · 校招池      %sapi/campus?track=B_互联网AI运营BD内容" % url)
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
