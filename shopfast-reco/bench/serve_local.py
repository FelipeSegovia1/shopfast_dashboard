"""Servidor HTTP mínimo (stdlib) que expone la misma lógica de rec-api para medir
rendimiento en un entorno sin FastAPI. Sólo para benchmark local."""
import json, sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api"))
from app.core import ModelClient, RateLimiter, valid_api_key
model = ModelClient(mode="local"); limiter = RateLimiter(rate_per_min=100, burst=20)

class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    disable_nagle_algorithm = True
    def log_message(self, *a): pass
    def send(self, code, obj):
        b = json.dumps(obj).encode(); self.send_response(code)
        self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b)))
        self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/health": return self.send(200, {"status": "ok"})
        key = self.headers.get("x-api-key")
        if not valid_api_key(key): return self.send(401, {"detail": "API Key inválida"})
        if not key.startswith("loadtest") and not limiter.allow(key): return self.send(429, {"detail": "rate limit"})
        if u.path.startswith("/v1/recommendations/"):
            q = parse_qs(u.query); n = int(q.get("n", ["10"])[0])
            return self.send(200, model.recommend({"user_id": int(u.path.rsplit("/", 1)[1]), "n": n,
                                                   "explain": q.get("explain", ["false"])[0] == "true"}))
        self.send(404, {"detail": "not found"})

class Server(ThreadingHTTPServer):
    request_queue_size = 128   # optimización: backlog TCP (default 5 provocaba p99≈1 s con 50 usuarios)
    daemon_threads = True

if __name__ == "__main__":
    Server(("127.0.0.1", 8099), H).serve_forever()
