"""A rough but sensible check for every step of the system that has no benchmark of its own. Judge: gpt-6-astra through Codex.

  python eval_steps.py parser  --n 100      concern parser on test reviews: precision, recall, type accuracy, verbatim spans
  python eval_steps.py labels  --n 100      random library units against their OpenReview thread (needs HF_TOKEN)
  python eval_steps.py coach               the coach on the 300 judged test reviews (needs the model server and the retrieval service)
  python eval_steps.py report
Concerns are the ones in judge_check/pool.json, with the type and span the parser gave in that same run (read back from the call cache).
"""
import os, sys, re, json, random, argparse
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dojo"))
from llm import ROOT, parse_json, _cache, _key
from judge_check import codex_astra, load_jsonl

OUT = os.path.join(ROOT, "eval_steps"); os.makedirs(OUT, exist_ok=True)
BK = "local:Qwen/Qwen4-35B-A3B"

PARSE_J = ("You check how well a tool split one peer review into separate criticisms. You get the review and the tool's numbered list, each with a type. "
           "For every item say: `real` = true if the review really raises this criticism, question or request (praise, summary and invented points are false); "
           "`duplicate_of` = the number of an earlier item that states the same point, else null; `type_ok` = true if the type is a reasonable single label for the item, "
           "given the list of types. Then list under `missed` every distinct criticism, question or request of the review that no item covers (a reason given for a "
           "criticism is not a separate one, and several small presentation remarks count as one). Reply with JSON only: "
           "{\"items\": [{\"n\": <number>, \"real\": true, \"duplicate_of\": null, \"type_ok\": true}], \"missed\": [\"...\"]}.")
LABEL_J = ("You check one entry of a library built from a peer-review discussion. You get the whole review thread and the entry: a concern, its type, a one-sentence "
           "summary of the authors' answer to it, and the answer strategies. Say: `concern_ok` = true if this reviewer raises this concern; `type_ok` = true if the type "
           "is a reasonable single label, given the list of types; `reply_ok` = true if the summary states what the authors answered, with no invented content or number; "
           "`strategies`: for each listed strategy true if the authors used it for this concern. Finally `decision`: from the reviewer's own words in the thread only, "
           "did this reviewer raise the score (`raised`), keep it (`unchanged`), lower it (`lowered`), or is it not said (`unknown`). Reply with JSON only: "
           "{\"concern_ok\": true, \"type_ok\": true, \"reply_ok\": true, \"strategies\": {\"<name>\": true}, \"decision\": \"raised\"}.")

def save(path, obj):
    json.dump(obj, open(path + ".tmp", "w")); os.replace(path + ".tmp", path)

def judge_all(path, jobs, workers):
    """jobs: [(key, system, user)]. Resumable; one judge call per job."""
    g = codex_astra(); done = json.load(open(path)) if os.path.exists(path) else {}
    def one(j):
        try: return j[0], parse_json(g.chat([{"role": "system", "content": j[1]}, {"role": "user", "content": j[2]}], project="rebuttal-dojo-judge"))
        except Exception as e: print("fail", j[0], repr(e)[:200], flush=True); return j[0], None
    todo = [j for j in jobs if j[0] not in done]
    with ThreadPoolExecutor(workers) as ex:
        for n, (k, v) in enumerate(ex.map(one, todo)):
            if v is not None: done[k] = v
            else: print("no answer", k, flush=True)
            if n % 10 == 0: save(path, done); print(n + 1, "/", len(todo), flush=True)
    save(path, done); print("judged", len([j for j in jobs if j[0] in done]), "of", len(jobs), flush=True)

def judged_pool():
    return json.load(open(os.path.join(ROOT, "judge_check", "pool.json"), encoding="utf-8"))["pool"]

def reviews():
    return {r["tid"]: r for s in ("T1", "T2") for r in load_jsonl(os.path.join(ROOT, "data", f"test_{s}.jsonl"))}

