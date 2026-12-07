"""Demo pipeline: Concern Analyst -> Precedent Retriever (HTTP service) -> Reviewer Panel -> Area Chair -> Response Coach.
Same prompts and retrieval as the evaluated system (agents.py, retrieve.py); the Coach only lists gaps and never writes reply text.
"""
import os, sys, json, re, urllib.request
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(__file__))
from llm import chat, parse_json, REPLY_MAX, REVIEW_MAX
import rubric
import registry as R
from agents import reviewer_messages, ac_messages, prob, PERSONAS, prec_summary

TYPES = ["weak_or_unfair_baselines", "missing_baselines", "small_or_insignificant_gain", "missing_ablation", "insufficient_experiments_or_scale",
         "limited_benchmarks_or_generalization", "novelty_incremental", "theory_rigor_or_strong_assumptions", "narrow_scope_or_applicability",
         "efficiency_or_cost", "reproducibility_or_missing_details", "evaluation_protocol_or_metric", "data_contamination_or_leakage",
         "statistical_significance_or_variance", "llm_judge_or_human_eval_reliability", "missing_related_work", "clarity_or_writing",
         "unclear_motivation", "limitations_or_ethics", "other"]
LABEL = {"weak_or_unfair_baselines": "Weak baselines", "missing_baselines": "Missing baselines", "small_or_insignificant_gain": "Small gain",
         "missing_ablation": "Missing ablation", "insufficient_experiments_or_scale": "Limited experiments", "limited_benchmarks_or_generalization": "Generalization",
         "novelty_incremental": "Novelty", "theory_rigor_or_strong_assumptions": "Theory", "narrow_scope_or_applicability": "Narrow scope", "efficiency_or_cost": "Efficiency",
         "reproducibility_or_missing_details": "Reproducibility", "evaluation_protocol_or_metric": "Evaluation", "data_contamination_or_leakage": "Contamination",
         "statistical_significance_or_variance": "Significance", "llm_judge_or_human_eval_reliability": "Judge reliability", "missing_related_work": "Related work",
         "clarity_or_writing": "Clarity", "unclear_motivation": "Motivation", "limitations_or_ethics": "Limitations", "other": "Other"}
FAMILY = {"weak_or_unfair_baselines": 0, "missing_baselines": 0, "missing_ablation": 1, "insufficient_experiments_or_scale": 1,
          "small_or_insignificant_gain": 2, "statistical_significance_or_variance": 2, "novelty_incremental": 3, "missing_related_work": 3,
          "clarity_or_writing": 4, "unclear_motivation": 4, "theory_rigor_or_strong_assumptions": 5, "data_contamination_or_leakage": 5,
          "limited_benchmarks_or_generalization": 6, "evaluation_protocol_or_metric": 6, "llm_judge_or_human_eval_reliability": 6,
          "efficiency_or_cost": 7, "reproducibility_or_missing_details": 7, "limitations_or_ethics": 7, "narrow_scope_or_applicability": 7, "other": 7}

RETR_URL = os.environ.get("RD_RETR_URL", "http://127.0.0.1:8765")

MAX_CONCERNS = int(os.environ.get("RD_MAX_CONCERNS", "12"))
PARSE_SYS = ("You read a peer review of an ML paper and list every distinct criticism the reviewer raises, in the order they appear in the review. "
             "Include weaknesses, questions that point at a missing piece, and requests for more evidence; leave out praise and neutral summary. "
             "The number of concerns is whatever the review contains: a review with one complaint gives one concern, a long review can give ten or more. "
             "Never pad the list and never merge two different issues into one concern (for example, missing implementation details and unclear licensing are two concerns), "
             "but a reason or consequence the reviewer gives for a criticism belongs to that same criticism, and several small presentation remarks (notation, unclear tables, wording) form one clarity concern. "
             "For each concern give: `span` = the shortest exact quote copied from the review that states it (verbatim, one or two sentences), "
             "`type` = exactly one of: " + ", ".join(TYPES) + ", and `query` = the concern restated in one self-contained sentence. "
             "Reply with JSON only: {\"concerns\": [{\"span\": \"...\", \"type\": \"...\", \"query\": \"...\"}]}.")

