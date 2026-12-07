"""Published-style supervised baselines for "does the reviewer raise the score", trained on the 2025 TRAIN split and scored on T1 / T2.
  argfeat   hand-crafted rebuttal features in the spirit of Gao et al. 2019 (rebuttal length, overlap with the review, evidence and promise markers)
            and Tan et al. 2016 (interplay between the reply and the original post), logistic regression
  tfidf_rr  TF-IDF of review plus authors' reply, logistic regression
  llmfeat   an LLM (Qwen4-Max) rates each review/reply pair on 10 dimensions, logistic regression on the ratings; the LLM is a measurement
            tool only, as in arXiv 2606.22166, and the classifier is trained on TRAIN
  llmfeat+arg  both feature sets
Stages: python baselines2.py llm --backend qwen4max   (ratings, cached)     python baselines2.py fit   (writes preds/<set>__baseline__<name>.jsonl)
"""
import os, sys, re, json, argparse, math, collections
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
from llm import chat_many, parse_json, ROOT, REPLY_MAX, REVIEW_MAX

DATA = os.path.join(ROOT, "data"); PRED = os.path.join(ROOT, "preds"); FD = os.path.join(ROOT, "feats"); os.makedirs(FD, exist_ok=True)
SETS = ["TRAIN", "DEV", "T1", "T2"]
def load_jsonl(p): return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]
TOK = re.compile(r"[a-z0-9]+")
def toks(s): return TOK.findall(s.lower())
def cnt(pat, s): return len(re.findall(pat, s, re.I))

DIMS = ["concern_severity", "resolved_by_reply", "new_evidence_in_reply", "promises_without_evidence", "reply_defensive_tone",
        "reviewer_open_to_change", "reviewer_borderline_stance", "number_of_distinct_concerns", "reply_addresses_all_concerns", "reply_concedes_limits"]
LLM_SYS = ("You measure features of a peer-review exchange. You are given a reviewer's initial review and the authors' reply. Rate each dimension as an integer "
           "from 1 (very low or none) to 5 (very high), and answer only with JSON using exactly these keys: " + ", ".join(DIMS) +
           ". concern_severity: how serious the reviewer's main criticisms are. resolved_by_reply: how well the reply resolves them. new_evidence_in_reply: new experiments, numbers or proofs in the reply. "
           "promises_without_evidence: promises such as 'we will add' without evidence. reply_defensive_tone: how defensive or dismissive the reply is. reviewer_open_to_change: how much the review's language suggests the reviewer can be moved. "
           "reviewer_borderline_stance: 5 if the review reads as borderline, 1 if strongly negative or strongly positive. number_of_distinct_concerns: count, capped at 5. reply_addresses_all_concerns: share of concerns the reply answers. reply_concedes_limits: honest acknowledgement of limitations.")

def hand(r, idf=None):
    rv, rp = r["review_text"], r["author_response"]; a, b = toks(rv), toks(rp)
    sa, sb = set(a), set(b)
    jac = len(sa & sb) / max(1, len(sa | sb))
    f = dict(
        len_rev=math.log1p(len(a)), len_resp=math.log1p(len(b)), len_ratio=math.log1p(len(b)) - math.log1p(len(a)),
        jaccard=jac, resp_cov=len(sa & sb) / max(1, len(sb)),
        n_num=math.log1p(cnt(r"\b\d+(?:\.\d+)?\b", rp)), n_tabfig=cnt(r"\b(table|figure|fig\.|appendix|section)\b", rp),
        thanks=cnt(r"\bthank", rp), added=cnt(r"\b(we have added|we added|added|new experiment|additional experiment|we conducted|we ran)\b", rp),
        will=cnt(r"\b(will add|will include|will revise|will clarify|in the revision|camera-ready|future work)\b", rp),
        however=cnt(r"\b(however|but|although)\b", rp), disagree=cnt(r"\b(disagree|respectfully|misunderstanding|misread)\b", rp),
        agree=cnt(r"\b(agree|you are right|good point|valid point|we acknowledge)\b", rp),
        q_rev=cnt(r"\?", rv), hedge_rev=cnt(r"\b(may|might|could|unclear|not clear|limited|without|lack|missing)\b", rv) / max(1, len(a)) * 100,
        pos_rev=cnt(r"\b(strength|well-written|interesting|novel|clear|convincing|good|nice)\b", rv) / max(1, len(a)) * 100,
        n_weak=cnt(r"^\s*\d+\.", rv.split("[weaknesses]")[-1][:3000]) if "[weaknesses]" in rv else 0,
        n_para_resp=rp.count("\n\n"), rounds=cnt(r"\b(thanks for the response|thank you for the response|response)\b", rv),
    )
    return f

