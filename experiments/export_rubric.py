"""Fit the system's score predictor on TRAIN (10 LLM-rated dimensions, standardised, logistic regression) and write rubric_lr.json for the demo."""
import os, sys, json
import numpy as np
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dojo"))
from score_baselines import DIMS, DATA, FD, load_jsonl
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import roc_auc_score
tr =load_jsonl(os.path.join(DATA, "test_TRAIN.jsonl")); L = json.load(open(os.path.join(FD, "llm_TRAIN.json")))
rows = [r for r in tr if r["tid"] in L]
X = np.array([[L[r["tid"]][k] for k in DIMS] for r in rows], float); y = np.array([1 if r["label"] == "raised" else 0 for r in rows])
sc = StandardScaler().fit(X); clf = LogisticRegression(C=0.3, max_iter=3000).fit(sc.transform(X), y)
out = dict(dims=DIMS, mean=sc.mean_.tolist(), scale=sc.scale_.tolist(), coef=clf.coef_[0].tolist(), intercept=float(clf.intercept_[0]), base_rate=float(y.mean()), n_train=int(len(y)),
           auroc={}, rater=os.environ.get("SENS_BACKEND", ""), note="LLM-rated dimensions + logistic regression, as in the paper's Rubric-LR baseline")
for s in ("T1", "T2"):
    te = [r for r in load_jsonl(os.path.join(DATA, f"test_{s}.jsonl"))]; Lt = json.load(open(os.path.join(FD, f"llm_{s}.json"))); te = [r for r in te if r["tid"] in Lt]
    p = clf.predict_proba(sc.transform(np.array([[Lt[r["tid"]][k] for k in DIMS] for r in te], float)))[:, 1]
    out["auroc"][s] = round(float(roc_auc_score([r["label"] == "raised" for r in te], p)), 3)
json.dump(out, open(os.path.join(os.path.dirname(__file__), "..", "dojo", "rubric_lr.json"), "w"), indent=1); print(len(y), y.mean(), out["coef"])