COACH_SYS = ("You are the Response Coach for authors preparing a rebuttal. You do NOT write any reply text. You compare the authors' draft reply with the reviewer's concerns "
             "and with how similar concerns were handled in past accepted papers (numbered precedents, with what happened to the reviewer's score). "
             "List up to 3 gaps (up to 5 when the review has more than four concerns): places where the draft does not yet address a concern, or addresses it in a way that precedents suggest rarely works. "
             "Each gap is one short sentence that says what is missing or weak, not how to word it, and cites the precedents it is based on. "
             "If no draft is given, list what a reply should cover. Reply with JSON only: "
             "{\"gaps\": [{\"concern\": <1-based concern number>, \"gap\": \"<one sentence>\", \"precedents\": [<precedent numbers within that concern>]}]}.")

# With a draft, the coach only works on the concerns that the draft check did not mark as answered, so the two never contradict each other.
COACH_OPEN_SYS = ("You are the Response Coach for authors preparing a rebuttal. You do NOT write any reply text. A check found that the authors' draft does not yet fully answer "
                  "the concerns below. For each of them, at most 5 and the most important first, say in one short sentence what the draft still lacks, not how to word it, and cite the precedents "
                  "it is based on (numbered precedents show how similar concerns were handled in past accepted papers, with what happened to the reviewer's score). Reply with JSON only: "
                  "{\"gaps\": [{\"concern\": <the concern number as given>, \"gap\": \"<one sentence>\", \"precedents\": [<precedent numbers within that concern>]}]}.")

def retrieve(query, k=5, method="hybrid_rerank", url=None):
    body = json.dumps(dict(query=query, method=method, k=k)).encode()
    r = urllib.request.Request((url or RETR_URL) + "/search", data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=120) as resp:
        d = json.loads(resp.read().decode())
    if "error" in d: raise RuntimeError(d["error"])
    return d["results"], d.get("latency_ms", 0.0)

def parse_concerns(backend, review):
    out = parse_json(chat(backend, [{"role": "system", "content": PARSE_SYS}, {"role": "user", "content": review[:12000]}], max_tokens=3000))
    cs = []; seen = set()
    for c in (out or {}).get("concerns", [])[:MAX_CONCERNS]:
        t = c.get("type") if c.get("type") in TYPES else "other"
        q = (c.get("query") or c.get("span") or "").strip()
        if q and q.lower() not in seen: seen.add(q.lower()); cs.append(dict(span=(c.get("span") or "").strip(), type=t, query=q))
    if not cs: cs = [dict(span="", type="other", query=review[:600])]
    return cs

def locate(review, concerns):
    """Non-overlapping (start, end, concern index) spans for highlighting; spans the model quoted loosely are matched case-insensitively."""
    spans = []
    low = review.lower()
    for i, c in enumerate(concerns):
        s = c["span"]
        if not s: continue
        j = review.find(s)
        if j < 0: j = low.find(s.lower())
        if j < 0: continue
        spans.append((j, j + len(s), i))
    spans.sort(); out = []; last = 0
    for a, b, i in spans:
        if a >= last: out.append((a, b, i)); last = b
    return out

