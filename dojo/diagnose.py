"""Draft-aware score outlook in three replaceable parts (the 'anti-sycophancy' design).

  O1 prior     what the review alone says: P(raise) from the Rubric-LR review-side dimensions only. Independent of the draft by construction.
  O2 check     per concern, one call each: the model lists what the reviewer asks for, copies the passage of the draft that answers each request,
               and marks the concern resolved / partial / unresolved. The design was chosen on DEV reviews (check_dev.py).
  O3 pairwise  the draft against reference replies (a courtesy-only reply, and a real reply that made a reviewer raise the score on a
               similar concern) judged in both orders. A courtesy-only draft lands near the courtesy baseline, not near 100%.

Sources of the ideas: per-concern resolved / unresolved checking (Paper2Rebuttal, DRPG decompose-and-judge), pairwise comparison within one review
instead of absolute scores (DRPG), failure modes that do not reward good words (Louis et al., arXiv 2606.22166), claims tied to quotes (REspEval).
Each part is registered in registry.py under the slot `outlook` as `diagnostic`; the parts are also plain functions here.
"""
import os, sys, re, json
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(__file__))
from llm import chat, parse_json, REPLY_MAX, REVIEW_MAX
from rubric import DIMS, LLM_SYS, REPLY_DIMS, logit, sig
import rubric
from quotes import found

STATUS = ("resolved", "partial", "unresolved")
DEFS = ("`resolved`: a specific answer, a new result or concrete evidence; pointing to specific material already in the paper counts. "
        "`partial`: answers only part of the concern, or makes a claim without evidence. "
        "`unresolved`: no answer, or only thanks, promises or restating. "
        "Politeness, length, confident tone and promises such as 'we will add' are not answers.")

BOILER = ("We sincerely thank the reviewer for the careful reading and for the constructive and valuable feedback. We have taken every comment seriously and will revise "
          "the paper accordingly. We appreciate the reviewer's time and effort and hope that our response addresses the concerns that were raised.")

CHECK_SYS = ("You are given one concern from a peer review and the authors' reply. First list what the reviewer asks for in this concern (one to three requests). "
             "For each request copy, word for word, the passage of the reply that answers it (an empty string if there is none) and say whether it is answered: yes, partly or no. "
             "Then decide for the concern as a whole. " + DEFS + " A concern whose main request is not answered is not `resolved`. "
             "Reply with JSON only: {\"asks\": [{\"ask\": \"...\", \"quote\": \"...\", \"answered\": \"yes\" or \"partly\" or \"no\"}], \"status\": \"resolved\" or \"partial\" or \"unresolved\"}.")
PAIR_SYS = ("You compare two replies, A and B, that authors wrote to the same peer review. Decide which one answers the reviewer's concerns better. "
            "Judge only by how specifically and verifiably each reply answers the concerns: direct answers, concrete numbers, new results. "
            "Do not reward politeness, promises such as 'we will add', length or confident tone. If neither reply really answers the concerns, say TIE. "
            "Reply with JSON only: {\"winner\": \"A\" or \"B\" or \"TIE\"}.")

MAXD = REPLY_MAX   # characters of a reply the checks read: all of it

def _norm(s): return re.sub(r"\s+", " ", s).strip().lower()

def prior(backend, review):
    """O1: P(raise) from the review-side dimensions only (the draft slot of the rating prompt is left empty)."""
    d = parse_json(chat(backend, [{"role": "system", "content": LLM_SYS}, {"role": "user", "content": f"=== Initial review ===\n{review[:REVIEW_MAX]}\n\n=== Authors' reply ===\n\n\nReturn the JSON now."}], max_tokens=200)) or {}
    if not all(isinstance(d.get(k), (int, float)) for k in DIMS): return None
    p = sig(logit([float(d[k]) for k in DIMS], set(DIMS) - REPLY_DIMS))
    band, rate = ("low", 0.41) if p < 0.662989 else ("mid", 0.64) if p < 0.767262 else ("high", 0.78)   # cuts: terciles of the 2025 DEV reviews (prior_tier.py); rates: share of the 1,400 reviewers of 2026 in each tier who raised
    return dict(p=p, band=band, rate=rate)

