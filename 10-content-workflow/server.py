"""零依赖 HTTP 服务：/ 返回 demo 页，/api/generate 生成选题卡，/api/metrics 返回评测指标。"""

import json
import pathlib
import sys
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE))

from cw.generate import generate
from cw.platform import PLATFORMS
from eval import main as run_eval

PORT = 8004


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"))

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self._send(200, (HERE / "web" / "index.html").read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/api/platforms":
            self._json({k: {"name": v.name, "title_max": v.title_max,
                            "title_best": list(v.title_best), "notes": v.notes}
                        for k, v in PLATFORMS.items()})
        elif self.path == "/api/metrics":
            r = run_eval()
            self._json({"scenarios": r["scenarios"], "items": r["items"], "ready": r["ready"],
                        "need_context": r["need_context"], "avg_score": r["avg_score"],
                        "check_pass_rate": r["check_pass_rate"]})
        else:
            self._json({"error": "not found"}, 404)

    def do_POST(self):
        if self.path != "/api/generate":
            self._json({"error": "not found"}, 404)
            return
        try:
            n = int(self.headers.get("Content-Length", 0))
            p = json.loads(self.rfile.read(n).decode("utf-8"))
            topic = (p.get("topic") or "").strip()
            audience = (p.get("audience") or "").strip()
            platform = p.get("platform") or "xhs"
            pains = p.get("pain_points") or []
            if isinstance(pains, str):
                pains = [x.strip() for x in pains.replace("、", "\n").split("\n") if x.strip()]
            if not topic or not audience:
                self._json({"error": "主题和目标人群必填"}, 400)
                return
            self._json(generate(topic, audience, pains, platform,
                                compare_with=(p.get("compare_with") or None),
                                misconception=(p.get("misconception") or None),
                                result=(p.get("result") or None)))
        except Exception as e:
            self._json({"error": repr(e)}, 500)

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    print(f"选题工作流 · http://127.0.0.1:{PORT}")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
