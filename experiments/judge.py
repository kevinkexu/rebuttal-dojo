"""Evaluation 1: precedent retrieval metrics.

Stages:  python judge.py classify   -> gpt-6.2-sol assigns a concern type to every sampled query paragraph (cross-model truth for Type@5)
         python judge.py judge --backend gpt|deepseek --n-queries 300 [--subset 100]
         python judge.py score               -> nDCG@5 (primary), P@5, MRR@5 (relevance>=1), latency, per set
TREC-style pooling: top-5 of every method are merged, de-duplicated, shuffled and judged blind (0/1/2) by a model that is NOT the qwen tagger.
"""
import os, sys, json, random, argparse, collections, re
import numpy as np
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dojo"))
from llm import chat_many, parse_json, ROOT

DATA = os.path.join(ROOT, "data"); RES = os.path.join(ROOT, "results"); JD = os.path.join(ROOT, "judge"); os.makedirs(JD, exist_ok=True)
METHODS = ["random", "bm25", "dense", "hybrid", "hybrid_rerank"]
QF = "query_para"
TYPES = ["weak_or_unfair_baselines", "missing_baselines", "small_or_insignificant_gain", "missing_ablation", "insufficient_experiments_or_scale",
         "limited_benchmarks_or_generalization", "novelty_incremental", "theory_rigor_or_strong_assumptions", "narrow_scope_or_applicability",
         "efficiency_or_cost", "reproducibility_or_missing_details", "evaluation_protocol_or_metric", "data_contamination_or_leakage",
         "statistical_significance_or_variance", "llm_judge_or_human_eval_reliability", "missing_related_work", "clarity_or_writing",
         "unclear_motivation", "limitations_or_ethics", "other"]

def load_jsonl(p): return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]

def select_queries(sname, n):
    tests = load_jsonl(os.path.join(DATA, f"test_{sname}.jsonl"))
    rng = random.Random(1); by = collections.defaultdict(list)
    for t in tests: by[t["query_type"]].append(t)
    out = []; types = sorted(by); i = 0
    for ty in types: rng.shuffle(by[ty])
    while len(out) < min(n, len(tests)):   # round-robin over qwen types => stratified by the 20 classes
        ty = types[i % len(types)]
        if by[ty]: out.append(by[ty].pop())
        i += 1
        if not any(by.values()): break
    return out

CLS_SYS = ("Classify the main criticism in the review paragraph into exactly one of these types: " + ", ".join(TYPES) +
           ". Reply with JSON only: {\"type\": \"<one of the types>\"}.")

