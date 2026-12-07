"""Hard spending limit for a shared deployment.

RD_BUDGET_USD=5 and RD_SPEND_FILE=<a file on persistent storage>: every paid call adds the cost OpenRouter reports to the file,
and no call is made once the total reaches the limit. The count belongs to this deployment alone (the key may be used elsewhere)
and survives restarts. Fails closed: if the file cannot be read or written, nothing runs."""
import os, json, threading

CAP = float(os.environ.get("RD_BUDGET_USD") or 0)   # 0 = no limit (local use)
FILE = os.environ.get("RD_SPEND_FILE", "")
USED_UP = "This demo has used up its budget."
BROKEN = "The spending record is not available, so the demo is paused."
_lock = threading.Lock()
_state = dict(spent=0.0, calls=0, ok=True)

def _save():
    with open(FILE, "w", encoding="utf-8") as f: json.dump(dict(spent=_state["spent"], calls=_state["calls"]), f)

if CAP:
    try:
        os.makedirs(os.path.dirname(FILE), exist_ok=True)
        if os.path.exists(FILE):
            d = json.load(open(FILE, encoding="utf-8")); _state.update(spent=float(d["spent"]), calls=int(d["calls"]))
        _save()
    except Exception as e:
        _state["ok"] = False; print("budget:", repr(e)[:200], flush=True)

def check():
    if not CAP: return
    if not _state["ok"]: raise RuntimeError(BROKEN)
    if _state["spent"] >= CAP: raise RuntimeError(USED_UP)

def add(usage):
    if not CAP: return
    c = (usage or {}).get("cost")
    if c is None:   # no price in the answer: count generously
        c = (usage or {}).get("prompt_tokens", 4000) * 0.5e-6 + (usage or {}).get("completion_tokens", 1000) * 2e-6
    with _lock:
        _state["spent"] += float(c); _state["calls"] += 1
        try: _save()
        except Exception as e: _state["ok"] = False; print("budget:", repr(e)[:200], flush=True)

def status():
    return dict(cap=CAP, spent=round(_state["spent"], 4), calls=_state["calls"], ok=_state["ok"]) if CAP else None
