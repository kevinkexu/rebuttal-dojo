"""Unified chat interface for the Rebuttal Dojo experiments.

Backends (name -> how it is reached):
  qwen4max   DashScope OpenAI-compatible endpoint (qwen-4-max-endpoint, qwen-4-max-key)
  gpt        gpt-6.2-sol, through a local wrapper in GPT_CALL_ROOT if there is one, else the OpenAI API (OPENAI_API_KEY)
  deepseek   DeepSeek through OpenRouter (OPENROUTER_OTHER_API_KEY)
  local:<m>  an OpenAI-compatible vLLM server, base url in env LOCAL_BASE_URL (default http://127.0.0.1:8000/v1), model name <m>
  conn:<id>  any OpenAI-compatible endpoint (OpenAI, OpenRouter, vLLM, SGLang, Ollama, LM Studio, ...) registered at run time with
             register_conn(base_url, api_key, model); the key lives in memory only and is never written to disk
Every call is cached by sha256(backend, model, messages, params) in <ROOT>/llm_cache/<backend>.jsonl so reruns are free.
"""
import io, os, re, json, time, hashlib, threading, urllib.request, urllib.error, random
from concurrent.futures import ThreadPoolExecutor

ROOT = os.environ.get("DOJO_ROOT") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "exp")
CACHE_DIR = os.path.join(ROOT, "llm_cache"); os.makedirs(CACHE_DIR, exist_ok=True)
ENV = os.environ.get("DOJO_ENV", os.path.expanduser("~/.dojo.env"))   # file with KEY=value lines (qwen-4-max-key, OPENROUTER_OTHER_API_KEY, ...)
_lock = threading.Lock()
_caches = {}

# Safety limits on input text, above the longest review (12,954 characters) and reply (53,635) of the test sets: nothing is cut there.
REPLY_MAX = 60000
REVIEW_MAX = 20000

def _envvals():
    d = {}
    if os.path.exists(ENV):
        for l in open(ENV, encoding="utf-8"):
            m = re.match(r"^(?:export\s+)?([A-Za-z0-9_\-]+)\s*[=:]\s*(.*)$", l.strip())
            if m: d[m.group(1)] = m.group(2).strip().strip('"').strip("'")
    return d

_E = None
def secret(name):
    global _E
    if os.environ.get(name): return os.environ[name]
    if _E is None: _E = _envvals()
    return _E[name]

_CONNS = {}
_SALT = os.urandom(16)   # the id of a connection depends on its key, so two visitors with the same model never share an entry
def normalize_base(u):
    """http://host:11434 -> http://host:11434/v1 ; anything that already ends in /v<digit> or has a longer path is kept."""
    u = (u or "").strip().rstrip("/")
    if not re.match(r"^https?://", u): raise ValueError("base url must start with http:// or https://")
    if re.match(r"^https?://[^/]+$", u): u += "/v1"
    return u

def register_conn(base_url, api_key, model, extra=None):
    base = normalize_base(base_url); extra = dict(extra or {})
    host = re.match(r"^https?://([^/:]+)", base).group(1)
    if "chat_template_kwargs" not in extra and (host in ("localhost", "::1") or host.endswith(".local") or re.match(r"^(127\.|10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.)", host)):
        extra["chat_template_kwargs"] = {"enable_thinking": False}   # local vLLM / SGLang serve thinking models; the demo has no use for the reasoning trace
    key = (api_key or "").strip() or "EMPTY"
    cid = "conn:" + hashlib.sha256(_SALT + json.dumps([base, model, extra, key], sort_keys=True).encode()).hexdigest()[:16]
    with _lock:
        _CONNS.pop(cid, None); _CONNS[cid] = dict(base=base, key=key, model=model, extra=extra)
        while len(_CONNS) > 2000: _CONNS.pop(next(iter(_CONNS)))   # oldest first
    return cid

