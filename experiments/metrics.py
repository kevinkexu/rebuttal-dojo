"""AUROC / F1 / Brier / ECE with bootstrap CIs, plus the non-LLM baselines (TF-IDF+LR, BGE-M3+LR, kNN vote)."""
import os, sys, json, glob, argparse
import numpy as np

ROOT = os.environ.get("DOJO_ROOT") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "exp")
DATA = os.path.join(ROOT, "data"); RES = os.path.join(ROOT, "results"); PRED = os.path.join(ROOT, "preds")

def load_jsonl(p): return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]

def auroc(y, s):
    y = np.asarray(y); s = np.asarray(s, float)
    pos = s[y == 1]; neg = s[y == 0]
    if len(pos) == 0 or len(neg) == 0: return float("nan")
    allv = np.concatenate([pos, neg]); ranks = allv.argsort().argsort() + 1.0
    # average ranks for ties
    order = allv.argsort(); sv = allv[order]; r = np.empty(len(allv)); i = 0
    while i < len(sv):
        j = i
        while j + 1 < len(sv) and sv[j + 1] == sv[i]: j += 1
        r[order[i:j + 1]] = (i + j) / 2 + 1; i = j + 1
    return (r[: len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg))

def _cluster_idx(groups, rng):
    """Resample whole papers (reviewers of one paper share the paper and its rebuttal) and return the row indices."""
    g = np.asarray(groups); u, inv = np.unique(g, return_inverse=True)
    rows_of = [np.where(inv == k)[0] for k in range(len(u))]
    pick = rng.integers(0, len(u), len(u))
    return np.concatenate([rows_of[k] for k in pick])

def boot_ci(y, s, groups=None, fn=auroc, n=1000, seed=0):
    rng = np.random.default_rng(seed); y = np.asarray(y); s = np.asarray(s, float); vals = []
    groups = np.arange(len(y)) if groups is None else groups
    for _ in range(n):
        i = _cluster_idx(groups, rng); v = fn(y[i], s[i])
        if not np.isnan(v): vals.append(v)   # a resample with one class only has no AUROC; skipped and the count is reported by n_valid
    return float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))

def paired_boot_diff(y, s1, s2, groups=None, n=1000, seed=0):
    rng = np.random.default_rng(seed); y = np.asarray(y); s1 = np.asarray(s1, float); s2 = np.asarray(s2, float); d = []
    groups = np.arange(len(y)) if groups is None else groups
    for _ in range(n):
        i = _cluster_idx(groups, rng); v = auroc(y[i], s1[i]) - auroc(y[i], s2[i])   # same resample for both methods
        if not np.isnan(v): d.append(v)
    return float(np.mean(d)), float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5))

def auprc(y, s):
    """Average precision (area under the precision-recall curve), as reported next to AUC in arXiv 2606.22166."""
    y = np.asarray(y); s = np.asarray(s, float); o = np.argsort(-s, kind="stable"); y = y[o]
    if y.sum() == 0: return float("nan")
    tp = np.cumsum(y); prec = tp / np.arange(1, len(y) + 1)
    return float((prec * y).sum() / y.sum())

def macro_f1(y, s, thr=0.5):
    y = np.asarray(y); p = (np.asarray(s) >= thr).astype(int); f = []
    for c in (0, 1):
        tp = ((p == c) & (y == c)).sum(); fp = ((p == c) & (y != c)).sum(); fn = ((p != c) & (y == c)).sum()
        f.append(0 if tp == 0 else 2 * tp / (2 * tp + fp + fn))
    return float(np.mean(f))

def brier(y, s): return float(np.mean((np.asarray(s) - np.asarray(y)) ** 2))

def ece(y, s, bins=10):
    y = np.asarray(y); s = np.asarray(s); e = 0
    for b in range(bins):
        m = (s >= b / bins) & (s < (b + 1) / bins + (1e-9 if b == bins - 1 else 0))
        if m.any(): e += m.mean() * abs(s[m].mean() - y[m].mean())
    return float(e)

def summarize(y, s, groups=None):
    return dict(n=len(y), auroc=auroc(y, s), ci=boot_ci(y, s, groups), auprc=auprc(y, s), brier=brier(y, s), ece=ece(y, s))