def llm_stage(backend, workers):
    for s in SETS:
        rows = load_jsonl(os.path.join(DATA, f"test_{s}.jsonl")); outp = os.path.join(FD, f"llm_{s}.json")
        done = json.load(open(outp)) if os.path.exists(outp) else {}
        todo = [r for r in rows if r["tid"] not in done]
        msgs = [[{"role": "system", "content": LLM_SYS}, {"role": "user", "content": f"=== Initial review ===\n{r['review_text'][:REVIEW_MAX]}\n\n=== Authors' reply ===\n{r['author_response'][:REPLY_MAX]}\n\nReturn the JSON now."}] for r in todo]
        res = chat_many(backend, msgs, workers=workers, max_tokens=200)
        bad = 0
        for r, x in zip(todo, res):
            d = parse_json(x) if x else None
            if d and all(isinstance(d.get(k), (int, float)) for k in DIMS): done[r["tid"]] = {k: float(d[k]) for k in DIMS}
            else: bad += 1
        json.dump(done, open(outp, "w")); print(s, "rated", len(done), "/", len(rows), "bad", bad, flush=True)

def fit_stage():
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler
    from sklearn.ensemble import GradientBoostingClassifier
    D = {s: load_jsonl(os.path.join(DATA, f"test_{s}.jsonl")) for s in SETS}
    y = {s: np.array([1 if r["label"] == "raised" else 0 for r in D[s]]) for s in SETS}
    def mat(fn, s): return np.array([list(fn(r).values()) for r in D[s]], float)
    out = {}
    # hand features
    Xh = {s: mat(hand, s) for s in SETS}; sc = StandardScaler().fit(Xh["TRAIN"])
    clf = LogisticRegression(C=0.3, max_iter=3000).fit(sc.transform(Xh["TRAIN"]), y["TRAIN"])
    out["argfeat"] = {s: clf.predict_proba(sc.transform(Xh[s]))[:, 1] for s in ("T1", "T2")}
    names = list(hand(D["TRAIN"][0]).keys()); co = clf.coef_[0]
    json.dump({n: float(c) for n, c in sorted(zip(names, co), key=lambda t: -abs(t[1]))}, open(os.path.join(FD, "argfeat_coef.json"), "w"), indent=1)
    # tfidf on review + reply
    txt = lambda s: [r["review_text"] + "\n\nREPLY\n" + r["author_response"] for r in D[s]]
    vec = TfidfVectorizer(min_df=3, ngram_range=(1, 2), sublinear_tf=True, max_features=200000).fit(txt("TRAIN"))
    clf2 = LogisticRegression(C=2.0, max_iter=3000).fit(vec.transform(txt("TRAIN")), y["TRAIN"])
    out["tfidf_rr"] = {s: clf2.predict_proba(vec.transform(txt(s)))[:, 1] for s in ("T1", "T2")}
    # llm features
    L = {s: json.load(open(os.path.join(FD, f"llm_{s}.json"))) for s in SETS if os.path.exists(os.path.join(FD, f"llm_{s}.json"))}
    if all(s in L for s in SETS):
        ok = {s: [i for i, r in enumerate(D[s]) if r["tid"] in L[s]] for s in SETS}
        Xl = {s: np.array([[L[s][D[s][i]["tid"]][k] for k in DIMS] for i in ok[s]], float) for s in SETS}
        yl = {s: y[s][ok[s]] for s in SETS}
        sl = StandardScaler().fit(Xl["TRAIN"]); c3 = LogisticRegression(C=0.3, max_iter=3000).fit(sl.transform(Xl["TRAIN"]), yl["TRAIN"])
        json.dump({k: float(c) for k, c in zip(DIMS, c3.coef_[0])}, open(os.path.join(FD, "llmfeat_coef.json"), "w"), indent=1)
        tid = lambda s: [D[s][i]["tid"] for i in ok[s]]
        out["llmfeat"] = {s: (tid(s), c3.predict_proba(sl.transform(Xl[s]))[:, 1]) for s in ("T1", "T2")}
        Xc = {s: np.hstack([Xl[s], Xh[s][ok[s]]]) for s in SETS}; sc2 = StandardScaler().fit(Xc["TRAIN"])
        c4 = LogisticRegression(C=0.2, max_iter=3000).fit(sc2.transform(Xc["TRAIN"]), yl["TRAIN"])
        out["llmfeat+arg"] = {s: (tid(s), c4.predict_proba(sc2.transform(Xc[s]))[:, 1]) for s in ("T1", "T2")}
    for name, d in out.items():
        for s in ("T1", "T2"):
            if isinstance(d[s], tuple): tids, p = d[s]
            else: tids, p = [r["tid"] for r in D[s]], d[s]
            with open(os.path.join(PRED, f"{s}__baseline__{name}.jsonl"), "w") as f:
                for t, pp in zip(tids, p): f.write(json.dumps(dict(tid=t, label="", fp="baseline", prob=float(pp))) + "\n")
        print(name, "written")

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("stage"); ap.add_argument("--backend", default="qwen4max"); ap.add_argument("--workers", type=int, default=32)
    a = ap.parse_args()
    llm_stage(a.backend, a.workers) if a.stage == "llm" else fit_stage()
