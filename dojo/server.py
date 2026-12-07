"""Rebuttal Dojo web demo: static page plus JSON endpoints.  python server.py --port 8501
env: RD_RETR_URL (retrieval service), DOJO_ENV (API keys for the built-in presets), RD_PRESETS (presets.json),
     RD_TOKEN (if set, the page needs ?k=<token> once; a cookie keeps the browser in), RD_BASE_URL / RD_API_KEY (one OpenAI-compatible endpoint whose /models fill the picker), RD_ALLOW_CUSTOM=0 (disable custom endpoints),
     RD_PUBLIC=1 (anyone may open the page and runs on their own API key; only a visitor with the link's key uses the server's keys), RD_CUSTOM_HOSTS (hosts a custom endpoint may use)"""
import os, sys, json, argparse, traceback, hashlib, hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
sys.path.insert(0, os.path.dirname(__file__))
import pipeline as P
import models as M
import budget
from examples import EXAMPLES

REG = M.Registry()
_DIST = os.path.join(os.path.dirname(__file__), "..", "web", "dist")
WEB = os.environ.get("RD_WEB") or _DIST if os.path.isfile(os.path.join(_DIST, "index.html")) else os.path.join(os.path.dirname(__file__), "web")  # React build if present, else the single-file page
MIME = {".html": "text/html; charset=utf-8", ".css": "text/css", ".js": "text/javascript", ".svg": "image/svg+xml", ".png": "image/png", ".json": "application/json", ".woff2": "font/woff2", ".ico": "image/x-icon"}

TOKEN = os.environ.get("RD_TOKEN", "")
TOKEN_SHA = os.environ.get("RD_TOKEN_SHA256", "")   # a deployment can hold only the hash of the link's key
NO_KEY = "<!doctype html><meta charset=utf-8><title>Rebuttal Dojo</title><p style='font:16px system-ui;margin:3rem'>Please open the full link you were given, including the part after ?k=.</p>".encode()

def _ok(v):
    if not v: return False
    if TOKEN and hmac.compare_digest(v.encode(), TOKEN.encode()): return True
    return bool(TOKEN_SHA) and hmac.compare_digest(hashlib.sha256(v.encode()).hexdigest(), TOKEN_SHA)

PUBLIC = os.environ.get("RD_PUBLIC") == "1"
MAX_BODY = 2_000_000

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _authed(self):
        """Whether to serve the request. self.trusted: whether it may use the server's own keys."""
        self.trusted = False
        if not (TOKEN or TOKEN_SHA): self.trusted = not PUBLIC; return True
        if any(_ok(c.strip()[5:]) for c in (self.headers.get("Cookie") or "").split(";") if c.strip().startswith("rd_k=")): self.trusted = True; return True
        if self.command == "GET":
            k = next((q[2:] for q in (self.path.split("?", 1) + [""])[1].split("&") if q.startswith("k=")), "")
            if _ok(k):
                self.send_response(302); self.send_header("Set-Cookie", "rd_k=" + k + "; Path=/; Max-Age=2592000; SameSite=Lax; HttpOnly"); self.send_header("Location", "/"); self.end_headers(); return False
            if not PUBLIC and self.path.split("?")[0] == "/":   # a plain page, so the host still sees a healthy server
                self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8"); self.send_header("Content-Length", str(len(NO_KEY))); self.end_headers(); self.wfile.write(NO_KEY); return False
        if PUBLIC: return True
        self._json(403, {"error": "forbidden"}); return False
    def _model(self, spec):
        backend, label = REG.resolve(spec, own=not self.trusted)
        if backend == "deepseek": budget.check()   # the server's key; a visitor's own key is not counted
        return backend, label
    def _json(self, code, obj):
        b = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def _body(self):
        n = int(self.headers.get("Content-Length", 0))
        if not 0 <= n <= MAX_BODY: raise ValueError("request too large")
        return json.loads(self.rfile.read(n) or b"{}")
    def do_GET(self):
        if not self._authed(): return
        path = self.path.split("?")[0]
        if path == "/api/config": return self._json(200, dict(examples=EXAMPLES, allow_custom=M.ALLOW_CUSTOM))
        if path == "/api/status": return self._json(200, dict(REG.status(own=not self.trusted), need_key=not self.trusted, hosts=M.HOSTS, budget=budget.status() if self.trusted else None))
        if path == "/api/modules":
            import registry; return self._json(200, registry.describe())
        if path == "/api/thread":
            uid = (self.path.split("uid=", 1) + [""])[1].split("&")[0]
            try:
                import thread as T, urllib.parse
                return self._json(200, T.thread(urllib.parse.unquote(uid)))
            except Exception as e: return self._json(404, {"error": str(e)[:200]})
        f = os.path.join(WEB, "index.html" if path == "/" else path.lstrip("/"))
        if not os.path.abspath(f).startswith(os.path.abspath(WEB)) or not os.path.isfile(f): return self._json(404, {"error": "not found"})
        b = open(f, "rb").read(); self.send_response(200); self.send_header("Content-Type", MIME.get(os.path.splitext(f)[1], "application/octet-stream"))
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_POST(self):
        if not self._authed(): return
        try: d = self._body()
        except Exception as e: return self._json(400, {"error": repr(e)})
        if self.path == "/api/models":      # list the models behind a custom endpoint
            try: return self._json(200, dict(models=M.probe(d)))
            except Exception as e: return self._json(200, dict(models=[], error=M.friendly(e)))
        if self.path == "/api/test":
            try:
                backend, label = self._model(d); return self._json(200, M.test(backend))
            except Exception as e: return self._json(200, dict(ok=False, error=M.friendly(e)))
        if self.path == "/api/title":       # sidebar name of a chat
            try:
                import title as TI
                backend, label = self._model(d.get("model") or {}); return self._json(200, dict(title=TI.title(backend, d["review"], d.get("lang") or "en")))
            except Exception as e: return self._json(200, dict(title="", error=M.friendly(e)))
        if self.path != "/api/run": return self._json(404, {"error": "not found"})
        try:
            review, draft = d["review"].strip(), (d.get("draft") or "")
            if not review: raise ValueError("empty review")
            backend, label = self._model(d.get("model") or {})
        except Exception as e: return self._json(400, {"error": M.friendly(e)})
        self.send_response(200); self.send_header("Content-Type", "application/x-ndjson"); self.send_header("Cache-Control", "no-store"); self.end_headers()
        try:
            for ev in P.stream(backend, label, review, draft, previous=(d.get("previous") or None)):
                self.wfile.write((json.dumps(ev, ensure_ascii=False) + "\n").encode()); self.wfile.flush()
        except BrokenPipeError: pass
        except Exception as e:
            try: self.wfile.write((json.dumps(dict(type="error", message=M.friendly(e))) + "\n").encode()); self.wfile.flush()
            except Exception: pass
            if PUBLIC: print("run failed:", type(e).__name__, flush=True)   # nothing a visitor sent goes to the log
            else: traceback.print_exc()

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--port", type=int, default=8501); ap.add_argument("--host", default="127.0.0.1"); a = ap.parse_args()
    print("serving", a.host, a.port, flush=True); ThreadingHTTPServer((a.host, a.port), H).serve_forever()
