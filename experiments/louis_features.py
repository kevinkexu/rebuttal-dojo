"""Text features of Louis et al. (arXiv 2606.22166), re-implemented on our inputs.

Theirs: an LLM marks which of 44 present/absent features hold for an exchange (feature ids shuffled per request, outcome hidden), then an
L2 logistic regression with balanced class weights on standardised inputs. Labels below are copied from their Table A10.
What differs here: the paper prints labels only, so the prompt is ours; the rater is our
backend, not Gemini Flash 3.0; the input stops before the reviewer's first reply (theirs includes later follow-ups); and their score and
timing inputs are left out, keeping reply length and feature count.
  python louis_features.py run --backend local:Qwen/Qwen4-35B-A3B --workers 48
"""
import os, sys, json, math, random, argparse, hashlib
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import roc_auc_score
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dojo"))
from llm import chat_many, parse_json, ROOT, REPLY_MAX, REVIEW_MAX

DATA = os.path.join(ROOT, "data"); PRED = os.path.join(ROOT, "preds"); FD = os.path.join(ROOT, "feats")
SETS = ("TRAIN", "T1", "T2")
LABELS = [
    "Structured, point-by-point response format", "Non-defensive, respectful, collaborative tone", "Respectful opening / appreciation toward the reviewer",
    "The rebuttal signals sincere engagement through detailed responses, length, added appendix content, or extensive explanation",
    "Methodological detail and reproducibility clarification", "Concrete empirical evidence tied to reviewer concerns", "Baseline completion / comparator strengthening",
    "Demonstrating understanding and acknowledging valid points before responding", "Comprehensive concern coverage", "Explicit cross-references to figures, tables, and sections by number",
    "Ablation studies showing component-level impact", "Proactive and honest limitation acknowledgment", "Explicit manuscript revision signaling", "Supplementary material and new visual evidence",
    "Explaining novelty and broader impact", "Conceptual explanations alongside empirical results", "Clarification-oriented response strategy", "Concerns-addressed checklist or summary",
    "Rewriting and simplifying for clarity", "Theoretical or mathematical grounding", "Active dialogue and continued engagement", "Concrete revision commitments",
    "Going beyond the explicit ask and anticipating follow-ups", "Defensive or dismissive tone", "Superficial or partial addressal of reviewer concerns", "Missing reproducibility details",
    "Missing or insufficient baseline comparisons", "Lack of quantitative/empirical evidence in rebuttal", "No new requested experiments / analyses / ablations / reviewer would-have-liked checks",
    "Vague future-oriented promises instead of concrete commitments", "Narrow or insufficient evaluation scope", "Incomplete empirical coverage even after rebuttal additions",
    "Unresolved quality-of-execution concerns, methodological or experimental design issues that additional experiments do not fix", "Silent acceptance of limitations with no mitigation",
    "Lack of structured rebuttal format, no explicit rebuttal section, no clear author-response markers, no point-by-point Q&A quoting the reviewer", "Weak novelty justification",
    "Brevity or low-effort rebuttal", "Section-referencing or paper-rephrasing instead of real clarification", "Inadequate explanation or persistent clarity issues",
    "Marginal quantitative improvements", "Presentation or notation overload that worsens clarity", "Vague or insufficient technical explanation",
    "No explicit commitment to revise or improve the paper", "Surfacing a previously unnoticed problem without proactive framing"]
IDS = ["F%02d" % (i + 1) for i in range(len(LABELS))]
assert len(LABELS) == 44

def load_jsonl(p): return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]

def messages(r):
    order = list(range(44)); random.Random(int(hashlib.sha256(r["tid"].encode()).hexdigest()[:8], 16)).shuffle(order)
    sys_ = ("You are given a peer review and the authors' rebuttal, and a list of features of rebuttal exchanges. Decide which features are present in this exchange. "
            "Use only the ids in the list. Reply with JSON only: {\"present\": [\"F..\", ...]}.\n\nFeatures:\n" + "\n".join(f"{IDS[i]}: {LABELS[i]}" for i in order))
    return [{"role": "system", "content": sys_}, {"role": "user", "content": f"=== Initial review ===\n{r['review_text'][:REVIEW_MAX]}\n\n=== Authors' rebuttal ===\n{r['author_response'][:REPLY_MAX]}\n\nReturn the JSON now."}]

def run(backend, workers):
    X, rows = {}, {}
    for s in SETS:
        R = load_jsonl(os.path.join(DATA, f"test_{s}.jsonl"))
        res = chat_many(backend, [messages(r) for r in R], workers=workers, max_tokens=500)
        keep, feats = [], []
        for r, x in zip(R, res):
            d = parse_json(x) if x else None
            if not d or not isinstance(d.get("present"), list): continue
            on = set(str(i) for i in d["present"]) & set(IDS)
            keep.append(r); feats.append([float(i in on) for i in IDS] + [math.log1p(len(r["author_response"].split())), float(len(on))])
        rows[s] = keep; X[s] = np.array(feats)
        print(s, len(keep), "of", len(R), "mean features present", round(float(X[s][:, :44].sum(1).mean()), 1), flush=True)
        json.dump({r["tid"]: f for r, f in zip(keep, feats)}, open(os.path.join(FD, f"louis44_{s}.json"), "w"))
    y = {s: np.array([int(r["label"] == "raised") for r in rows[s]]) for s in SETS}
    sc = StandardScaler().fit(X["TRAIN"]); clf = LogisticRegression(class_weight="balanced", max_iter=3000).fit(sc.transform(X["TRAIN"]), y["TRAIN"])
    # balanced weights match their setting; shift the intercept back so the probabilities are on the natural base rate for the Brier score
    q = float(y["TRAIN"].mean()); shift = math.log(q / (1 - q))
    for s in ("T1", "T2"):
        z = clf.decision_function(sc.transform(X[s])) + shift; p = 1 / (1 + np.exp(-z))
        # a row whose rating did not parse gets the training base rate, so every method is scored on the same reviewers
        allr = load_jsonl(os.path.join(DATA, f"test_{s}.jsonl")); got = {r["tid"]: float(v) for r, v in zip(rows[s], p)}
        pa = np.array([got.get(r["tid"], q) for r in allr]); ya = np.array([int(r["label"] == "raised") for r in allr])
        with open(os.path.join(PRED, f"{s}__baseline__louis44.jsonl"), "w") as f:
            for r, v in zip(allr, pa): f.write(json.dumps(dict(tid=r["tid"], prob=float(v))) + "\n")
        print(s, "AUROC %.1f  Brier %.1f  n %d (unparsed %d)" % (100 * roc_auc_score(ya, pa), 100 * float(np.mean((pa - ya) ** 2)), len(ya), len(allr) - len(got)))

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("stage"); ap.add_argument("--backend", required=True); ap.add_argument("--workers", type=int, default=48); a = ap.parse_args()
    run(a.backend, a.workers)
