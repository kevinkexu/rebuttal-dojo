"""Same replacement ladder as sensitivity_score.py, applied to the three-part diagnostic outlook (diagnose.py).
  python sensitivity.py prep --n 400     analyst + retrieval for the first N reviews of pairs.json (needs the retrieval service)
  python sensitivity.py run  --workers 32  O2 coverage and O3 pairwise wins for every replacement
  python sensitivity.py report
Scalars compared within a review: coverage (O2), win vs courtesy reply (O3a), win vs a real raised precedent (O3b). The prior (O1) does not take the draft as input.
"""
import os, sys, json, argparse, collections
import numpy as np
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dojo"))
from llm import ROOT, chat_many, REPLY_MAX
import pipeline as P
import diagnose as O
from sensitivity_score import OUT, CONDS, BACKEND, paraphrase

def prep(n, workers):
    pairs = json.load(open(os.path.join(OUT, "pairs.json")))[:n]
    def one(o):
        cs = P.parse_concerns(BACKEND, o["review"])
        return dict(tid=o["tid"], concerns=cs, refs=O.references([]))     # courtesy reference only; the precedent reference was saturated and left the demo
    with ThreadPoolExecutor(workers) as ex: res = list(ex.map(one, pairs))
    json.dump(res, open(os.path.join(OUT, "prep2.json"), "w"), ensure_ascii=False)
    print("prepared", len(res), "reviews; with raised-precedent reference:", sum("raised_precedent" in r["refs"] for r in res), "mean concerns", np.mean([len(r["concerns"]) for r in res]))

def load_pairs(workers=32):
    """pairs.json with the paraphrase rebuilt from the whole reply: sensitivity_score.py paraphrases only the first 4000 characters, which is all
    the Rubric-LR reads, but the checks here read 12000, so that paraphrase would be a shorter reply rather than the same one."""
    pairs = json.load(open(os.path.join(OUT, "pairs.json"))); ids = [r["tid"] for r in json.load(open(os.path.join(OUT, "prep2.json")))]
    by = {o["tid"]: o for o in pairs}
    msgs = []
    for t in ids:
        m = paraphrase(dict(author_response="")); m[1]["content"] = by[t]["reply"]["true"][:REPLY_MAX]; msgs.append(m)
    for t, x in zip(ids, chat_many(BACKEND, msgs, workers=workers, max_tokens=24000)): by[t]["reply"]["para"] = x or None
    return by

def run(workers):
    pairs = load_pairs(workers); prep2 = json.load(open(os.path.join(OUT, "prep2.json")))
    res = {}; jobs = []
    for r in prep2:
        o = pairs[r["tid"]]
        for k in CONDS:
            t = o["reply"].get(k)
            if t is None: continue
            jobs.append((r, o, k, t))
    def one(j):
        r, o, k, t = j; s = 1 if k == "rerun" else 0
        try:
            ch = O.check(BACKEND, o["review"], t, r["concerns"], sample=s)
            pw = {name: O.pairwise(BACKEND, o["review"], r["concerns"], t, ref, sample=s) for name, ref in r["refs"].items()}
            return f"{r['tid']}|{k}", dict(cov=O.coverage(ch), n_res=sum(c["status"] == "resolved" for c in ch), **{"pw_" + a: b for a, b in pw.items()})
        except Exception as e: return f"{r['tid']}|{k}", None
    with ThreadPoolExecutor(workers) as ex:
        for i, (key, v) in enumerate(ex.map(one, jobs)):
            if v: res[key] = v
            if i % 500 == 0: print(i, "/", len(jobs), flush=True)
    json.dump(res, open(os.path.join(OUT, "scores2.json"), "w")); print("scored", len(res), "of", len(jobs))