JUDGE_SYS = ("You judge whether a precedent from a past accepted paper would help an author who received the reviewer paragraph below. "
             "Score 0 = unrelated or a different kind of issue. 1 = same broad area, but the precedent's concern or response would transfer poorly. "
             "2 = essentially the same concern, and the precedent's response could be adapted directly. Judge only the relation between the paragraph "
             "and the precedent's concern and response. Reply with JSON only: {\"score\": 0|1|2}.")

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("stage"); ap.add_argument("--backend", default="gpt"); ap.add_argument("--n-queries", type=int, default=300)
    ap.add_argument("--subset", type=int, default=0); ap.add_argument("--sets", nargs="+", default=["T1", "T2"]); ap.add_argument("--workers", type=int, default=16)
    a = ap.parse_args()
    units = {u["uid"]: u for u in load_jsonl(os.path.join(DATA, "index_units.jsonl"))}
    if a.stage == "classify":
        for s in a.sets:
            qs = select_queries(s, a.n_queries); outp = os.path.join(JD, f"qtype_{s}.json")
            msgs = [[{"role": "system", "content": CLS_SYS}, {"role": "user", "content": q[QF][:3000]}] for q in qs]
            res = chat_many("gpt", msgs, workers=a.workers, max_tokens=60)
            d = {q["tid"]: (parse_json(r) or {}).get("type") for q, r in zip(qs, res)}
            json.dump(d, open(outp, "w"), indent=0); print(s, "classified", sum(1 for v in d.values() if v in TYPES), "/", len(d))
    elif a.stage == "judge":
        for s in a.sets:
            qs = select_queries(s, a.n_queries)
            if a.subset: qs = qs[: a.subset]
            runs = {m: {r["tid"]: r for r in load_jsonl(os.path.join(RES, f"{s}__{QF}__{m}.jsonl"))} for m in METHODS}
            pairs = []
            for q in qs:
                pool = sorted({u for m in METHODS for u in runs[m][q["tid"]]["uids"][:5]})
                random.Random(q["tid"]).shuffle(pool)
                pairs += [(q, u) for u in pool]
            msgs = []
            for q, u in pairs:
                U = units[u]
                msgs.append([{"role": "system", "content": JUDGE_SYS},
                             {"role": "user", "content": f"Reviewer paragraph:\n{q[QF][:2500]}\n\nPrecedent concern: {U['concern']}\nPrecedent authors' response: {U['response']}\nScore (0/1/2)?"}])
            res = chat_many(a.backend, msgs, workers=a.workers, max_tokens=40)
            out = {f"{q['tid']}||{u}": (parse_json(r) or {}).get("score") for (q, u), r in zip(pairs, res)}
            json.dump(out, open(os.path.join(JD, f"judge_{s}_{a.backend}.json"), "w")); print(s, a.backend, "judged", len(out), "bad", sum(1 for v in out.values() if v not in (0, 1, 2)))
    elif a.stage == "score":
        rows = []
        for s in a.sets:
            qs = {q["tid"]: q for q in select_queries(s, a.n_queries)}
            runs = {m: {r["tid"]: r for r in load_jsonl(os.path.join(RES, f"{s}__{QF}__{m}.jsonl"))} for m in METHODS}
            full = {m: {r["tid"]: r for r in load_jsonl(os.path.join(RES, f"{s}__{QF}__{m}.jsonl"))} for m in METHODS}
            jp = os.path.join(JD, f"judge_{s}_gpt.json"); J = json.load(open(jp)) if os.path.exists(jp) else {}
            qt = json.load(open(os.path.join(JD, f"qtype_{s}.json"))) if os.path.exists(os.path.join(JD, f"qtype_{s}.json")) else {}
            # nDCG@5 only on queries whose whole pool (top-5 of every method) was judged, so every method is scored on the same queries
            valid = set()
            for tid in qs:
                pool = {u for m in METHODS for u in runs[m][tid]["uids"][:5]}
                if J and all(J.get(f"{tid}||{u}") in (0, 1, 2) for u in pool): valid.add(tid)
            dcg = lambda xs: sum(x / np.log2(i + 2) for i, x in enumerate(xs))   # linear gain, as trec_eval / pytrec_eval ndcg_cut used by BEIR
            for m in METHODS:
                nd, p5, mrr, lat = [], [], [], []
                for tid, q in qs.items():
                    top = runs[m][tid]["uids"][:5]
                    if tid in valid:
                        g = [J[f"{tid}||{u}"] for u in top]
                        allg = sorted([J[k] for k in J if k.startswith(tid + "||")], reverse=True)[:5]
                        idcg = dcg(allg)
                        nd.append(dcg(g) / idcg if idcg > 0 else 0.0)
                        p5.append(np.mean([x >= 1 for x in g]))
                        hit = [i for i, x in enumerate(g) if x >= 1]; mrr.append(1 / (hit[0] + 1) if hit else 0.0)
                    lat.append(runs[m][tid]["latency_ms"])
                rows.append(dict(set=s, method=m, nq=len(qs), n_valid_pool=len(valid), ndcg5=float(np.mean(nd)) if nd else None,
                                 p5=float(np.mean(p5)) if p5 else None, mrr5=float(np.mean(mrr)) if mrr else None, latency_ms=float(np.mean(lat))))
            # judge agreement between gpt and deepseek
            dp = os.path.join(JD, f"judge_{s}_deepseek.json")
            if os.path.exists(dp) and J:
                D = json.load(open(dp)); ks = [k for k in D if D[k] in (0, 1, 2) and J.get(k) in (0, 1, 2)]
                if ks:
                    x = np.array([J[k] for k in ks]); y = np.array([D[k] for k in ks]); po = (x == y).mean()
                    pe = sum((x == c).mean() * (y == c).mean() for c in (0, 1, 2)); kappa = (po - pe) / (1 - pe) if pe < 1 else 1
                    rows.append(dict(set=s, method="judge_agreement", n=len(ks), kappa=float(kappa), agree=float(po)))
        for r in rows: print(json.dumps(r))
        json.dump(rows, open(os.path.join(ROOT, "eval1_scores.json"), "w"), indent=1)

if __name__ == "__main__":
    main()
