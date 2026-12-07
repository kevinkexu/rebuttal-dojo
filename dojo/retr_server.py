"""Small HTTP service around the precedent retriever, so the demo UI (light, CPU only) can run anywhere and the GPU part stays on one box.
Run on the GPU machine:  DOJO_ROOT=<dir with data/ and emb_units_bge-m3.npy> python retr_server.py --port 8765
POST /search  {"query": str, "method": "hybrid_rerank", "k": 5, "exclude_papers": [ids]}  ->  {"results": [unit, ...], "latency_ms": float}
"""
import os, sys, json, argparse, time, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
from retrieve import Retriever, load_jsonl, DATA

LOCK = threading.Lock()
KEEP = ["uid", "paper", "conf", "year", "title", "reviewer", "type", "concern", "response", "strategies", "score_change", "outcome"]

def make_handler(R, units):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def _send(self, code, obj):
            b = json.dumps(obj, ensure_ascii=False).encode()
            self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
        def do_GET(self):
            self._send(200, {"ok": True, "units": len(units)})
        def do_POST(self):
            try:
                d = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                q, m, k = d["query"], d.get("method", "hybrid_rerank"), int(d.get("k", 5))
                excl = set(d.get("exclude_papers", []))
                mask = ~np.isin(R.paper, list(excl)) if excl else np.ones(len(units), bool)
                t0 = time.time()
                with LOCK:
                    idx, sc = R.run(q, m, mask, np.random.default_rng(0))
                seen, out = set(), []
                for j, s in zip(idx, sc):   # one precedent per (paper, reviewer)
                    u = units[j]; key = (u["paper"], u["reviewer"])
                    if key in seen: continue
                    seen.add(key); out.append(dict({f: u.get(f) for f in KEEP}, score=float(s)))
                    if len(out) == k: break
                self._send(200, {"results": out, "latency_ms": (time.time() - t0) * 1000})
            except Exception as e:
                self._send(500, {"error": repr(e)})
    return H

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--port", type=int, default=8765); ap.add_argument("--host", default="127.0.0.1")
    a = ap.parse_args()
    units = load_jsonl(os.path.join(DATA, "index_units.jsonl"))
    R = Retriever(units, device=os.environ.get("RD_DEVICE", "cuda")); R.units = units
    R.run("warm up the retriever with a short concern about missing baselines", "hybrid_rerank", np.ones(len(units), bool), np.random.default_rng(0))
    print("RETR_SERVER_READY", a.host, a.port, flush=True)
    ThreadingHTTPServer((a.host, a.port), make_handler(R, units)).serve_forever()

if __name__ == "__main__":
    main()
