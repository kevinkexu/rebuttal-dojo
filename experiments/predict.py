"""Run the reviewer-agent prediction configs. Usage:
python predict.py --backend qwen4max --sets T1 T2 --configs B_zero B_hybrid_rerank ... --workers 16 [--limit N]
Reads data/test_<set>.jsonl, results/<set>__<qfield>__<method>.jsonl (retrieval); writes preds/<set>__<backend>__<config>.jsonl.
A row is only written when every model call behind it succeeded and parsed (so a rerun retries the failures); each row carries a
fingerprint of backend model, prompts, thinking flag and retrieval query field, and a changed fingerprint recomputes the row.
"""
import os, sys, json, argparse, random, collections, time, hashlib
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dojo"))
from llm import chat_many, parse_json, ROOT, model_id, safe_backend
from agents import reviewer_messages, ac_messages, prob, PERSONAS
from retrieve import dup_papers

DATA = os.path.join(ROOT, "data"); RES = os.path.join(ROOT, "results"); PRED = os.path.join(ROOT, "preds"); os.makedirs(PRED, exist_ok=True)
K_PREC = 5
QF = "review_weak"

def load_jsonl(p): return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]

CONFIGS = {  # name -> (setting, retriever or None, with_outcome, mode)
    "A_zero": ("A", None, True, "single"), "A_hybrid_rerank": ("A", "hybrid_rerank", True, "single"),
    "B_zero": ("B", None, True, "single"),
    "B_random_matched": ("B", "random_matched", True, "single"),
    "B_bm25": ("B", "bm25", True, "single"), "B_dense": ("B", "dense", True, "single"),
    "B_hybrid": ("B", "hybrid", True, "single"), "B_hybrid_rerank": ("B", "hybrid_rerank", True, "single"),
    "B_hr_masked": ("B", "hybrid_rerank", False, "single"),
    "B_hr_sc3": ("B", "hybrid_rerank", True, "sc3"),
    "B_zero_sc3": ("B", None, True, "sc3"),
    "B_panel_noprec": ("B", None, True, "panel"), "B_panel_hr": ("B", "hybrid_rerank", True, "panel"),
    "B_hr_sc4": ("B", "hybrid_rerank", True, "sc4"), "B_homog_ac_hr": ("B", "hybrid_rerank", True, "homog_ac"),
    "B_panel_ac_noprec": ("B", None, True, "panel_ac"), "B_panel_ac_hr": ("B", "hybrid_rerank", True, "panel_ac"),
}

def fingerprint(backend, think, cname):
    src = open(os.path.join(os.path.dirname(__file__), "..", "dojo", "agents.py"), encoding="utf-8").read()
    return hashlib.sha256(json.dumps([backend, model_id(backend), int(think), QF, K_PREC, cname, src]).encode()).hexdigest()[:16]