def lr_baselines(sets=("T1", "T2")):
    """Fit on TRAIN, score T1/T2 (and DEV). Returns {name: {set: {tid: prob}}}."""
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    tr = load_jsonl(os.path.join(DATA, "test_TRAIN.jsonl")); ytr = np.array([1 if r["label"] == "raised" else 0 for r in tr])
    out = {"base_rate": {}, "tfidf_lr": {}, "bgem3_lr": {}}
    base = float(ytr.mean())
    vec = TfidfVectorizer(min_df=3, ngram_range=(1, 2), sublinear_tf=True, max_features=200000)
    X = vec.fit_transform([r["review_text"] for r in tr]); clf = LogisticRegression(C=2.0, max_iter=2000).fit(X, ytr)
    def _emb_ok(n):  # embeddings must belong to exactly the rows (and order) of the current data files
        p = os.path.join(ROOT, f"emb_reviews_{n}.tids.json")
        return os.path.exists(os.path.join(ROOT, f"emb_reviews_{n}.npy")) and os.path.exists(p) and json.load(open(p)) == [r["tid"] for r in load_jsonl(os.path.join(DATA, f"test_{n}.jsonl"))]
    emb_ok = all(_emb_ok(n) for n in ["TRAIN", *sets])
    if emb_ok:
        Etr = np.load(os.path.join(ROOT, "emb_reviews_TRAIN.npy")); clf2 = LogisticRegression(C=1.0, max_iter=2000).fit(Etr, ytr)
    for s in sets:
        rows = load_jsonl(os.path.join(DATA, f"test_{s}.jsonl"))
        out["base_rate"][s] = {r["tid"]: base for r in rows}
        p = clf.predict_proba(vec.transform([r["review_text"] for r in rows]))[:, 1]; out["tfidf_lr"][s] = {r["tid"]: float(x) for r, x in zip(rows, p)}
        if emb_ok:
            p2 = clf2.predict_proba(np.load(os.path.join(ROOT, f"emb_reviews_{s}.npy")))[:, 1]; out["bgem3_lr"][s] = {r["tid"]: float(x) for r, x in zip(rows, p2)}
    # TF-IDF leakage audit: top n-grams
    names = np.array(vec.get_feature_names_out()); co = clf.coef_[0]; o = co.argsort()
    audit = dict(top_raised=list(names[o[-25:]][::-1]), top_kept=list(names[o[:25]]), base_rate=base, n_train=len(tr))
    json.dump(audit, open(os.path.join(ROOT, "tfidf_audit.json"), "w"), indent=1)
    return out

def knn_vote(sname, method="hybrid_rerank", qf="review_weak", k=5):
    units = {u["uid"]: u for u in load_jsonl(os.path.join(DATA, "index_units.jsonl"))}
    res = load_jsonl(os.path.join(RES, f"{sname}__{qf}__{method}.jsonl")); out = {}
    for r in res:
        sc = [units[u].get("score_change") for u in r["uids"][:k]]; rr = sum(1 for x in sc if x == "raised"); kk = sum(1 for x in sc if x == "unchanged")
        out[r["tid"]] = (rr + 1) / (rr + kk + 2)
    return out

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--sets", nargs="+", default=["T1", "T2"]); ap.add_argument("--subset", default="all")
    a = ap.parse_args()
    base = lr_baselines(tuple(a.sets)); rows_out = []
    for s in a.sets:
        tests = {r["tid"]: r for r in load_jsonl(os.path.join(DATA, f"test_{s}.jsonl"))}
        if a.subset == "consensus": tests = {k: v for k, v in tests.items() if v["consensus"]}
        def ev(name, pr):
            ids = [t for t in tests if t in pr and pr[t] is not None]
            y = [1 if tests[t]["label"] == "raised" else 0 for t in ids]; sc = [pr[t] for t in ids]
            rows_out.append(dict(set=s, method=name, coverage=len(ids) / len(tests), **summarize(y, sc, [tests[t]["paper"] for t in ids])))
        for k, v in base.items():
            if s in v and v[s]: ev(k, v[s])
        try: ev("knn_vote_hr", knn_vote(s))
        except FileNotFoundError: pass
        for p in sorted(glob.glob(os.path.join(PRED, f"{s}__*.jsonl"))):
            nm = os.path.basename(p)[len(s) + 2:-6]
            ev(nm, {r["tid"]: r["prob"] for r in load_jsonl(p)})   # last row per tid wins; rows only exist for fully parsed outputs
    for r in rows_out:
        print(f"{r['set']:3s} {r['method']:34s} n={r['n']:4d} AUC={r['auroc']:.3f} [{r['ci'][0]:.3f},{r['ci'][1]:.3f}] AUPRC={r['auprc']:.3f} Brier={r['brier']:.3f} ECE={r['ece']:.3f} cov={r['coverage']:.3f}")
    json.dump(rows_out, open(os.path.join(ROOT, f"metrics_{a.subset}.json"), "w"), indent=1)
