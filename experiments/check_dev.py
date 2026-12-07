"""Choose the design of the draft checker on DEV reviews only (judge: gpt-6-astra), never on the test reviews.

  python check_dev.py build --n 120     concerns of DEV reviews, then the baseline and the candidate checkers
  python check_dev.py judge             one judge call per review
  python check_dev.py report
All candidates use the class definitions of check_baselines.DEFS.
"""
import os, sys, json, random, argparse
import numpy as np
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dojo"))
from llm import chat, parse_json, ROOT
from check_baselines import ask, DEFS, STATUS
from judge_check import J_SYS, codex_astra, kappa, f1, ORD, load_jsonl
from quotes import found

OUT = os.path.join(ROOT, "check_dev"); os.makedirs(OUT, exist_ok=True)
BK = "local:Qwen/Qwen4-35B-A3B"

QUOTE_SYS = ("You are given one concern from a peer review and the authors' reply. First copy, word for word, the passage of the reply that answers the concern best "
             "(an empty string if there is none). Then decide whether the reply answers the concern. " + DEFS +
             " Reply with JSON only: {\"quote\": \"...\", \"status\": \"resolved\" or \"partial\" or \"unresolved\"}.")
from diagnose import CHECK_SYS as PARTS_SYS
BATCH_SYS = ("You are given the numbered concerns of one peer review and the authors' reply. For every concern copy, word for word, the passage of the reply that answers it best "
             "(an empty string if there is none), then decide whether the reply answers the concern. " + DEFS +
             " Judge each concern on its own. Reply with JSON only: {\"checks\": [{\"concern\": <number>, \"quote\": \"...\", \"status\": \"resolved\" or \"partial\" or \"unresolved\"}]}.")

def _st(v): return v if v in STATUS else None

def quote_one(concern, reply):
    d = parse_json(chat(BK, [{"role": "system", "content": QUOTE_SYS}, {"role": "user", "content": f"=== Concern ===\n{concern}\n\n=== Authors' reply ===\n{reply[:12000]}"}], max_tokens=500)) or {}
    return dict(status=_st(d.get("status")), quotes=[str(d.get("quote") or "")])

def parts_one(concern, reply):
    d = parse_json(chat(BK, [{"role": "system", "content": PARTS_SYS}, {"role": "user", "content": f"=== Concern ===\n{concern}\n\n=== Authors' reply ===\n{reply[:12000]}"}], max_tokens=900)) or {}
    asks = [a for a in (d.get("asks") or []) if isinstance(a, dict)]
    return dict(status=_st(d.get("status")), quotes=[str(a.get("quote") or "") for a in asks])

def batch(concerns, reply):
    u = "=== Concerns ===\n" + "\n".join(f"{i+1}. {c}" for i, c in enumerate(concerns)) + f"\n\n=== Authors' reply ===\n{reply[:12000]}"
    d = parse_json(chat(BK, [{"role": "system", "content": BATCH_SYS}, {"role": "user", "content": u}], max_tokens=3000)) or {}
    out = [dict(status=None, quotes=[""]) for _ in concerns]
    for c in d.get("checks", []):
        try: i = int(c.get("concern")) - 1
        except Exception: continue
        if 0 <= i < len(out): out[i] = dict(status=_st(c.get("status")), quotes=[str(c.get("quote") or "")])
    return out

def build(a):
    import pipeline as P
    R = [r for r in load_jsonl(os.path.join(ROOT, "data", "test_DEV.jsonl")) if len(r["author_response"]) >= 500]
    rows = random.Random(5).sample(R, a.n)
    with ThreadPoolExecutor(16) as ex:
        pool = list(ex.map(lambda r: dict(tid=r["tid"], reply=r["author_response"], concerns=[c["query"] for c in P.parse_concerns(BK, r["review_text"])]), rows))
    jobs = [(p, i) for p in pool for i in range(len(p["concerns"]))]
    with ThreadPoolExecutor(a.workers) as ex:
        zero = list(ex.map(lambda j: ask(BK, j[0]["concerns"][j[1]], j[0]["reply"], False), jobs))
        quote = list(ex.map(lambda j: quote_one(j[0]["concerns"][j[1]], j[0]["reply"]), jobs))
        parts = list(ex.map(lambda j: parts_one(j[0]["concerns"][j[1]], j[0]["reply"]), jobs))
        bat = list(ex.map(lambda p: batch(p["concerns"], p["reply"]), pool))
    for p, b in zip(pool, bat):
        p["batch"] = b
        for k in ("zero", "quote", "parts"): p[k] = [None] * len(p["concerns"])
    for (p, i), z, q, s in zip(jobs, zero, quote, parts): p["zero"][i] = z; p["quote"][i] = q; p["parts"][i] = s
    json.dump(pool, open(os.path.join(OUT, "pool.json"), "w"), ensure_ascii=False)
    print("reviews", len(pool), "concerns", len(jobs))