def preflight(a, tests_by_set):
    """Everything a config needs must exist before the first model call is paid for."""
    for sname, tests in tests_by_set.items():
        for cname in a.configs:
            retr = CONFIGS[cname][1]
            if not retr: continue
            f = "hybrid_rerank" if retr == "random_matched" else retr
            p = os.path.join(RES, f"{sname}__{QF}__{f}.jsonl")
            if not os.path.exists(p): sys.exit(f"missing retrieval file {p} (needed by {cname})")
            have = {r["tid"] for r in load_jsonl(p)}
            miss = [t["tid"] for t in tests if t["tid"] not in have]
            if miss: sys.exit(f"{p} lacks {len(miss)} test ids (e.g. {miss[0]}) needed by {cname}")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", required=True); ap.add_argument("--sets", nargs="+", default=["T1", "T2"])
    ap.add_argument("--configs", nargs="+", default=list(CONFIGS)); ap.add_argument("--workers", type=int, default=16)
    ap.add_argument("--limit", type=int, default=0); ap.add_argument("--think", type=int, default=0)
    a = ap.parse_args()
    units = {u["uid"]: u for u in load_jsonl(os.path.join(DATA, "index_units.jsonl"))}
    tests_by_set = {s: (load_jsonl(os.path.join(DATA, f"test_{s}.jsonl"))[: a.limit or None]) for s in a.sets}
    preflight(a, tests_by_set)
    allu = list(units.values())
    for sname in a.sets:
        tests = tests_by_set[sname]
        dups = None
        for cname in a.configs:
            setting, retr, with_out, mode = CONFIGS[cname]
            fp = fingerprint(a.backend, a.think, cname)
            outp = os.path.join(PRED, f"{sname}__{safe_backend(a.backend)}__{cname}.jsonl")
            done = {}
            if os.path.exists(outp): done = {r["tid"]: r for r in load_jsonl(outp) if r.get("fp") == fp and r.get("prob") is not None}
            todo = [t for t in tests if t["tid"] not in done]
            if not todo: print(sname, cname, "cached", flush=True); continue
            precs = {}
            if retr == "random_matched":
                if dups is None: dups = dup_papers(allu, tests)
                ref = {r["tid"]: r for r in load_jsonl(os.path.join(RES, f"{sname}__{QF}__hybrid_rerank.jsonl"))}
                for t in todo:  # same exclusion as retrieval: own paper and near-duplicate papers never serve as precedent
                    bad = dups[t["paper"]] | {t["paper"]}
                    pool_r = [u for u in allu if u["paper"] not in bad and u.get("score_change") == "raised"]
                    pool_o = [u for u in allu if u["paper"] not in bad and u.get("score_change") != "raised"]
                    rng = random.Random(t["tid"]); n_r = sum(1 for x in ref[t["tid"]]["uids"][:K_PREC] if units[x].get("score_change") == "raised")
                    precs[t["tid"]] = rng.sample(pool_r, n_r) + rng.sample(pool_o, K_PREC - n_r)
            elif retr:
                ref = {r["tid"]: r for r in load_jsonl(os.path.join(RES, f"{sname}__{QF}__{retr}.jsonl"))}
                for t in todo: precs[t["tid"]] = [units[x] for x in ref[t["tid"]]["uids"][:K_PREC]]
            P = lambda t: precs.get(t["tid"], [])
            t0 = time.time(); outs = []
            kw = dict(workers=a.workers, max_tokens=300, think=bool(a.think))
            def mean_all(texts):  # a configuration is only complete when every member answered and parsed
                ps = [prob(x) for x in texts]
                return None if any(p is None for p in ps) else sum(ps) / len(ps)
            if mode == "single":
                texts = chat_many(a.backend, [reviewer_messages(t, setting, P(t), with_out) for t in todo], **kw)
                outs = [dict(prob=prob(x), raw=x) for x in texts]
            elif mode in ("sc3", "sc4"):
                n = 3 if mode == "sc3" else 4
                jobs = [(reviewer_messages(t, setting, P(t), with_out), s) for t in todo for s in range(n)]
                texts = chat_many(a.backend, jobs, temperature=0.7, **kw)
                for i in range(len(todo)):
                    outs.append(dict(prob=mean_all(texts[n * i: n * i + n]), raw=texts[n * i: n * i + n]))
            elif mode == "homog_ac":
                jobs = [(reviewer_messages(t, setting, P(t), with_out), s) for t in todo for s in range(3)]
                texts = chat_many(a.backend, jobs, temperature=0.7, **kw)
                panels = [dict(zip(["r1", "r2", "r3"], texts[3 * i: 3 * i + 3])) for i in range(len(todo))]
                ok = [all(prob(x) is not None for x in pn.values()) for pn in panels]
                ac = chat_many(a.backend, [ac_messages(t, pn, P(t), with_out) if k else None for t, pn, k in zip(todo, panels, ok)], **kw) if any(ok) else [None] * len(todo)
                for pn, x, k in zip(panels, ac, ok): outs.append(dict(prob=prob(x) if k else None, raw=dict(panel=pn, ac=x)))
            else:  # panel / panel_ac
                jobs = [reviewer_messages(t, setting, P(t), with_out, persona=p) for t in todo for p in PERSONAS]
                texts = chat_many(a.backend, jobs, **kw)
                panels = [dict(zip(PERSONAS, texts[3 * i: 3 * i + 3])) for i in range(len(todo))]
                if mode == "panel":
                    for pn in panels: outs.append(dict(prob=mean_all(list(pn.values())), raw=pn))
                else:
                    ok = [all(prob(x) is not None for x in pn.values()) for pn in panels]
                    jobs2 = [ac_messages(t, pn, P(t), with_out) for t, pn, k in zip(todo, panels, ok) if k]
                    ac_it = iter(chat_many(a.backend, jobs2, **kw) if jobs2 else [])
                    for pn, k in zip(panels, ok):
                        x = next(ac_it) if k else None
                        outs.append(dict(prob=prob(x) if k else None, raw=dict(panel=pn, ac=x)))
            good = 0
            with open(outp, "a", encoding="utf-8") as f:
                for t, o in zip(todo, outs):
                    if o["prob"] is None: continue
                    good += 1
                    f.write(json.dumps(dict(tid=t["tid"], label=t["label"], fp=fp, **o), ensure_ascii=False) + "\n")
            print(sname, a.backend, cname, f"n={len(todo)} written={good} failed={len(todo)-good} {time.time()-t0:.0f}s", flush=True)

if __name__ == "__main__":
    main()
