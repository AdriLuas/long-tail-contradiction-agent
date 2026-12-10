"""Contradiction & Liquidity Stress Agent — web server.

Stdlib only (Python 3.10+). No pip installs needed:
    python3 app.py
then open http://localhost:8000

Optional .env (copy .env.example -> .env):
    COINGECKO_API_KEY=...   Analyst key (pluggable, never hardcoded)
"""

import json
import os
import threading
import time
import urllib.parse
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import analyze

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")

# Optional .env loading (stdlib only, no dependency).
_env_path = os.path.join(BASE_DIR, ".env")
if os.path.exists(_env_path):
    for line in open(_env_path):
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip("\"'"))

_ANALYZE_CACHE = {}
_ANALYZE_TTL = 180
_LOCK = threading.Lock()


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=STATIC_DIR, **kw)

    def log_message(self, *a):  # keep the console clean
        pass

    def _json(self, obj, status=200):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/health":
            return self._json({"ok": True, "key_configured": bool(os.environ.get("COINGECKO_API_KEY"))})
        if parsed.path == "/api/analyze":
            q = urllib.parse.parse_qs(parsed.query).get("q", [""])[0].strip()
            if not q:
                return self._json({"error": "Parameter ?q= kosong. Masukkan ticker atau alamat mint."}, 400)
            key = q.lower()
            with _LOCK:
                hit = _ANALYZE_CACHE.get(key)
                if hit and time.time() - hit[0] < _ANALYZE_TTL:
                    return self._json(hit[1])
            try:
                result = analyze.analyze(q)
            except ValueError as e:
                return self._json({"error": str(e)}, 404)
            except Exception as e:  # noqa: BLE001 - surface as API error, never crash
                return self._json({"error": f"Analisis gagal: {e}"}, 500)
            with _LOCK:
                _ANALYZE_CACHE[key] = (time.time(), result)
            return self._json(result)
        if parsed.path in ("/", "/index.html"):
            self.path = "/index.html"
        return super().do_GET()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8000"))
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"Contradiction Agent berjalan di http://localhost:{port}")
    print("API key CoinGecko:", "terpasang" if os.environ.get("COINGECKO_API_KEY") else "tidak ada (mode Demo API publik)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
