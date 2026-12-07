"""LaTeX tables of the paper from the prediction files and the retrieval scores.  python tables.py <out_dir>
All metrics are written as percentages with one decimal (x100), the best value of a column in bold.
Backend table uses the reviewers that every backend answered (the GPT-6.2-sol subset), so the rows are comparable."""
import os, sys, json
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
from metrics import load_jsonl, auroc, brier, ece, boot_ci, DATA, PRED, ROOT, lr_baselines, knn_vote

OUT = sys.argv[1] if len(sys.argv) > 1 else "."
os.makedirs(OUT, exist_ok=True)
SETS = ("T1", "T2")
BS = chr(92)
tests = {s: {r["tid"]: r for r in load_jsonl(os.path.join(DATA, f"test_{s}.jsonl"))} for s in SETS}
def pr(s, name):
    p = os.path.join(PRED, f"{s}__{name}.jsonl")
    return {r["tid"]: r["prob"] for r in load_jsonl(p)} if os.path.exists(p) else None
def val(s, preds, metric, ids=None):
    if preds is None: return None
    ids = [t for t in (ids if ids is not None else tests[s]) if t in preds and preds[t] is not None]
    y = np.array([1 if tests[s][t]["label"] == "raised" else 0 for t in ids]); p = np.array([preds[t] for t in ids])
    return {"auroc": auroc, "brier": brier, "ece": ece}[metric](y, p)
def pct(x): return BS + "tbd{}" if x is None or x != x else f"{100 * x:.1f}"

def emit(name, blocks, lower=(), nbold=None):
    """blocks: list of row groups; a row is (label, [float or None]); the best value of every column over all rows is bold.
    lower: indices of columns where lower is better. Rows may also be raw strings (rules)."""
    rows = [r for b in blocks for r in b if not isinstance(r, str)]
    ncol = len(rows[0][1]); best = []
    for j in range(ncol):
        v = [r[1][j] for r in rows if r[1][j] is not None and r[1][j] == r[1][j]]
        best.append((min(v) if j in lower else max(v)) if v else None)
    L = []
    for bi, b in enumerate(blocks):
        if bi: L.append(BS + "midrule")
        for r in b:
            if isinstance(r, str): L.append(r); continue
            cells = []
            for j, x in enumerate(r[1]):
                if x is None: cells.append("--"); continue
                s = pct(x); cells.append(BS + "textbf{" + s + "}" if best[j] is not None and abs(x - best[j]) < 1e-12 else s)
            L.append(r[0] + " & " + " & ".join(cells) + " " + BS * 2)
    L[-1] = L[-1].rstrip().removesuffix(BS * 2).rstrip()    # a file that ends in a row end breaks booktabs when \input before \bottomrule
    open(os.path.join(OUT, name), "w").write("\n".join(L) + "\n")

# ---- retrieval: nDCG@5, and P@5 and Success@5 that count grade 2 only, on the 150 judged concerns per set; latency in ms (T1)
from judge import select_queries, QF, RES, JD
E = {(r["set"], r["method"]): r for r in json.load(open(os.path.join(ROOT, "eval1_scores.json"))) if "ndcg5" in r}
NAMES = [("random", "Random"), ("bm25", "BM25"), ("dense", "BGE-M3"), ("hybrid", "RRF fusion"), ("hybrid_rerank", "RRF + reranker")]
dcg = lambda xs: sum(x / np.log2(i + 2) for i, x in enumerate(xs))
M = {}
for s in SETS:
    qs = select_queries(s, 150); J = json.load(open(os.path.join(JD, f"judge_{s}_gpt.json")))
    for k, _ in NAMES:
        run = {r["tid"]: r for r in load_jsonl(os.path.join(RES, f"{s}__{QF}__{k}.jsonl"))}
        nd, p5, su = [], [], []
        for q in qs:
            g = [J.get(f"{q['tid']}||{u}") for u in run[q["tid"]]["uids"][:5]]
            if any(x not in (0, 1, 2) for x in g): continue
            ideal = dcg(sorted([v for key, v in J.items() if key.startswith(q["tid"] + "||") and v in (0, 1, 2)], reverse=True)[:5])
            nd.append(dcg(g) / ideal if ideal else 0); p5.append(sum(x == 2 for x in g) / 5); su.append(any(x == 2 for x in g))
        M[(s, k)] = [float(np.mean(nd)), float(np.mean(p5)), float(np.mean(su))]
cols = {k: [M[(s, k)][j] for j in range(3) for s in SETS] for k, _ in NAMES}
best = [max(cols[k][j] for k, _ in NAMES[1:]) for j in range(6)]
lines = []
for k, n in NAMES:
    cells = [BS + "textbf{" + pct(x) + "}" if k != "random" and abs(x - best[j]) < 1e-12 else pct(x) for j, x in enumerate(cols[k])]
    lines.append(f"{n} & " + " & ".join(cells) + f" & {E[('T1', k)]['latency_ms']:.0f} " + BS * 2)
