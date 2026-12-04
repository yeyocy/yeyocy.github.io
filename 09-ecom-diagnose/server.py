"""零依赖 HTTP 服务：/ 返回 demo 页，/api/diagnose 做诊断，/api/metrics 返回评测指标。

用标准库而不是 FastAPI，是为了让别人 clone 下来 `python server.py` 就能跑，
不用装任何东西——演示项目最怕的就是「跑不起来」。
"""

import json
import pathlib
import sys
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE))

from edd.diagnose import diagnose
from eval import run as run_eval

PORT = 8003


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, body: bytes, ctype: str = "application/json; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code: int = 200):
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"))

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            html = (HERE / "web" / "index.html").read_bytes()
            self._send(200, html, "text/html; charset=utf-8")
        elif self.path == "/api/metrics":
            r = run_eval()
            self._json({"cases": r["cases"], "tp": r["tp"], "fp": r["fp"], "fn": r["fn"],
                        "recall": r["recall"], "precision": r["precision"], "f1": r["f1"]})
        elif self.path == "/api/samples":
            data = json.loads((HERE / "data" / "eval" / "cases.json").read_text(encoding="utf-8"))
            self._json([{"id": c["id"], "category": c["category"], "title": c["title"],
                         "selling_points": c["selling_points"], "detail": c["detail"]}
                        for c in data["cases"]])
        else:
            self._json({"error": "not found"}, 404)

    def do_POST(self):
        if self.path != "/api/diagnose":
            self._json({"error": "not found"}, 404)
            return
        try:
            n = int(self.headers.get("Content-Length", 0))
            payload = json.loads(self.rfile.read(n).decode("utf-8"))
            title = (payload.get("title") or "").strip()
            detail = (payload.get("detail") or "").strip()
            category = payload.get("category") or "通用"
            sp = payload.get("selling_points") or []
            if isinstance(sp, str):
                sp = [x.strip() for x in sp.split("\n") if x.strip()]
            if not title and not detail:
                self._json({"error": "标题和详情至少填一个"}, 400)
                return
            self._json(diagnose(title, sp, detail, category))
        except Exception as e:
            self._json({"error": repr(e)}, 500)

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    print(f"商品页诊断器 · http://127.0.0.1:{PORT}")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
