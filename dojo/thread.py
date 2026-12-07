"""Full OpenReview thread behind one precedent: the reviewer's whole review and the discussion under it (author replies and the reviewer's follow-ups).
Reads forum.json from the folder RD_THREADS, or from the project's thread datasets with HF_TOKEN. Without either, the page links to OpenReview."""
import os, re, json, datetime
from functools import lru_cache

UID = re.compile(r"^([a-z-]+?)(\d{4}):([^:]+):([^:]+):(\d+)$")
SCORE_TEXT = ("confidence", "correctness", "technical_novelty_and_significance", "empirical_novelty_and_significance", "flag_for_ethics_review", "code_of_ethics", "soundness", "presentation", "contribution")
RATING_KEYS = ("rating", "recommendation", "overall_recommendation", "overall", "score")

def _repo(conf): return "xxxxxxk/rebuttal-" + ("neurips" if conf.startswith("neurips") else conf)

def _val(v): return v.get("value") if isinstance(v, dict) and "value" in v else v

def _text(v):
    v = _val(v)
    if isinstance(v, str): return v.strip()
    if isinstance(v, (list, tuple)): return ", ".join(str(x) for x in v)
    return "" if v is None else str(v)

def _label(k): return k.replace("_", " ").strip().capitalize()

def _day(ms): return datetime.datetime.fromtimestamp(ms / 1000, datetime.timezone.utc).strftime("%Y-%m-%d") if ms else ""

@lru_cache(maxsize=64)
def _forum(conf, year, paper):
    if not re.fullmatch(r"[A-Za-z0-9_-]+", paper): raise ValueError("bad uid")
    root = os.environ.get("RD_THREADS")   # a deployment mounts the datasets here, one folder per repository, and needs no token
    if root: p = os.path.join(root, _repo(conf).split("rebuttal-")[1], conf, year, paper, "forum.json")
    else:
        from huggingface_hub import hf_hub_download
        tok = os.environ.get("HF_READ_TOKEN") or os.environ.get("HF_TOKEN")
        p = hf_hub_download(_repo(conf), f"{conf}/{year}/{paper}/forum.json", repo_type="dataset", token=tok)
    return json.load(open(p, encoding="utf-8"))["notes"]

def _who(sigs):
    s = " ".join(sigs or [])
    if "Authors" in s: return "authors"
    if "Reviewer_" in s: return "reviewer"
    if "Area_Chair" in s or "Meta" in s: return "ac"
    return "other"

def thread(uid):
    m = UID.match(uid or "")
    if not m: raise ValueError("bad uid")
    conf, year, paper, reviewer, _ = m.groups()
    notes = _forum(conf, year, paper)
    by = {n["id"]: n for n in notes}
    rev = next((n for n in notes if any(s.split("/")[-1] in (reviewer, "Reviewer_" + reviewer) for s in (n.get("signatures") or [])) and n.get("replyto") == paper), None)
    if not rev: raise LookupError("review not found")
    c = rev.get("content") or {}
    fields, short, rating = [], [], ""
    for k, v in c.items():
        t = _text(v)
        if not t: continue
        if k.lower() in RATING_KEYS and not rating: rating = t
        if k.lower() in SCORE_TEXT: short.append([_label(k), t.split(":")[0]])
        elif len(t) > 90 or "\n" in t: fields.append([_label(k), t])
        else: short.append([_label(k), t])
    children = {}
    for n in notes: children.setdefault(n.get("replyto"), []).append(n)
    out, stack = [], list(children.get(rev["id"], []))
    while stack:
        n = stack.pop(); stack.extend(children.get(n["id"], []))
        c2 = n.get("content") or {}
        body = "\n\n".join(_text(v) for k, v in c2.items() if k in ("comment", "title", "reply", "response", "rebuttal") or (len(_text(v)) > 90)).strip()
        if body: out.append(dict(who=_who(n.get("signatures")), at=n.get("cdate") or 0, day=_day(n.get("cdate")), text=body))
    out.sort(key=lambda x: x["at"])
    for o in out: del o["at"]
    return dict(reviewer=reviewer, day=_day(rev.get("cdate")), rating=rating, review=fields, scores=short, discussion=out,
                url=f"https://openreview.net/forum?id={paper}&noteId={rev['id']}")
