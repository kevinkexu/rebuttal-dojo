"""Draft-sensitivity test for the score predictor (C0 controls + I1 replacement ladder).

For every review in T1+T2 the true author reply is replaced by a series of constructed replies. The predictor is the Rubric-LR of rubric.py
(an LLM rates 10 dimensions of review + reply, a logistic regression maps them to P(raise)). The metric is the paired one: within the same
review, P[f(true reply) > f(replacement)] (ties count one half), the mean difference in P(raise), and a paper-clustered bootstrap CI.

  python sens.py build  [--n N]   write the replacement replies (paraphrase calls to the LLM)
  python sens.py rate   [--workers 32]   rate every (review, reply) pair on the 10 dimensions (cached)
  python sens.py report           score with Rubric-LR, the negative and positive controls, write results

Replacements (method: constructed, direction known):
  true        the authors' real reply (reference)
  empty       no reply text
  boiler      fixed courtesy text, length matched to the true reply
  other_rev   the reply of another reviewer of the same paper (if there is one)
  other_paper the reply to a same-type concern of another paper, paper-specific title words masked
  shuffle     sentences of the true reply in random order
  trunc25     first quarter of the sentences
  para        meaning-preserving paraphrase (noise floor)
  rerun       the true reply again, an independent call (noise floor)
"""
import os, sys, re, json, math, random, argparse, collections
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
from llm import chat, chat_many, parse_json, ROOT, REPLY_MAX, REVIEW_MAX
from baselines2 import LLM_SYS, DIMS, load_jsonl

OUT = os.path.join(ROOT, "sens"); os.makedirs(OUT, exist_ok=True)
M = json.load(open(os.path.join(os.path.dirname(__file__), "rubric_lr.json")))
BACKEND = os.environ.get("SENS_BACKEND", "qwen4max")
REPLY_DIMS = {"resolved_by_reply", "new_evidence_in_reply", "promises_without_evidence", "reply_defensive_tone", "reply_addresses_all_concerns", "reply_concedes_limits"}
BOILER = ("We sincerely thank the reviewer for the careful reading and for the constructive and valuable feedback. We have taken every comment seriously and will revise "
          "the paper accordingly. We appreciate the reviewer's time and effort and hope that our response addresses the concerns that were raised. ")
CONDS = ["true", "empty", "boiler", "other_rev", "other_paper", "shuffle", "trunc25", "para", "rerun"]

def sents(t): return [s for s in re.split(r"(?<=[.!?])\s+|\n+", t.strip()) if s.strip()]

def rows(n=None):
    R = load_jsonl(os.path.join(ROOT, "data", "test_T1.jsonl")) + load_jsonl(os.path.join(ROOT, "data", "test_T2.jsonl"))
    R = [r for r in R if r["author_response"].strip()]
    if n: random.Random(0).shuffle(R); R = R[:n]
    return R

def paraphrase(r):
    m = [{"role": "system", "content": "You rewrite an author's reply to a peer review. Keep every claim, number, table or figure reference and every promise exactly as they are; change only the wording and the sentence structure. Return only the rewritten reply."},
         {"role": "user", "content": r["author_response"][:REPLY_MAX]}]
    return m

