"""The review-only prior tier of the draft diagnosis: cut points set on DEV (2025 papers), then read on the 2026 test sets.
  python prior_tier.py      (needs the model server; calls are cached)
"""
import os, sys, json
import numpy as np
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dojo"))
from llm import ROOT
from judge_check import load_jsonl
from metrics import auroc
import diagnose as O

BK = "local:Qwen/Qwen4-35B-A3B"

def run(s):
    R = load_jsonl(os.path.join(ROOT, "data", f"test_{s}.jsonl"))
    with ThreadPoolExecutor(32) as ex: out = list(ex.map(lambda r: O.prior(BK, r["review_text"]), R))
    keep = [(o["p"], 1 if r["label"] in (1, "raised") else 0) for r, o in zip(R, out) if o]
    return np.array([k[0] for k in keep]), np.array([k[1] for k in keep])

if __name__ == "__main__":
    D = {s: run(s) for s in ("DEV", "T1", "T2")}
    cut = [float(x) for x in np.quantile(D["DEV"][0], [1 / 3, 2 / 3])]
    res = dict(cuts=cut)
    for name, sets in (("DEV", ["DEV"]), ("T1", ["T1"]), ("T2", ["T2"]), ("test", ["T1", "T2"])):
        p = np.concatenate([D[s][0] for s in sets]); y = np.concatenate([D[s][1] for s in sets])
        band = np.digitize(p, cut)
        res[name] = dict(n=len(y), auroc=float(auroc(y, p)), base=float(y.mean()), n_band=[int((band == b).sum()) for b in range(3)],
                         raised=[float(y[band == b].mean()) if (band == b).any() else None for b in range(3)])
    os.makedirs(os.path.join(ROOT, "eval_steps"), exist_ok=True)
    json.dump(res, open(os.path.join(ROOT, "eval_steps", "prior_tier.json"), "w"), indent=1); print(json.dumps(res, indent=1))
