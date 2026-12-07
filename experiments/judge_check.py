"""The draft check against an LLM judge from another model family (gpt-6-astra through Codex), validated on a small human sample.

  python judge_check.py build   --per-set 150 --must items_d.json   concerns + the three methods (local backend)
  python judge_check.py judge   --workers 8                         one judge call per review, blind to every method
  python judge_check.py report  [--human export.json --key key_d_PRIVATE.json]
The judge never sees a method's answer. The reviews of the human sample (--must) are always in the pool.
"""
import os, sys, json, random, argparse, collections
import numpy as np
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dojo"))
from llm import ROOT, parse_json, REPLY_MAX
from check_baselines import ask, DEFS, STATUS

OUT = os.path.join(ROOT, "judge_check"); os.makedirs(OUT, exist_ok=True)
JUDGE_MODEL = "gpt-6-astra"
METHODS = (("zero", "Direct prompt"), ("few", "Direct prompt, 3 examples"), ("ours", "Quote-grounded check (ours)"))
J_SYS = ("You are an expert area chair. You are given the numbered concerns of one peer review and the authors' reply. For every concern decide whether the reply answers it. " + DEFS +
         " Judge each concern on its own. Reply with JSON only: {\"checks\": [{\"concern\": <number>, \"status\": \"resolved\" or \"partial\" or \"unresolved\"}]}.")

def load_jsonl(p): return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]

def build(a):
    import pipeline as P, diagnose as O
    must = {x["g"] for x in json.load(open(a.must, encoding="utf-8"))} if a.must else set()
    rows = []
    for s in ("T1", "T2"):
        R = [r for r in load_jsonl(os.path.join(ROOT, "data", f"test_{s}.jsonl")) if len(r["author_response"]) >= 500]
        have = [r for r in R if r["tid"] in must]; rest = [r for r in R if r["tid"] not in must]
        rows += [dict(r, set=s) for r in have + random.Random(11).sample(rest, a.per_set - len(have))]
    def one(r):
        cs = P.parse_concerns(a.backend, r["review_text"]); ch = O.check(a.backend, r["review_text"], r["author_response"], cs)
        return dict(tid=r["tid"], set=r["set"], paper=r["paper"], reply=r["author_response"], concerns=[c["query"] for c in cs], ours=[c["status"] for c in ch])
    with ThreadPoolExecutor(16) as ex: pool = list(ex.map(one, rows))
    jobs = [(p, i, few) for p in pool for i in range(len(p["concerns"])) for few in (False, True)]
    with ThreadPoolExecutor(a.workers) as ex: ans = list(ex.map(lambda j: ask(a.backend, j[0]["concerns"][j[1]], j[0]["reply"], j[2]), jobs))
    for p in pool: p["zero"] = [None] * len(p["concerns"]); p["few"] = [None] * len(p["concerns"])
    for (p, i, few), v in zip(jobs, ans): p["few" if few else "zero"][i] = v
    json.dump(dict(backend=a.backend, pool=pool), open(os.path.join(OUT, "pool.json"), "w"), ensure_ascii=False)
    print("reviews", len(pool), "concerns", sum(len(p["concerns"]) for p in pool))

def recheck(a):
    """Only the checker changes: same reviews, same concerns, same baseline answers and judge labels. The first pool is kept beside it."""
    import diagnose as O, shutil
    path = os.path.join(OUT, "pool.json")
    if not os.path.exists(os.path.join(OUT, "pool_v1.json")): shutil.copy(path, os.path.join(OUT, "pool_v1.json"))
    d = json.load(open(path, encoding="utf-8"))
    def one(p): p["ours"] = [c["status"] for c in O.check(d["backend"], "", p["reply"], [dict(query=q) for q in p["concerns"]])]
    with ThreadPoolExecutor(16) as ex: list(ex.map(one, d["pool"]))
    json.dump(d, open(path, "w"), ensure_ascii=False)
    print("rechecked", len(d["pool"]), "reviews")