def _cache(backend):
    with _lock:
        if backend not in _caches:
            c = {}; p = os.path.join(CACHE_DIR, backend.replace(":", "_").replace("/", "_") + ".jsonl")
            if os.path.exists(p):
                for l in open(p, encoding="utf-8"):
                    try: r = json.loads(l); c[r["k"]] = r
                    except Exception: pass
            _caches[backend] = (c, p)
        return _caches[backend]

def safe_backend(backend):
    """File-name safe form of a backend id (local:<org>/<model> contains ":" and "/")."""
    return re.sub(r"[^A-Za-z0-9._-]+", "_", backend)

def model_id(backend):
    """The actual model / endpoint behind a backend name; part of the cache key and of every prediction fingerprint."""
    if backend == "qwen4max": return "qwen4-max"
    if backend == "deepseek": return os.environ.get("DEEPSEEK_MODEL", "deepseek/deepseek-v4.1-flash")
    if backend.startswith("conn:"):
        c = _CONNS.get(backend); return (c["model"] + "@" + c["base"]) if c else backend
    if backend.startswith("local:"): return backend[6:] + "@" + os.environ.get("LOCAL_BASE_URL", "http://127.0.0.1:8000/v1")
    if backend == "gpt": return "gpt-6.2-sol(codex)"
    return backend

def _key(backend, messages, params):
    return hashlib.sha256(json.dumps([backend, model_id(backend), messages, params], sort_keys=True, ensure_ascii=False).encode()).hexdigest()

def _post(url, headers, body, timeout=900):
    r = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json", **headers})
    with urllib.request.urlopen(r, timeout=timeout) as resp:
        return json.loads(resp.read().decode())

_THINK = re.compile(r"<think>.*?</think>", re.S)
def _openai_like(base, key, model, messages, max_tokens, temperature, extra=None):
    body = dict(model=model, messages=messages, max_tokens=max_tokens, temperature=temperature, **(extra or {}))
    hd = {"Authorization": "Bearer " + key}
    try: d = _post(base + "/chat/completions", hd, body)
    except urllib.error.HTTPError as e:
        txt = e.read().decode(errors="replace")
        if e.code == 400 and ("max_completion_tokens" in txt or "temperature" in txt):
            # some hosted models take max_completion_tokens and only the default temperature: retry once in that dialect
            body.pop("max_tokens", None); body.pop("temperature", None); body["max_completion_tokens"] = max_tokens
            try: d = _post(base + "/chat/completions", hd, body)
            except urllib.error.HTTPError as e2: raise urllib.error.HTTPError(e2.url, e2.code, e2.msg, e2.headers, io.BytesIO(e2.read()))
        else: raise urllib.error.HTTPError(e.url, e.code, e.msg, e.headers, io.BytesIO(txt.encode()))
    ch = d["choices"][0]; m = ch["message"]
    text = _THINK.sub("", m.get("content") or "").strip()
    if not text and (m.get("reasoning_content") or m.get("reasoning")):
        raise RuntimeError("fatal HTTP 400 The model returned only reasoning text. Turn thinking off, for example with {\"chat_template_kwargs\": {\"enable_thinking\": false}} under Extra request fields.")
    return text, d.get("usage", {})