def report():
    pairs = json.load(open(os.path.join(OUT, "pairs.json"))); sc = json.load(open(os.path.join(OUT, "scores2.json")))
    tids = [r["tid"] for r in json.load(open(os.path.join(OUT, "prep2.json")))]; paper = {o["tid"]: o["paper"] for o in pairs}
    idx = collections.defaultdict(list)
    for i, t in enumerate(tids): idx[paper[t]].append(i)
    papers = sorted(idx); rng = np.random.default_rng(0)
    L = ["# Draft sensitivity of the diagnostic outlook (%d reviews, %s)" % (len(tids), BACKEND), "",
         "Cell: P[score(true) > score(replacement)] within the same review (0.5 = no sensitivity), 95% paper-clustered CI; second line mean difference.", ""]
    out = {}
    for m, name in (("cov", "O2 coverage (share of concerns resolved)"), ("pw_courtesy", "O3a win rate vs courtesy-only reply"), ("pw_raised_precedent", "O3b win rate vs real raised-precedent reply")):
        L += [f"## {name}", "", "| replacement | P[true > repl.] | mean diff | n |", "|---|---|---|---|"]
        for k in CONDS[1:]:
            d = np.array([(sc[f"{t}|true"][m] - sc[f"{t}|{k}"][m]) if (f"{t}|true" in sc and f"{t}|{k}" in sc and m in sc[f"{t}|true"] and m in sc[f"{t}|{k}"]) else np.nan for t in tids])
            win = np.where(np.isnan(d), np.nan, (d > 1e-9) + 0.5 * (np.abs(d) <= 1e-9)); n = int((~np.isnan(d)).sum())
            if n == 0: continue
            bw = [np.nanmean(win[np.concatenate([idx[p] for p in rng.choice(papers, len(papers))])]) for _ in range(1000)]
            out[f"{m}|{k}"] = dict(win=float(np.nanmean(win)), ci=[float(np.percentile(bw, 2.5)), float(np.percentile(bw, 97.5))], diff=float(np.nanmean(d)), n=n)
            L.append(f"| {k} | {np.nanmean(win):.3f} [{np.percentile(bw, 2.5):.3f}, {np.percentile(bw, 97.5):.3f}] | {np.nanmean(d):+.3f} | {n} |")
        L.append("")
    L.append("Mean score by condition: " + "; ".join(f"{k}: cov {np.nanmean([sc[f'{t}|{k}']['cov'] for t in tids if f'{t}|{k}' in sc]):.2f}, vs courtesy {np.nanmean([sc[f'{t}|{k}'].get('pw_courtesy', np.nan) for t in tids if f'{t}|{k}' in sc]):.2f}" for k in CONDS))
    json.dump(out, open(os.path.join(OUT, "results2.json"), "w"), indent=1); open(os.path.join(OUT, "report2.md"), "w", encoding="utf-8").write("\n".join(L)); print("\n".join(L))

def revision(workers):
    """Draft against draft, the comparison the page shows on a revision: the full reply against an earlier, weaker or equivalent version."""
    pairs = load_pairs(workers); prep2 = json.load(open(os.path.join(OUT, "prep2.json")))
    L = ["# Revision comparison: full reply vs another version of it (%d reviews, %s)" % (len(prep2), BACKEND), "",
         "| previous version | expected | stronger | no clear difference | weaker | n |", "|---|---|---|---|---|---|"]
    out = {}
    for k, exp in (("trunc25", "stronger"), ("boiler", "stronger"), ("other_paper", "stronger"), ("para", "no difference"), ("shuffle", "no difference")):
        todo = [(r, pairs[r["tid"]]) for r in prep2 if pairs[r["tid"]]["reply"].get(k) is not None]
        with ThreadPoolExecutor(workers) as ex:
            v = list(ex.map(lambda t: O.pairwise(BACKEND, t[1]["review"], t[0]["concerns"], t[1]["reply"]["true"], t[1]["reply"][k]), todo))
        n = len(v); a = sum(x >= 0.75 for x in v) / n; c = sum(x <= 0.25 for x in v) / n; out[k] = dict(stronger=a, even=1 - a - c, weaker=c, n=n)
        L.append(f"| {k} | {exp} | {a:.1%} | {1 - a - c:.1%} | {c:.1%} | {n} |")
    json.dump(out, open(os.path.join(OUT, "revision.json"), "w"), indent=1); open(os.path.join(OUT, "revision.md"), "w", encoding="utf-8").write("\n".join(L)); print("\n".join(L))

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("stage"); ap.add_argument("--n", type=int, default=400); ap.add_argument("--workers", type=int, default=32); a = ap.parse_args()
    {"prep": lambda: prep(a.n, a.workers), "run": lambda: run(a.workers), "report": report, "revision": lambda: revision(a.workers)}[a.stage]()