def refresh(a):
    """The pool was built from replies cut at 7,000 characters. Same reviews and concerns, whole replies: all three methods are run again,
    and the judge labels of every review whose reply changed are dropped so that `judge` labels it again."""
    import diagnose as O
    path = os.path.join(OUT, "pool.json"); jpath = os.path.join(OUT, "judge.json")
    d = json.load(open(path, encoding="utf-8"))
    R = {r["tid"]: r for s in ("T1", "T2") for r in load_jsonl(os.path.join(ROOT, "data", f"test_{s}.jsonl"))}
    changed = set()
    for p in d["pool"]:
        new = R[p["tid"]]["author_response"]
        if new != p["reply"]:
            assert new.startswith(p["reply"]), p["tid"]; p["reply"] = new; changed.add(p["tid"])
    J = json.load(open(jpath)); json.dump({t: v for t, v in J.items() if t not in changed}, open(jpath, "w"))
    def one(p): p["ours"] = [c["status"] for c in O.check(d["backend"], "", p["reply"], [dict(query=q) for q in p["concerns"]])]
    with ThreadPoolExecutor(16) as ex: list(ex.map(one, d["pool"]))
    jobs = [(p, i, few) for p in d["pool"] for i in range(len(p["concerns"])) for few in (False, True)]
    with ThreadPoolExecutor(a.workers) as ex: ans = list(ex.map(lambda j: ask(d["backend"], j[0]["concerns"][j[1]], j[0]["reply"], j[2]), jobs))
    for (p, i, few), v in zip(jobs, ans): p["few" if few else "zero"][i] = v
    json.dump(d, open(path, "w"), ensure_ascii=False)
    print("reviews", len(d["pool"]), "with a longer reply", len(changed), "judge labels kept", len(J) - len(changed))

def codex_astra():
    """gpt_call is pinned to another model; point this process (and only this process) at the judge model, with its own catalog file."""
    sys.path.insert(0, os.environ.get("GPT_CALL_ROOT", os.path.expanduser("~/projects/codex-gpt-call")))
    import gpt_call as g
    g.MODEL = JUDGE_MODEL
    g.CATALOG = g.CATALOG.with_name("catalog-" + JUDGE_MODEL + ".json")
    if not g.CATALOG.exists(): g.make_catalog(model=JUDGE_MODEL)
    d = list(g.codex_cmd.__defaults__); d[0] = JUDGE_MODEL; g.codex_cmd.__defaults__ = tuple(d)
    cmd = g.codex_cmd(g.CATALOG, "medium")
    assert cmd[cmd.index("-m") + 1] == JUDGE_MODEL, cmd
    return g

def judge(a):
    g = codex_astra(); pool = json.load(open(os.path.join(OUT, "pool.json"), encoding="utf-8"))["pool"]
    path = os.path.join(OUT, "judge.json"); done = json.load(open(path)) if os.path.exists(path) else {}
    todo = [p for p in pool if p["tid"] not in done][: a.limit or None]
    def one(p):
        u = "=== Concerns ===\n" + "\n".join(f"{i+1}. {c}" for i, c in enumerate(p["concerns"])) + f"\n\n=== Authors' reply ===\n{p['reply'][:REPLY_MAX]}"
        try: d = parse_json(g.chat([{"role": "system", "content": J_SYS}, {"role": "user", "content": u}], project="rebuttal-dojo-judge")) or {}
        except Exception as e: print("fail", p["tid"], repr(e)[:200], flush=True); return p["tid"], None
        out = [None] * len(p["concerns"])
        for c in d.get("checks", []):
            try: i = int(c["concern"]) - 1
            except Exception: continue
            if 0 <= i < len(out) and c.get("status") in STATUS: out[i] = c["status"]
        return p["tid"], out
    with ThreadPoolExecutor(a.workers) as ex:
        for n, (tid, v) in enumerate(ex.map(one, todo)):
            if v is not None: done[tid] = v
            if n % 20 == 0: json.dump(done, open(path, "w")); print(n + 1, "/", len(todo), flush=True)
    json.dump(done, open(path, "w")); print("judged reviews", len(done), "of", len(pool))

ORD = {"unresolved": 0, "partial": 1, "resolved": 2}
def kappa(a, b):
    O = np.zeros((3, 3))
    for x, y in zip(a, b): O[x, y] += 1
    W = np.array([[(i - j) ** 2 / 4 for j in range(3)] for i in range(3)]); E = np.outer(O.sum(1), O.sum(0)) / O.sum()
    return 1 - (W * O).sum() / (W * E).sum()