def coach(backend, review, draft, concerns, precs, status=None):
    """status: the draft check's mark per concern (resolved / partial / unresolved), or None when there is no draft or no check."""
    todo = None if status is None else {i for i, s in enumerate(status) if s != "resolved"}
    if todo is not None and not todo: return []
    u = "=== Reviewer's review ===\n" + review[:REVIEW_MAX] + "\n\n=== Authors' draft reply ===\n" + (draft.strip()[:REPLY_MAX] or "(no draft yet)") + "\n"
    for i, (c, ps) in enumerate(zip(concerns, precs), 1):
        if todo is not None and i - 1 not in todo: continue
        mark = "" if todo is None else " (not answered yet)" if status[i - 1] == "unresolved" else " (answered only in part)"
        u += f"\n=== Concern {i} [{LABEL[c['type']]}]{mark}: {c['query']} ===\n"
        for j, p in enumerate(ps, 1):
            sc = {"raised": "reviewer raised the score", "unchanged": "reviewer kept the score", "lowered": "reviewer lowered the score"}.get(p.get("score_change"), "score change unknown")
            u += f"Precedent {j} ({p['conf'].upper()} {p['year']}; {sc}): reply = {p['response'][:260]} | strategies: {', '.join(p['strategies'])}\n"
    u += "\nReturn the JSON now."
    d = parse_json(chat(backend, [{"role": "system", "content": COACH_SYS if todo is None else COACH_OPEN_SYS}, {"role": "user", "content": u}], max_tokens=900)) or {}
    gaps = []
    for g in d.get("gaps", [])[:5]:
        ci = -1
        try:
            ci = int(g.get("concern", 0)) - 1
            refs = [(ci, int(x) - 1) for x in g.get("precedents", [])[:2] if 0 <= ci < len(precs) and 0 <= int(x) - 1 < len(precs[ci])]
        except Exception: refs = []
        gaps.append(dict(gap=str(g.get("gap", "")).strip(), refs=refs, concern=ci if 0 <= ci < len(concerns) else -1))
    return [g for g in gaps if g["gap"] and (todo is None or g["concern"] in todo)]

def run(backend, label, review, draft, k=5, log=lambda s: None):
    """Returns a dict with concerns, precs (per concern), panel, ac, gaps, timings."""
    import time
    t0 = time.time(); tm = {}
    log("Parsing concerns"); concerns = parse_concerns(backend, review); tm["parse"] = time.time() - t0
    log("Retrieving precedents"); t1 = time.time()
    with ThreadPoolExecutor(min(len(concerns), 6)) as ex: res = list(ex.map(lambda c: retrieve(c["query"], k), concerns))
    precs = [r[0] for r in res]; tm["retrieve"] = time.time() - t1
    flat, seen = [], set()   # panel sees the top precedents of each concern, without repeats
    for ps in precs:
        for p in ps[:2]:
            if p["uid"] not in seen: seen.add(p["uid"]); flat.append(p)
    flat = flat[:6]
    row = dict(review_text=review, author_response=draft.strip())
    setting = "B" if draft.strip() else "A"
    log("Simulating reviewer panel"); t2 = time.time()
    def one(p): return chat(backend, reviewer_messages(row, setting, flat, True, persona=p), max_tokens=300)
    def coach_job(): return coach(backend, review, draft, concerns, precs)
    with ThreadPoolExecutor(4) as ex:
        fc = ex.submit(coach_job); texts = list(ex.map(one, PERSONAS))
        panel = {}
        for p, tx in zip(PERSONAS, texts):
            d = parse_json(tx) or {}
            panel[p] = dict(prob=prob(tx), reaction=str(d.get("reaction", "")).strip())
        ok = all(v["prob"] is not None for v in panel.values())
        ac_text = chat(backend, ac_messages(row, dict(zip(PERSONAS, texts)), flat, True), max_tokens=400) if ok and setting == "B" else None
        gaps = fc.result()
    tm["panel_ac_coach"] = time.time() - t2
    ac = parse_json(ac_text) if ac_text else None
    if ac and ac.get("prob_raised") is not None: ac_prob = min(100.0, max(0.0, float(ac["prob_raised"]))) / 100
    else: ac_prob = (sum(v["prob"] for v in panel.values()) / 3) if ok else None
    tm["total"] = time.time() - t0
    return dict(concerns=concerns, precs=precs, panel=panel, ac=dict(prob=ac_prob, verdict=(ac or {}).get("verdict", "")), gaps=gaps, timings=tm, backend=label)