def judge(a):
    g = codex_astra(); pool = json.load(open(os.path.join(OUT, "pool.json"), encoding="utf-8"))
    path = os.path.join(OUT, "judge.json"); done = json.load(open(path)) if os.path.exists(path) else {}
    def one(p):
        u = "=== Concerns ===\n" + "\n".join(f"{i+1}. {c}" for i, c in enumerate(p["concerns"])) + f"\n\n=== Authors' reply ===\n{p['reply'][:12000]}"
        try: d = parse_json(g.chat([{"role": "system", "content": J_SYS}, {"role": "user", "content": u}], project="rebuttal-dojo-judge")) or {}
        except Exception as e: print("fail", p["tid"], repr(e)[:200], flush=True); return p["tid"], None
        out = [None] * len(p["concerns"])
        for c in d.get("checks", []):
            try: i = int(c["concern"]) - 1
            except Exception: continue
            if 0 <= i < len(out) and c.get("status") in STATUS: out[i] = c["status"]
        return p["tid"], out
    todo = [p for p in pool if p["tid"] not in done]
    with ThreadPoolExecutor(a.workers) as ex:
        for n, (tid, v) in enumerate(ex.map(one, todo)):
            if v is not None: done[tid] = v
            if n % 20 == 0: json.dump(done, open(path, "w")); print(n + 1, "/", len(todo), flush=True)
    json.dump(done, open(path, "w")); print("judged reviews", len(done), "of", len(pool))

def decide(x, reply, rule):
    """Status of one candidate answer. rule: keep (never change it), demote (a claim of coverage without a found quote becomes partial or unresolved)."""
    st = x["status"] or "unresolved"
    if rule != "keep" and st != "unresolved" and not any(found(q, reply) for q in x["quotes"]):
        return "partial" if rule == "partial" else "unresolved"
    return st

def report(a):
    pool = json.load(open(os.path.join(OUT, "pool.json"), encoding="utf-8")); J = json.load(open(os.path.join(OUT, "judge.json")))
    rows = [(p, i) for p in pool if p["tid"] in J for i in range(len(p["concerns"])) if J[p["tid"]][i]]
    gold = np.array([ORD[J[p["tid"]][i]] for p, i in rows])
    def line(name, pred):
        pred = np.array([ORD.get(v, 0) for v in pred])
        print(f"{name:16s} acc {100*(pred == gold).mean():5.1f}  macroF1 {100*f1(gold, pred):5.1f}  kappa {kappa(gold, pred):.3f}")
    print("concerns", len(rows))
    line("zero (baseline)", [p["zero"][i] for p, i in rows])
    for m in ("quote", "parts", "batch"):
        for rule in ("keep", "partial", "unresolved"):
            line(f"{m} / {rule}", [decide(p[m][i], p["reply"], rule) for p, i in rows])
        claimed = [(p, i) for p, i in rows if (p[m][i]["status"] or "unresolved") != "unresolved"]
        print(f"   {m}: a quote is found for {100*np.mean([any(found(q, p['reply']) for q in p[m][i]['quotes']) for p, i in claimed]):.1f}% of {len(claimed)} claims of coverage")

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("stage", choices=["build", "judge", "report"])
    ap.add_argument("--n", type=int, default=120); ap.add_argument("--workers", type=int, default=32)
    a = ap.parse_args(); globals()[a.stage](a)