def f1(gold, pred):
    out = []
    for c in range(3):
        tp = ((pred == c) & (gold == c)).sum(); out.append(2 * tp / max(1, (pred == c).sum() + (gold == c).sum()))
    return float(np.mean(out))

def report(a):
    P = json.load(open(os.path.join(OUT, "pool.json"), encoding="utf-8")); J = json.load(open(os.path.join(OUT, "judge.json")))
    rows = [(p["set"], p["paper"], p["tid"], i, ORD[J[p["tid"]][i]], {m: ORD.get(p[m][i], -1) for m, _ in METHODS})
            for p in P["pool"] if p["tid"] in J for i in range(len(p["concerns"])) if J[p["tid"]][i]]
    res = dict(judge=JUDGE_MODEL, backend=P["backend"], n_concerns=len(rows), n_reviews=len({r[2] for r in rows}))
    rng = np.random.default_rng(0)
    for s in ("T1", "T2", "all"):
        R = [r for r in rows if s in ("all", r[0])]; gold = np.array([r[4] for r in R])
        idx = collections.defaultdict(list)
        for k, r in enumerate(R): idx[r[1]].append(k)
        papers = sorted(idx); boots = [np.concatenate([idx[p] for p in rng.choice(papers, len(papers))]) for _ in range(1000)]
        pred = {m: np.array([r[5][m] for r in R]) for m, _ in METHODS}
        block = dict(n=len(R), judge_mix={k: float((gold == v).mean()) for k, v in ORD.items()})
        for m, _ in METHODS:
            ok = pred[m] == gold; q = np.where(pred[m] < 0, 1, pred[m])
            block[m] = dict(acc=float(ok.mean()), acc_ci=[float(np.percentile([ok[b].mean() for b in boots], x)) for x in (2.5, 97.5)], f1=f1(gold, pred[m]), kappa=float(kappa(q, gold)))
        for m in ("zero", "few"):
            d = (pred["ours"] == gold).astype(float) - (pred[m] == gold)
            block["ours-" + m] = dict(delta=float(d.mean()), ci=[float(np.percentile([d[b].mean() for b in boots], x)) for x in (2.5, 97.5)])
        res[s] = block
    cols = [(k, s) for k in ("acc", "f1", "kappa") for s in ("T1", "T2")]
    best = {c: max(("zero", "few", "ours"), key=lambda m: res[c[1]][m][c[0]]) for c in cols}
    def cell(m, c):
        v = res[c[1]][m][c[0]]; t = f"{v:.2f}" if c[0] == "kappa" else f"{100 * v:.1f}"
        return "\\textbf{%s}" % t if best[c] == m else t
    names = {"zero": "Per concern", "few": "Per concern, 3 examples", "ours": "\\dojo{} checker"}
    open(os.path.join(OUT, "tab_check.tex"), "w").write(" \\\\\n".join(" & ".join([names[m]] + [cell(m, c) for c in cols]) for m in names))
    if a.human:
        H = json.load(open(a.human, encoding="utf-8"))["answers"]; K = json.load(open(a.key, encoding="utf-8")); zh = {"没解决": 0, "部分": 1, "已解决": 2}
        by = {p["tid"]: p for p in P["pool"]}; h, j = [], []
        for iid, v in H.items():
            if iid not in K or "d1" not in v: continue
            k = K[iid]; p = by.get(k["tid"])
            if not p or k["tid"] not in J or not J[k["tid"]][k["concern"]]: continue
            h.append(zh[v["d1"]]); j.append(ORD[J[k["tid"]][k["concern"]]])
        res["human"] = dict(n=len(h), agree=float(np.mean([x == y for x, y in zip(h, j)])), kappa=float(kappa(h, j)))
    json.dump(res, open(os.path.join(OUT, "report.json"), "w"), indent=1); print(json.dumps(res, indent=1))

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("stage"); ap.add_argument("--per-set", type=int, default=150); ap.add_argument("--must"); ap.add_argument("--workers", type=int, default=32)
    ap.add_argument("--backend", default="local:Qwen/Qwen4-35B-A3B"); ap.add_argument("--limit", type=int, default=0); ap.add_argument("--human"); ap.add_argument("--key"); a = ap.parse_args()
    dict(build=build, recheck=recheck, refresh=refresh, judge=judge, report=report)[a.stage](a)
