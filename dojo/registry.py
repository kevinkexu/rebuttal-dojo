"""Module registry for the demo pipeline.

The pipeline is a fixed chain of seven slots. Every slot has one or more implementations registered under a name, and a configuration
chooses the implementation, its parameters and, optionally, its own LLM backend. Swapping a model or a method is a change to the
configuration, not to the pipeline code.

  analyst     review text            -> concerns [{span, type, query}]
  retriever   one concern query      -> (precedent units, latency in ms)
  selector    precedents of all concerns -> the short list shown to the panel and the chair
  panel       review, draft, short list  -> {persona: {prob, reaction}} (and the raw texts the chair reads)
  area_chair  panel output            -> {prob, verdict}
  coach       review, draft, concerns, precedents[, check marks] -> gaps [{gap, refs}]   (never writes reply text)
  outlook     review, draft           -> score estimate dict or None

Configuration: DEFAULT below, overridden by the JSON file named in RD_PIPELINE (or an inline JSON string in RD_PIPELINE), for example
  {"retriever": {"method": "bm25", "k": 8}, "panel": {"backend": "deepseek"}, "outlook": {"impl": "none"}}
Keys other than "impl" and "backend" are passed to the implementation as keyword arguments. "backend" replaces the model the user picked in the page for that slot only.
"""
import os, json

SLOTS = ["analyst", "retriever", "selector", "panel", "area_chair", "coach", "outlook"]
DEFAULT = {
    "analyst": {"impl": "llm_split"},
    "retriever": {"impl": "server", "method": "hybrid_rerank", "k": 5},
    "selector": {"impl": "round_robin"},
    "panel": {"impl": "personas"},
    "area_chair": {"impl": "llm_chair"},
    "coach": {"impl": "llm_gaps"},
    "outlook": {"impl": "diagnostic"},
}
_REG = {s: {} for s in SLOTS}

def register(slot, name, doc=""):
    def deco(fn):
        _REG[slot][name] = (fn, doc or (fn.__doc__ or "").strip().split("\n")[0])
        return fn
    return deco

def config(override=None):
    cfg = {s: dict(v) for s, v in DEFAULT.items()}
    raw = os.environ.get("RD_PIPELINE", "").strip()
    user = {}
    if raw:
        user = json.loads(raw) if raw.startswith("{") else json.load(open(raw, encoding="utf-8"))
    for src in (user, override or {}):
        for s, v in src.items():
            if s in cfg: cfg[s].update(v)
    for s in SLOTS:
        if cfg[s]["impl"] not in _REG[s]: raise ValueError(f"unknown {s} implementation {cfg[s]['impl']!r}; available: {', '.join(_REG[s])}")
    return cfg

def get(slot, cfg):
    """(function, params, backend override or None) for one slot."""
    c = dict(cfg[slot]); fn = _REG[slot][c.pop("impl")][0]; bk = c.pop("backend", None)
    return fn, c, bk

def describe(cfg=None):
    cfg = cfg or config()
    return {s: dict(active=cfg[s], available={n: d for n, (_, d) in _REG[s].items()}) for s in SLOTS}
