"""Which model sits behind the demo.  Everything goes through the OpenAI chat-completions format, so one base URL plus one key
reaches hosted APIs (OpenAI, OpenRouter, DashScope, DeepSeek ...) and local servers (vLLM, SGLang, Ollama, LM Studio ...).

Three ways to choose a model, in the order the page shows them:
  1. Server endpoint   env RD_BASE_URL (+ RD_API_KEY): the operator points the demo at one endpoint; its /models list fills the picker.
  2. Presets           presets.json (path in RD_PRESETS), a list of {name, group, base_url, api_key_env, model, extra} entries.
  3. Custom            base URL, key and model typed into the page; kept in the browser, sent per request, never stored or cached by the server.

On a public deployment (RD_PUBLIC=1) a visitor runs on their own key (`own=True`): a preset is then reached through its "visitor"
entry with the key sent along, and the server's keys are never used. RD_CUSTOM_HOSTS limits custom endpoints to a list of hosts.
"""
import os, json, time, urllib.request, urllib.error, urllib.parse
from concurrent.futures import ThreadPoolExecutor
from llm import register_conn, normalize_base, chat

PRESETS_FILE = os.environ.get("RD_PRESETS", os.path.join(os.path.dirname(__file__), "presets.json"))
ALLOW_CUSTOM = os.environ.get("RD_ALLOW_CUSTOM", "1") != "0"
HOSTS = [h.strip().lower() for h in os.environ.get("RD_CUSTOM_HOSTS", "").split(",") if h.strip()]
NEED_KEY = "Add your API key to run."

def check_host(url):
    """With RD_CUSTOM_HOSTS set, only https://<listed host>/... is reached: no other names, ports, user parts or query strings."""
    if not HOSTS: return
    u = urllib.parse.urlsplit((url or "").strip())
    if u.scheme != "https" or u.netloc.lower() not in HOSTS or u.query or u.fragment:
        raise ValueError("This demo connects only to " + ", ".join(HOSTS) + ".")

def _load():
    if os.path.exists(PRESETS_FILE): return json.load(open(PRESETS_FILE, encoding="utf-8"))
    return [dict(name="DeepSeek-V4.1-Flash", group="API", backend="deepseek")]

def http_models(base, key="", timeout=4):
    """GET <base>/models of any OpenAI-compatible server; returns sorted model ids."""
    r = urllib.request.Request(normalize_base(base) + "/models", headers={"Authorization": "Bearer " + (key or "EMPTY")})
    with urllib.request.urlopen(r, timeout=timeout) as resp: d = json.loads(resp.read().decode())
    items = d.get("data", d if isinstance(d, list) else d.get("models", []))
    return sorted({(m.get("id") or m.get("name") or m.get("model")) if isinstance(m, dict) else str(m) for m in items} - {None})

class Registry:
    def __init__(self):
        self.items = {}      # name -> dict(group, backend, label, probe=(base, key) or None)
        for p in _load():
            if p.get("backend"): b = p["backend"]; probe = None
            else:
                key = os.environ.get(p.get("api_key_env", ""), "") if p.get("api_key_env") else p.get("api_key", "")
                b = register_conn(p["base_url"], key, p["model"], p.get("extra")); probe = (p["base_url"], key)
            self.items[p["name"]] = dict(name=p["name"], group=p.get("group", "API"), backend=b, probe=probe, note=p.get("note", ""), visitor=p.get("visitor"))
        self.server = os.environ.get("RD_BASE_URL")
        self.server_key = os.environ.get("RD_API_KEY", "")

    def status(self, own=False):
        """Presets with a live/not-live flag (local servers are probed with a short timeout), plus the server endpoint's model list."""
        if own:
            return dict(presets=[dict(name=i["name"], group=i["group"], up=True, note="") for i in self.items.values() if i["visitor"]], server=None, allow_custom=ALLOW_CUSTOM)
        def one(it):
            up = True
            if it["probe"]:
                try: http_models(*it["probe"], timeout=1.5)
                except Exception: up = False
            return dict(name=it["name"], group=it["group"], up=up, note=it["note"])
        with ThreadPoolExecutor(8) as ex: out = list(ex.map(one, self.items.values()))
        srv = None
        if self.server:
            try: srv = dict(base=self.server, models=http_models(self.server, self.server_key, 3), up=True)
            except Exception as e: srv = dict(base=self.server, models=[], up=False)
        return dict(presets=out, server=srv, allow_custom=ALLOW_CUSTOM)

    def resolve(self, spec, own=False):
        """spec from the page -> (llm backend id, label shown in the header). own=True: only the visitor's key may be used."""
        if spec.get("preset"):
            if spec["preset"] not in self.items: raise ValueError("unknown preset")
            it = self.items[spec["preset"]]
            if not own: return it["backend"], it["name"]
            v, key = it["visitor"], str(spec.get("api_key") or "").strip()
            if not v: raise ValueError("unknown preset")
            if not key: raise ValueError(NEED_KEY)
            return register_conn(v["base_url"], key, v["model"], v.get("extra")), it["name"]
        if spec.get("server_model"):
            if own or not self.server: raise ValueError("no server endpoint is configured")
            return register_conn(self.server, self.server_key, spec["server_model"], None), spec["server_model"]
        c = spec.get("conn") or {}
        if not ALLOW_CUSTOM: raise ValueError("custom endpoints are disabled on this server")
        if not c.get("base_url") or not c.get("model"): raise ValueError("base URL and model are required")
        check_host(c["base_url"])
        if own and not str(c.get("api_key") or "").strip(): raise ValueError(NEED_KEY)
        extra = c.get("extra") or None
        if isinstance(extra, str) and extra.strip():
            extra = json.loads(extra)
            if not isinstance(extra, dict): raise ValueError("extra request fields must be a JSON object")
        elif isinstance(extra, str): extra = None
        return register_conn(c["base_url"], c.get("api_key", ""), c["model"], extra), c["model"]

def probe(spec_conn):
    """List models (when the server offers /models)."""
    if not ALLOW_CUSTOM: raise ValueError("custom endpoints are disabled on this server")
    check_host(spec_conn["base_url"])
    return http_models(spec_conn["base_url"], spec_conn.get("api_key", ""), 6)

def test(backend):
    t = time.time(); out = chat(backend, [{"role": "user", "content": "Reply with the single word OK."}], max_tokens=24)
    return dict(ok=True, ms=int((time.time() - t) * 1000), reply=out[:40])

def friendly(e):
    import re
    s = str(e); m = re.search(r"HTTP(?: Error)? (\d{3})", s); code = m.group(1) if m else ""
    if code in ("401", "403"): return "The endpoint rejected the key (" + code + "). Check the API key."
    if code == "404": return "The endpoint answered 404. Check the base URL (it usually ends in /v1) and the model name."
    if code == "400": return "The endpoint rejected the request (400): " + s.split(code, 1)[1][:160].strip(" :")
    if code == "429": return "The endpoint is rate limiting (429). Try again in a moment."
    if re.search(r"refused|not known|timed out|URLError|unreachable", s): return "Cannot reach the endpoint. Check the base URL and that the server is running."
    return s[:200]