def pool_concerns(pool, R):
    """{tid: parser output} equal to the concerns of the pool. One review may have been parsed twice; every cache line is searched."""
    import pipeline as P
    keys = {_key(BK, [{"role": "system", "content": P.PARSE_SYS}, {"role": "user", "content": R[p["tid"]]["review_text"][:12000]}],
                 dict(max_tokens=3000, temperature=0.0, think=False, sample=0)): p for p in pool}
    out = {}
    for line in open(_cache(BK)[1], encoding="utf-8"):
        r = json.loads(line)
        p = keys.get(r["k"])
        if not p or p["tid"] in out: continue
        cs, seen = [], set()   # the same filtering as pipeline.parse_concerns
        for c in (parse_json(r["text"]) or {}).get("concerns", [])[:P.MAX_CONCERNS]:
            q = (c.get("query") or c.get("span") or "").strip()
            if q and q.lower() not in seen: seen.add(q.lower()); cs.append(dict(span=(c.get("span") or "").strip(), type=c.get("type") if c.get("type") in P.TYPES else "other", query=q))
        if [c["query"] for c in cs] == p["concerns"]: out[p["tid"]] = cs
    print("parser output recovered for", len(out), "of", len(pool), flush=True)
    return out

def parser(a):
    import pipeline as P
    R = reviews(); pool = judged_pool(); C = pool_concerns(pool, R); items = {}
    for s in ("T1", "T2"):
        for p in random.Random(23).sample([p for p in pool if p["set"] == s and p["tid"] in C], a.n // 2): items[p["tid"]] = C[p["tid"]]
    json.dump(items, open(os.path.join(OUT, "parser_items.json"), "w"), ensure_ascii=False)
    types = "Types: " + ", ".join(P.TYPES)
    jobs = [(t, PARSE_J, f"{types}\n\n=== Review ===\n{R[t]['review_text'][:12000]}\n\n=== Items ===\n" +
             "\n".join(f"{i+1}. [{c['type']}] {c['query']}" for i, c in enumerate(cs))) for t, cs in items.items()]
    judge_all(os.path.join(OUT, "parser_judge.json"), jobs, a.workers)

def thread_text(uid, thread):
    t = thread.thread(uid)
    conf, year, paper, reviewer = thread.UID.match(uid).groups()[:4]
    general = [n for n in thread._forum(conf, year, paper) if n.get("replyto") == paper and thread._who(n.get("signatures")) == "authors"]
    out = ["=== Review ==="] + [f"{k}: {v}" for k, v in t["scores"] + t["review"]]
    for n in general: out.append("=== Authors, general response ===\n" + "\n".join(thread._text(v) for v in (n.get("content") or {}).values())[:8000])
    out += [f"=== {d['who']} ===\n{d['text']}" for d in t["discussion"]]
    me = reviewer; ids = {n["id"] for n in general}
    for n in thread._forum(conf, year, paper):   # the reviewer may answer under the general response
        if n.get("replyto") in ids and any(s.split("/")[-1] in (me, "Reviewer_" + me) for s in (n.get("signatures") or [])):
            out.append("=== reviewer, under the general response ===\n" + "\n".join(thread._text(v) for v in (n.get("content") or {}).values()))
    s = "\n\n".join(out)
    return s if len(s) <= 60000 else s[:40000] + "\n\n[...]\n\n" + s[-20000:]

def labels(a):
    import thread, pipeline as P
    units = load_jsonl(os.path.join(ROOT, "data", "index_units.jsonl"))
    sample = random.Random(31).sample(units, a.n + 20)       # a few spares for threads that cannot be fetched
    jobs, kept = [], []
    for u in sample:
        if len(kept) == a.n: break
        try: text = thread_text(u["uid"], thread)
        except Exception as e: print("skip", u["uid"], repr(e)[:120], flush=True); continue
        entry = json.dumps({k: u[k] for k in ("concern", "type", "response", "strategies")}, ensure_ascii=False)
        jobs.append((u["uid"], LABEL_J, f"Types: {', '.join(P.TYPES)}\n\n{text}\n\n=== Library entry ===\n{entry}")); kept.append(u)
    json.dump(kept, open(os.path.join(OUT, "labels_items.json"), "w"), ensure_ascii=False)
    judge_all(os.path.join(OUT, "labels_judge.json"), jobs, a.workers)

def coach(a):
    import pipeline as P
    R = reviews(); pool = judged_pool(); C = pool_concerns(pool, R)
    def one(p):
        cs = C[p["tid"]]
        precs = [P.retrieve(c["query"], 5)[0] for c in cs]
        return p["tid"], P.coach(BK, R[p["tid"]]["review_text"], p["reply"], cs, precs, p["ours"])   # as in the demo: after the draft check
    with ThreadPoolExecutor(a.workers) as ex: res = dict(ex.map(one, [p for p in pool if p["tid"] in C]))
    json.dump(res, open(os.path.join(OUT, "coach_gaps.json"), "w"), ensure_ascii=False)
    print("reviews", len(res), "gaps", sum(len(v) for v in res.values()))

def share(xs): return round(100 * sum(xs) / max(1, len(xs)), 1)

def report(a):
    res = {}
    def load(n): p = os.path.join(OUT, n); return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else None
    I, J = load("parser_items.json"), load("parser_judge.json")
    if I and J:
        R = reviews(); good, types, spans, missed, covered, used = [], [], [], 0, 0, 0
        norm = lambda s: re.sub(r"\s+", " ", s).strip().lower()
        for t, cs in I.items():
            if t not in J: continue
            v = {int(x["n"]): x for x in J[t].get("items", []) if str(x.get("n", "")).isdigit()}
            if any(i not in v for i in range(1, len(cs) + 1)) or not isinstance(J[t].get("missed"), list): print("incomplete judgment, review left out:", t); continue
            used += 1
            for i, c in enumerate(cs, 1):
                ok = bool(v[i].get("real")) and not v[i].get("duplicate_of")
                good.append(ok); covered += ok
                if ok: types.append(bool(v[i].get("type_ok")))
                spans.append(bool(c["span"]) and norm(c["span"]) in norm(R[t]["review_text"]))
            missed += len(J[t]["missed"])
        res["parser"] = dict(reviews=used, items=len(good), precision=share(good), recall=round(100 * covered / max(1, covered + missed), 1),
                             type_ok=share(types), span_verbatim=share(spans))
    U, J = load("labels_items.json"), load("labels_judge.json")
    if U and J:
        U = [u for u in U if u["uid"] in J]; V = [J[u["uid"]] for u in U]
        st = [bool((v.get("strategies") or {}).get(s)) for u, v in zip(U, V) for s in u["strategies"]]
        known = [(u["score_change"], v.get("decision")) for u, v in zip(U, V) if u["score_change"] in ("raised", "unchanged", "lowered")]
        res["labels"] = dict(units=len(U), concern_ok=share([bool(v.get("concern_ok")) for v in V]), type_ok=share([bool(v.get("type_ok")) for v in V]),
                             reply_ok=share([bool(v.get("reply_ok")) for v in V]), strategy_ok=share(st), n_strategies=len(st),
                             decision_agree=share([x == y for x, y in known]), n_decision=len(known),
                             decision_agree_when_judge_sees_one=share([x == y for x, y in known if y in ("raised", "unchanged", "lowered")]), n_decision_judge=sum(y in ("raised", "unchanged", "lowered") for _, y in known))
    G = load("coach_gaps.json")
    if G:
        J = json.load(open(os.path.join(ROOT, "judge_check", "judge.json")))
        for s in ("T1", "T2", "all"):
            hit, base, hit_u, base_u, rec, rrec = [], [], [], [], [], []
            for p in judged_pool():
                if s not in ("all", p["set"]) or p["tid"] not in J or p["tid"] not in G: continue
                lab = J[p["tid"]]; n = len(lab); have = [x for x in lab if x]
                if not have: continue
                named = [g["concern"] for g in G[p["tid"]] if not (0 <= g["concern"] < n) or lab[g["concern"]]]   # a gap tied to no concern is a miss
                for c in named:
                    x_c = lab[c] if 0 <= c < n else "resolved"
                    hit.append(x_c != "resolved"); base.append(sum(x != "resolved" for x in have) / len(have))
                    hit_u.append(x_c == "unresolved"); base_u.append(sum(x == "unresolved" for x in have) / len(have))
                for i, x in enumerate(lab):
                    if x == "unresolved": rec.append(i in named); rrec.append(len({c for c in named if 0 <= c < n}) / len(have))   # random: the same number of concerns, picked blindly
            res["coach_" + s] = dict(gaps=len(hit), open_precision=share(hit), open_random=share(base), unresolved_precision=share(hit_u),
                                     unresolved_random=share(base_u), unresolved_recall=share(rec), unresolved_recall_random=share(rrec))
    json.dump(res, open(os.path.join(OUT, "report.json"), "w"), indent=1); print(json.dumps(res, indent=1))

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("stage", choices=["parser", "labels", "coach", "report"])
    ap.add_argument("--n", type=int, default=100); ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args(); globals()[a.stage](a)