def _backend_call(backend, messages, max_tokens, temperature, think, sample=0):
    if backend.startswith("conn:"):
        c = _CONNS[backend]
        return _openai_like(c["base"], c["key"], c["model"], messages, max_tokens, temperature, extra=c["extra"])
    if backend == "qwen4max":
        base = secret("qwen-4-max-endpoint").rstrip("/")
        return _openai_like(base, secret("qwen-4-max-key"), "qwen4-max", messages, max_tokens, temperature,
                            extra={"enable_thinking": bool(think)})
    if backend == "deepseek":
        return _openai_like("https://openrouter.ai/api/v1", secret("OPENROUTER_OTHER_API_KEY"), os.environ.get("DEEPSEEK_MODEL", "deepseek/deepseek-v4.1-flash"),
                            messages, max_tokens, temperature, extra={"provider": {"sort": "price"}, "reasoning": {"enabled": bool(think)}})  # cheapest provider
    if backend.startswith("local:"):
        base = os.environ.get("LOCAL_BASE_URL", "http://127.0.0.1:8000/v1")
        return _openai_like(base, os.environ.get("LOCAL_API_KEY", "EMPTY"), backend[6:], messages, max_tokens, temperature,
                            extra={"chat_template_kwargs": {"enable_thinking": bool(think)}})
    if backend == "gpt":
        import sys
        wrapper = os.environ.get("GPT_CALL_ROOT") or os.path.expanduser("~/projects/codex-gpt-call")
        if not os.path.isdir(wrapper):
            return _openai_like("https://api.openai.com/v1", secret("OPENAI_API_KEY"), "gpt-6.2-sol", messages, max_tokens, temperature)
        sys.path.insert(0, wrapper)
        from gpt_call import chat
        # the wrapper has no temperature / max_tokens; repeated draws are made through `sample` (independent draws per sample id)
        return chat(messages, project="rebuttal-dojo", sample=sample), {}
    raise ValueError(backend)

def chat(backend, messages, max_tokens=800, temperature=0.0, think=False, sample=0, retries=6):
    params = dict(max_tokens=max_tokens, temperature=temperature, think=think, sample=sample)
    conn = backend.startswith("conn:")
    live = conn or os.environ.get("RD_NO_CACHE") == "1"   # user-supplied endpoints and shared deployments keep nothing on disk
    if conn: retries = min(retries, 2)    # a user's own endpoint fails fast
    if not live:
        k = _key(backend, messages, params)
        c, p = _cache(backend)
        if k in c: return c[k]["text"]
    paid = backend == "deepseek" and os.environ.get("RD_BUDGET_USD")
    if paid: import budget; budget.check()
    err = None
    for a in range(retries):
        try:
            text, usage = _backend_call(backend, messages, max_tokens, temperature, think, sample)
            if paid: budget.add(usage)
            if not (text or "").strip(): raise ValueError("empty completion")   # never cache an empty answer
            if live: return text
            rec = dict(k=k, text=text, usage=usage, t=time.time())
            with _lock:
                c[k] = rec
                with open(p, "a", encoding="utf-8") as f: f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            return text
        except urllib.error.HTTPError as e:
            body = e.read().decode(errors="replace")[:300]
            err = f"HTTP {e.code} {body}"
            if e.code in (400, 401, 403, 404): raise RuntimeError(f"{backend} fatal {err}")   # bad key, model name or request: retrying cannot help
            time.sleep(min(90, ((2 ** a) + random.random()) * (6 if e.code == 429 else 1)))
        except RuntimeError as e:
            if "fatal" in str(e): raise
            err = repr(e)[:300]; time.sleep(min(30, 2 ** a))
        except Exception as e:
            err = repr(e)[:300]; time.sleep(min(30, 2 ** a))
    raise RuntimeError(f"{backend} failed: {err}")

_errs = []

def chat_many(backend, jobs, workers=16, **kw):
    """jobs: list of messages lists (or (messages, sample)); returns list of text or None, keeps order."""
    def one(j):
        try:
            msgs, smp = j if isinstance(j, tuple) else (j, 0)
            return chat(backend, msgs, sample=smp, **kw)
        except Exception as e:
            _errs.append(repr(e)[:200]); return None
    with ThreadPoolExecutor(workers) as ex: return list(ex.map(one, jobs))

def parse_json(text):
    """First valid JSON object in the text (markdown fences and stray braces tolerated)."""
    if text is None: return None
    dec = json.JSONDecoder()
    for m in re.finditer(r"\{", text):
        try:
            d, _ = dec.raw_decode(text[m.start():])
            if isinstance(d, dict): return d
        except Exception: pass
    return None