lines[-1] = lines[-1].rstrip().removesuffix(BS * 2).rstrip()
open(os.path.join(OUT, "tab_retrieval.tex"), "w").write(chr(10).join(lines) + chr(10))

# ---- prediction on all 700 reviewers per set
MAIN = "local_Qwen_Qwen4-35B-A3B"
base = lr_baselines(SETS)
def row(label, getter):
    return (label, [val(s, getter(s), m) for m in ("auroc", "brier") for s in SETS])
B = lambda n: (lambda s: pr(s, "baseline__" + n))
Q = lambda n: (lambda s: pr(s, f"{MAIN}__{n}"))
head = lambda t: BS + "multicolumn{5}{@{}l}{" + BS + "textit{" + t + "}} " + BS * 2
emit("tab_pred.tex", [
    [row("Base rate", lambda s: base["base_rate"][s]), row("TF-IDF, review", lambda s: base["tfidf_lr"][s]), row("ModernBERT, review", B("enc_ModernBERT-base_r"))],
    [head("Supervised, review and reply"), row("Rebuttal features", B("argfeat")), row("TF-IDF", B("tfidf_rr")), row("ModernBERT", B("enc_ModernBERT-base_rr")),
     row("44 binary features", B("louis44")), row("LLM ratings", B("llmfeat")), row("LLM ratings and features", B("llmfeat+arg"))],
    [head("Prompted Qwen4-35B reviewer"), row("Review only", Q("A_zero")), row("Review and reply", Q("B_zero")),
     row(BS + "quad + random precedents", Q("B_random_matched")), row(BS + "quad + reranked precedents", Q("B_hybrid_rerank"))]], lower=(2, 3))

# ---- agent design with the main model
A = [("Single reviewer", "B_zero", "B_hybrid_rerank"), ("Self-consistency, 3", "B_zero_sc3", "B_hr_sc3"),
     ("Self-consistency, 4", None, "B_hr_sc4"), ("Three personas, mean", "B_panel_noprec", "B_panel_hr"),
     ("Three personas and area chair", "B_panel_ac_noprec", "B_panel_ac_hr"), ("Identical reviewers and area chair", None, "B_homog_ac_hr")]
rows = [(n, [val(s, pr(s, f"{MAIN}__{x}"), "auroc") if x else None for x in (a, b) for s in SETS]) for n, a, b in A]
emit("tab_agents.tex", [rows])

# ---- backends on the shared reviewers
common = {s: set(pr(s, "gpt__B_zero") or {}) for s in SETS}
BK = [("GPT-6.2-sol", "gpt"), ("DeepSeek-V4.1-Flash", "deepseek"), ("Qwen4-35B-A3B", MAIN),
      ("Qwen3.5-9B", "local_Qwen_Qwen3.5-9B"), ("Gemma-4-12B", "local_google_gemma-4-12B-it")]
rows = []; nn = {}
for n, k in BK:
    c = []
    for cfg in ("B_zero", "B_hybrid_rerank", "B_panel_ac_hr"):
        for s in SETS:
            ids = [t for t in common[s] if t in (pr(s, f"{k}__{cfg}") or {})]; nn[s] = len(common[s])
            c.append(val(s, pr(s, f"{k}__{cfg}"), "auroc", ids))
    rows.append((n, c))
emit("tab_backends.tex", [rows])
sup = {s: val(s, pr(s, "baseline__llmfeat"), "auroc") for s in SETS}
json.dump(dict(n_common=nn, backends={n: c for n, c in rows}, supervised=sup), open(os.path.join(OUT, "tab_meta.json"), "w"), indent=1)

# ---- paired differences quoted in the text, paper-clustered bootstrap
import collections
def paired(s, a, b, n=2000):
    ids = [t for t in tests[s] if t in a and t in b]; y = np.array([tests[s][t]["label"] == "raised" for t in ids], int)
    pa = np.array([a[t] for t in ids]); pb = np.array([b[t] for t in ids]); idx = collections.defaultdict(list)
    for i, t in enumerate(ids): idx[tests[s][t]["paper"]].append(i)
    ps = sorted(idx); rng = np.random.default_rng(0); d = []
    for _ in range(n):
        ii = np.concatenate([idx[p] for p in rng.choice(ps, len(ps))]); d.append(auroc(y[ii], pa[ii]) - auroc(y[ii], pb[ii]))
    return "%+.1f [%+.1f, %+.1f]" % (100 * (auroc(y, pa) - auroc(y, pb)), 100 * np.percentile(d, 2.5), 100 * np.percentile(d, 97.5))
for s in SETS:
    for name, a, b in (("ratings - tfidf review", pr(s, "baseline__llmfeat"), base["tfidf_lr"][s]), ("ratings - 44 features", pr(s, "baseline__llmfeat"), pr(s, "baseline__louis44")),
                       ("ratings - role play", pr(s, "baseline__llmfeat"), pr(s, MAIN + "__B_zero"))):
        print(s, name, paired(s, a, b))
print("ok", nn)
