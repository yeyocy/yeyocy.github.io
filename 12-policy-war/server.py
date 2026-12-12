# -*- coding: utf-8 -*-
"""PolicyWar 本地服务（纯标准库，默认 8012）。

    python server.py            # 起服务并自动打开浏览器
    python server.py --port 9000
    python server.py --no-open

前端本身双击 web/index.html 就能跑（零 CORS、零依赖）。这个服务只做三件事：
  1. 省得你每次去文件管理器里找 index.html；
  2. 给外部（curl / 脚本 / 别的 agent）一个编程入口；
  3. 把「页面上拖滑块看到的那套计算」暴露成 HTTP 接口，方便把策略接进 CI。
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

from policy import detector, economics as EC, lexicon as LX  # noqa: E402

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


def benchmark_records() -> list[dict]:
    """载入 120 条样本并预计算三种模式的分数（进程内缓存）。"""
    if "records" in _cache:
        return _cache["records"]
    with open(os.path.join(ROOT, "data", "benchmark_120.json"), "r", encoding="utf-8") as fh:
        bench = json.load(fh)
    records = []
    for s in bench["samples"]:
        records.append({
            "id": s["id"], "label": s["label"], "family": s["family"],
            "tier": s["tier"], "gmv": s["gmv"], "penalty": s["penalty"],
            "appeal": s["appeal"], "text": s["text"], "attack_type": s["attack_type"],
            "scores": {m: detector.inspect(s["text"], m)["score"] for m in LX.MODE_ORDER},
        })
    _cache["records"] = records
    return records


class Handler(BaseHTTPRequestHandler):
    server_version = "PolicyWar/1.0"

    def log_message(self, fmt, *args):  # 安静一点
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

    # -- routes ----------------------------------------------------------
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = urllib.parse.unquote(parsed.path)
        qs = urllib.parse.parse_qs(parsed.query)

        if path in ("/", "/index.html"):
            return self._static("index.html")

        if path == "/api/health":
            return self._json({"ok": True, "version": "1.0.0",
                               "rules": len(LX.RULES), "samples": len(benchmark_records())})

        if path == "/api/report":
            return self._static("eval_report.json", json_response=True)

        if path == "/api/inspect":
            text = (qs.get("text") or [""])[0]
            mode = (qs.get("mode") or [LX.DEFAULT_POLICY["mode"]])[0]
            if mode not in LX.MODE_ORDER:
                return self._json({"error": "mode 必须是 %s" % "/".join(LX.MODE_ORDER)}, 400)
            res = detector.inspect(text, mode)
            base = detector.naive_inspect(text)
            return self._json({
                "text": text, "mode": mode, "score": res["score"], "norm": res["norm"],
                "families": res["families"], "hits": [{k: h[k] for k in ("rule", "label", "term", "weight", "family")} for h in res["hits"]],
                "exempted": len(res["exempted"]), "parts": res["parts"],
                "obfuscated": res["obfuscated"], "evidence": res["evidence"],
                "baseline": {"blocked": base["blocked"], "hits": [h["term"] for h in base["hits"]]},
                "explain": detector.explain(res),
            })

        if path == "/api/variants":
            text = (qs.get("text") or [""])[0]
            from policy import redteam
            return self._json(redteam.demo_variants(text))

        if path == "/api/evaluate":
            mode = (qs.get("mode") or [LX.DEFAULT_POLICY["mode"]])[0]
            try:
                th = float((qs.get("threshold") or [LX.DEFAULT_POLICY["threshold"]])[0])
                band = float((qs.get("band") or [LX.DEFAULT_POLICY["band"]])[0])
            except ValueError:
                return self._json({"error": "threshold / band 必须是数字"}, 400)
            wl = (qs.get("whitelist") or ["0"])[0] in ("1", "true", "yes")
            if mode not in LX.MODE_ORDER:
                return self._json({"error": "mode 必须是 %s" % "/".join(LX.MODE_ORDER)}, 400)
            policy = {"mode": mode, "threshold": th, "band": band, "whitelist": wl}
            m = EC.evaluate(benchmark_records(), policy)
            m.pop("detail", None)
            return self._json(m)

        return self._json({"error": "not found", "path": path}, 404)

    def _static(self, name: str, json_response: bool = False):
        path = os.path.join(WEB, name)
        if not os.path.isfile(path):
            return self._json({"error": "missing asset: %s" % name}, 404)
        ext = os.path.splitext(name)[1].lower()
        with open(path, "rb") as fh:
            body = fh.read()
        self._send(body, MIME.get(ext, "application/octet-stream"))


def build_server(port: int = 8012, host: str = "127.0.0.1") -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), Handler)


def main() -> int:
    ap = argparse.ArgumentParser(description="PolicyWar 本地服务")
    ap.add_argument("--port", type=int, default=8012)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--no-open", action="store_true")
    args = ap.parse_args()

    httpd = build_server(args.port, args.host)
    url = "http://%s:%d/" % (args.host, httpd.server_address[1])
    print("PolicyWar 已启动：%s" % url)
    print("  · 页面        %s" % url)
    print("  · 报告 JSON   %sapi/report" % url)
    print("  · 单条检测    %sapi/inspect?text=加微信领券" % url)
    print("  · 参数评估    %sapi/evaluate?mode=balanced&threshold=0.62&band=0.12" % url)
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