def build(n=None, workers=32):
    R = rows(n); rnd = random.Random(1)
    by_paper = collections.defaultdict(list); by_type = collections.defaultdict(list)
    for i, r in enumerate(R): by_paper[r["paper"]].append(i); by_type[r.get("query_type") or ""].append(i)
    para = chat_many(BACKEND, [paraphrase(r) for r in R], workers=workers, max_tokens=24000)
    out = []
    for i, r in enumerate(R):
        t = r["author_response"].strip(); S = sents(t); w = len(t.split())
        c = {"true": t, "empty": "", "rerun": t, "para": para[i] or None}
        b = (BOILER * (w // 40 + 2)).split()[:max(20, w)]; c["boiler"] = " ".join(b)
        others = [j for j in by_paper[r["paper"]] if j != i]
        c["other_rev"] = R[rnd.choice(others)]["author_response"].strip() if others else None
        pool = [j for j in by_type[r.get("query_type") or ""] if R[j]["paper"] != r["paper"]] or [j for j in range(len(R)) if R[j]["paper"] != r["paper"]]
        j = rnd.choice(pool); txt = R[j]["author_response"].strip()
        for wd in set(re.findall(r"[A-Za-z][A-Za-z\-]{4,}", R[j].get("title", ""))): txt = re.sub(r"\b" + re.escape(wd) + r"\b", "the method", txt, flags=re.I)
        c["other_paper"] = txt
        sh = S[:]; rnd.shuffle(sh); c["shuffle"] = " ".join(sh)
        c["trunc25"] = " ".join(S[:max(1, len(S) // 4)])
        out.append(dict(tid=r["tid"], paper=r["paper"], label=r["label"], review=r["review_text"], reply=c))
    json.dump(out, open(os.path.join(OUT, "pairs.json"), "w"), ensure_ascii=False)
    print("built", len(out), "reviews;", {k: sum(1 for o in out if o["reply"].get(k) is not None) for k in CONDS})

def msg(review, reply):
    return [{"role": "system", "content": LLM_SYS}, {"role": "user", "content": f"=== Initial review ===\n{review[:REVIEW_MAX]}\n\n=== Authors' reply ===\n{reply[:REPLY_MAX]}\n\nReturn the JSON now."}]

def rate(workers=32):
    P = json.load(open(os.path.join(OUT, "pairs.json"))); jobs, keys = [], []
    for o in P:
        for k in CONDS:
            t = o["reply"].get(k)
            if t is None: continue
            jobs.append((msg(o["review"], t), 1 if k == "rerun" else 0)); keys.append((o["tid"], k))
    print("jobs", len(jobs), flush=True)
    res = chat_many(BACKEND, jobs, workers=workers, max_tokens=200)
    rt = {}
    for (tid, k), x in zip(keys, res):
        d = parse_json(x) if x else None
        if d and all(isinstance(d.get(q), (int, float)) for q in DIMS): rt[f"{tid}|{k}"] = [float(d[q]) for q in DIMS]
    json.dump(rt, open(os.path.join(OUT, "ratings.json"), "w")); print("rated", len(rt), "of", len(jobs))

def logit(v, only=None):
    z = [(x - m) / s for x, m, s in zip(v, M["mean"], M["scale"])]
    use = [c * zz if (only is None or d in only) else 0.0 for c, zz, d in zip(M["coef"], z, DIMS)]
    return M["intercept"] + sum(use)

def sig(x): return 1 / (1 + math.exp(-x))
EVID = re.compile(r"\d|\b(added|new experiment|additional experiment|we ran|we conducted|results show|ablation|table|figure)\b", re.I)

def report():
    P = json.load(open(os.path.join(OUT, "pairs.json"))); rt = json.load(open(os.path.join(OUT, "ratings.json")))
    rev_dims = set(DIMS) - REPLY_DIMS
    ev = {o["tid"]: sum(1 for s in sents(o["reply"]["true"]) if EVID.search(s)) for o in P}
    mu, sd = np.mean(list(ev.values())), np.std(list(ev.values())) + 1e-9
    def f(o, k, kind):
        v = rt.get(f"{o['tid']}|{k}")
        if v is None: return None
        if kind == "lr": return logit(v)
        if kind == "neg": return logit(v, rev_dims)        # reads only the review-side dimensions
        if kind == "pos":                                   # review-side plus a programmatic draft signal
            t = o["reply"][k]; e = sum(1 for s in sents(t) if EVID.search(s)) if t else 0
            return logit(v, rev_dims) + 0.8 * (e - mu) / sd
    papers = sorted({o["paper"] for o in P}); idx = collections.defaultdict(list)
    for i, o in enumerate(P): idx[o["paper"]].append(i)
    rng = np.random.default_rng(0); res = {}
    for kind in ("lr", "neg", "pos"):
        res[kind] = {}
        for k in CONDS[1:]:
            d = np.array([(f(o, "true", kind) - f(o, k, kind)) if (f(o, "true", kind) is not None and f(o, k, kind) is not None) else np.nan for o in P])
            pdiff = np.array([(sig(f(o, "true", kind)) - sig(f(o, k, kind))) if not np.isnan(x) else np.nan for o, x in zip(P, d)])
            win = np.where(np.isnan(d), np.nan, (d > 1e-9) + 0.5 * (np.abs(d) <= 1e-9))
            ok = ~np.isnan(d); n = int(ok.sum())
            def stat(a): return float(np.nanmean(a))
            bs_w, bs_p = [], []
            for _ in range(1000):
                ps = rng.choice(papers, len(papers)); ii = np.concatenate([idx[p] for p in ps])
                bs_w.append(np.nanmean(win[ii])); bs_p.append(np.nanmean(pdiff[ii]))
            res[kind][k] = dict(n=n, win=stat(win), win_ci=[float(np.percentile(bs_w, 2.5)), float(np.percentile(bs_w, 97.5))],
                                dP=stat(pdiff), dP_ci=[float(np.percentile(bs_p, 2.5)), float(np.percentile(bs_p, 97.5))], frac_tie=float(np.mean(np.abs(d[ok]) <= 1e-9)))
    # per-dimension shift (true minus empty) to show what the predictor reads
    dd = {}
    for q, name in enumerate(DIMS):
        a = [rt[f"{o['tid']}|true"][q] - rt[f"{o['tid']}|empty"][q] for o in P if f"{o['tid']}|true" in rt and f"{o['tid']}|empty" in rt]
        dd[name] = float(np.mean(a)) if a else None
    # spread of the predictions themselves
    sp = {k: dict(mean=float(np.mean([sig(f(o, k, "lr")) for o in P if f(o, k, "lr") is not None])), sd=float(np.std([sig(f(o, k, "lr")) for o in P if f(o, k, "lr") is not None]))) for k in CONDS}
    out = dict(n_reviews=len(P), backend=BACKEND, results=res, dim_shift_true_minus_empty=dd, pred_by_condition=sp)
    json.dump(out, open(os.path.join(OUT, "results.json"), "w"), indent=1)
    L = ["# Draft sensitivity of the Rubric-LR predictor (%d reviews, T1+T2, %s)" % (len(P), BACKEND), "",
         "Cell: P[f(true) > f(replacement)] within the same review (0.5 = no sensitivity), 95% paper-clustered CI; second line mean drop in P(raise).", "",
         "| replacement | Rubric-LR (current) | negative control (review-side dims only) | positive control (+ programmatic draft signal) |", "|---|---|---|---|"]
    for k in CONDS[1:]:
        c = lambda kind: "%.3f [%.3f, %.3f]<br>ΔP %+.3f (n=%d)" % (res[kind][k]["win"], *res[kind][k]["win_ci"], res[kind][k]["dP"], res[kind][k]["n"])
        L.append(f"| {k} | {c('lr')} | {c('neg')} | {c('pos')} |")
    L += ["", "Mean predicted P(raise) by condition: " + ", ".join(f"{k} {v['mean']:.3f}" for k, v in sp.items()), "",
          "Mean rating shift true minus empty per dimension: " + ", ".join(f"{k} {v:+.2f}" for k, v in dd.items() if v is not None)]
    open(os.path.join(OUT, "report.md"), "w", encoding="utf-8").write("\n".join(L)); print("\n".join(L))

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("stage"); ap.add_argument("--n", type=int); ap.add_argument("--workers", type=int, default=32); a = ap.parse_args()
    {"build": lambda: build(a.n, a.workers), "rate": lambda: rate(a.workers), "report": report}[a.stage]()