def _log_run(label, review, draft, concerns, cfg=None):
    """Keeps every web run (review, draft, parsed concerns, module configuration) next to the LLM cache, so a parse that looks off can be examined afterwards."""
    if os.environ.get("RD_LOG_RUNS") == "0": return
    try:
        import time
        root = os.environ.get("DOJO_ROOT") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "exp")
        os.makedirs(root, exist_ok=True)
        with open(os.path.join(root, "web_runs.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(dict(t=time.time(), model=label, review=review, draft=draft, concerns=concerns, pipeline=cfg), ensure_ascii=False) + "\n")
    except Exception: pass


# ---- default implementations of the seven slots (see registry.py for the contract of each) ----

@R.register("analyst", "llm_split", "One LLM call splits the review into concerns with a verbatim span, a type and a self-contained query.")
def _analyst_llm_split(backend, review, **p): return parse_concerns(backend, review)

@R.register("analyst", "whole_review", "No parsing: the whole review (first 600 characters) is one query. A baseline for the analyst.")
def _analyst_whole(backend, review, **p): return [dict(span="", type="other", query=review[:600])]

@R.register("retriever", "server", "HTTP retrieval service over the precedent library; params: method (random, bm25, dense, hybrid, hybrid_rerank), k, url.")
def _retriever_server(query, method="hybrid_rerank", k=5, url=None, **p): return retrieve(query, k, method, url)

@R.register("selector", "round_robin", "Best precedent of every concern first, then the second best, without repeats, at most max(6, min(10, n_concerns + 3)).")
def _selector_rr(precs, concerns, **p):
    flat, seen = [], set()
    for rank in (0, 1):
        for ps in precs:
            if rank < len(ps) and ps[rank]["uid"] not in seen: seen.add(ps[rank]["uid"]); flat.append(ps[rank])
    return flat[:max(6, min(10, len(concerns) + 3))]

@R.register("panel", "personas", "Three role-played reviewers (skeptic, pragmatist, big-picture), one LLM call each, shown the selected precedents.")
def _panel_personas(backend, row, setting, flat, personas=None, **p):
    names = list(personas or PERSONAS)
    with ThreadPoolExecutor(len(names)) as ex:
        texts = list(ex.map(lambda q: chat(backend, reviewer_messages(row, setting, flat, True, persona=q), max_tokens=300), names))
    panel = {}
    for q, tx in zip(names, texts):
        d = parse_json(tx) or {}
        panel[q] = dict(prob=prob(tx), reaction=str(d.get("reaction", "")).strip())
    return dict(panel=panel, texts=dict(zip(names, texts)))

@R.register("area_chair", "llm_chair", "One LLM call reads the panel and the precedents and gives a probability and a verdict; without a draft, the mean of the panel.")
def _chair_llm(backend, row, setting, flat, pan, **p):
    panel, texts = pan["panel"], pan["texts"]
    ok = bool(panel) and all(v["prob"] is not None for v in panel.values())
    ac_text = chat(backend, ac_messages(row, texts, flat, True), max_tokens=400) if ok and setting == "B" else None
    ac = parse_json(ac_text) if ac_text else None
    if ac and ac.get("prob_raised") is not None: pr = min(100.0, max(0.0, float(ac["prob_raised"]))) / 100
    else: pr = (sum(v["prob"] for v in panel.values()) / len(panel)) if ok else None
    return dict(prob=pr, verdict=(ac or {}).get("verdict", ""))

@R.register("coach", "llm_gaps", "One LLM call lists what the draft leaves open, with the precedents that closed it. Never writes reply text.")
def _coach_gaps(backend, review, draft, concerns, precs, status=None, **p): return coach(backend, review, draft, concerns, precs, status)

@R.register("outlook", "rubric_lr", "An LLM rates ten dimensions of review and draft, a logistic regression trained on 2025 papers maps them to P(raise). Only with a draft.")
def _outlook_rubric(backend, review, draft, concerns=None, precs=None, **p): return rubric.score(backend, review, draft)

@R.register("outlook", "none", "No score outlook.")
def _outlook_none(backend, review, draft, concerns=None, precs=None, **p): return None

@R.register("outlook", "diagnostic", "Three parts instead of one number: prior from the review alone, per-concern check of the draft with quotes, pairwise comparison of the draft with reference replies (diagnose.py).")
def _outlook_diag(backend, review, draft, concerns=None, precs=None, previous=None, **p):
    import diagnose; return diagnose.diagnostic(backend, review, draft, concerns or [], precs or [], previous)


def stream(backend, label, review, draft, k=None, cfg=None, previous=None):
    """The pipeline as a chain of replaceable modules (registry.py); yields one event per stage so the web UI can fill in progressively."""
    import time
    cfg = cfg or R.config()
    if k is not None: cfg["retriever"]["k"] = k
    if previous: cfg["outlook"]["previous"] = previous
    def mod(slot):
        fn, p, bk = R.get(slot, cfg); b = bk or backend
        return (lambda *a: fn(b, *a, **p)) if slot not in ("retriever", "selector") else (lambda *a: fn(*a, **p))
    t0 = time.time(); tm = {}
    yield dict(type="start", model=label, has_draft=bool(draft.strip()), pipeline={s: cfg[s]["impl"] for s in R.SLOTS})
    concerns = mod("analyst")(review); tm["parse"] = time.time() - t0
    spans = locate(review, concerns)
    _log_run(label, review, draft, concerns, cfg)
    yield dict(type="concerns", concerns=[dict(c, label=LABEL[c["type"]], family=FAMILY.get(c["type"], 7)) for c in concerns], spans=[list(s) for s in spans])
    t1 = time.time(); retr = mod("retriever")
    with ThreadPoolExecutor(min(len(concerns), 6)) as ex: res = list(ex.map(lambda c: retr(c["query"]), concerns))
    precs = [r[0] for r in res]; tm["retrieve"] = time.time() - t1
    keep = ["uid", "paper", "conf", "year", "type", "concern", "response", "strategies", "score_change", "outcome"]
    yield dict(type="precedents", items=[[dict({f: p.get(f) for f in keep}, label=LABEL.get(p["type"], p["type"])) for p in ps] for ps in precs],
               latency_ms=max(r[1] for r in res))
    flat = mod("selector")(precs, concerns)
    row = dict(review_text=review, author_response=draft.strip()); setting = "B" if draft.strip() else "A"
    t2 = time.time()
    with ThreadPoolExecutor(3) as ex:
        rb = ex.submit(mod("outlook"), review, draft, concerns, precs) if setting == "B" else None
        def coach_after_check():
            status = None
            if rb is not None:
                try: status = [c["status"] for c in rb.result()["checks"]]
                except Exception: status = None   # no check available: the coach reads the draft on its own
            return mod("coach")(review, draft, concerns, precs, status)
        fc = ex.submit(coach_after_check)
        pan = mod("panel")(row, setting, flat)
        tm["panel"] = time.time() - t2
        yield dict(type="panel", panel=pan["panel"])
        ac = mod("area_chair")(row, setting, flat, pan)
        yield dict(type="ac", prob=ac["prob"], verdict=ac["verdict"])
        if rb is not None:
            try: res_rb = rb.result()
            except Exception: res_rb = None
            if res_rb: yield dict(type=("diagnostic" if "checks" in res_rb else "rubric"), **res_rb)
        gaps = fc.result()
    yield dict(type="gaps", gaps=[dict(gap=g["gap"], refs=[list(r) for r in g["refs"]], concern=g.get("concern", -1)) for g in gaps])
    tm["total"] = time.time() - t0
    yield dict(type="done", timings=tm)