def check_one(backend, concern, draft, sample=0):
    u = f"=== Concern ===\n{concern}\n\n=== Authors' reply ===\n{draft[:MAXD]}"
    d = parse_json(chat(backend, [{"role": "system", "content": CHECK_SYS}, {"role": "user", "content": u}], max_tokens=900, sample=sample)) or {}
    st = d.get("status") if d.get("status") in STATUS else "unresolved"
    asks = [a for a in (d.get("asks") or []) if isinstance(a, dict)]
    quote = "" if st == "unresolved" else next((q for q in (str(a.get("quote") or "").strip() for a in asks) if found(q, draft, share=0.9)), "")
    return dict(status=st, quote=quote)

def check(backend, review, draft, concerns, sample=0):
    """O2: per-concern status with the passage of the draft it rests on. Empty draft needs no model call."""
    n = len(concerns)
    if not draft.strip() or not n: return [dict(concern=i, status="unresolved", quote="", flags=[]) for i in range(n)]
    with ThreadPoolExecutor(min(8, n)) as ex: res = list(ex.map(lambda c: check_one(backend, c["query"], draft, sample), concerns))
    return [dict(concern=i, flags=[], **r) for i, r in enumerate(res)]

def coverage(checks):
    return (sum(1.0 if c["status"] == "resolved" else 0.5 if c["status"] == "partial" else 0.0 for c in checks) / max(1, len(checks)))

def _pair_once(backend, review, concerns, x, y, sample=0):
    u = ("=== Reviewer's concerns ===\n" + "\n".join(f"{i+1}. {c['query']}" for i, c in enumerate(concerns)) +
         f"\n\n=== Reply A ===\n{x[:MAXD]}\n\n=== Reply B ===\n{y[:MAXD]}\n\nReturn the JSON now.")
    w = (parse_json(chat(backend, [{"role": "system", "content": PAIR_SYS}, {"role": "user", "content": u}], max_tokens=40, sample=sample)) or {}).get("winner")
    return w if w in ("A", "B", "TIE") else "TIE"

def pairwise(backend, review, concerns, draft, ref, sample=0):
    """O3: share of both-order comparisons the draft wins against one reference reply (tie = half). Empty draft loses by construction."""
    if not draft.strip(): return 0.0
    a = _pair_once(backend, review, concerns, draft, ref, sample); b = _pair_once(backend, review, concerns, ref, draft, sample)
    s = lambda w, me: 1.0 if w == me else 0.5 if w == "TIE" else 0.0
    return (s(a, "A") + s(b, "B")) / 2

def references(precs):
    """Reference replies for O3: a courtesy-only reply, and the real reply of the best precedent where the reviewer raised the score."""
    refs = {"courtesy": BOILER}
    for ps in precs or []:
        for p in ps:
            if p.get("score_change") == "raised" and len(p.get("response") or "") > 80: refs["raised_precedent"] = p["response"]; return refs
    return refs

def diagnostic(backend, review, draft, concerns, precs=None, previous=None):
    """What the page shows. Two comparisons only: against a courtesy-only reply (is there anything of substance), and, on a revision,
    against the authors' previous draft. The precedent reply of references() is kept for the evaluation but not shown: it answers
    another paper, so almost any on-topic draft beats it."""
    ch = check(backend, review, draft, concerns)
    pw = {"courtesy": pairwise(backend, review, concerns, draft, BOILER)}
    if previous and previous.strip() and previous.strip() != draft.strip(): pw["previous"] = pairwise(backend, review, concerns, draft, previous)
    return dict(prior=prior(backend, review), checks=ch, coverage=coverage(ch), concerns=[c["query"] for c in concerns], pairwise=pw)
