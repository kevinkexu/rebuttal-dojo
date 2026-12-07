"""Precedent retrieval over the index units with off-the-shelf methods only.

methods: random, random_type (needs predicted/true type, see --type-source), bm25, dense (BAAI/bge-m3), hybrid (RRF of bm25+dense),
         hybrid_rerank (RRF top-RERANK_N reranked with BAAI/bge-reranker-v2-m3)
Queries: test_<SET>.jsonl, field `query_para` (raw review paragraph) or `query_concern` (qwen one-liner, ablation).
Writes results/<SET>__<qfield>__<method>.jsonl: {tid, uids:[top-K], scores, latency_ms}.
Run on a GPU box:  python retrieve.py --sets T1 T2 DEV --qfield query_para
"""
import os, sys, json, re, time, argparse, random, collections
import numpy as np

ROOT = os.environ.get("DOJO_ROOT") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "exp")
DATA = os.path.join(ROOT, "data"); RES = os.path.join(ROOT, "results"); os.makedirs(RES, exist_ok=True)
K = 10; RRF_K = 60; POOL_N = 100; RERANK_N = 30

def load_jsonl(p): return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]

TOK = re.compile(r"[a-z0-9]+")
STOP = set("the a an of to and in for is are be on with that this it as by at or from we our not no have has can may which their these those more than also but if such into".split())
def toks(s): return [t for t in TOK.findall(s.lower()) if t not in STOP]
def norm_title(t): return " ".join(TOK.findall((t or "").lower()))

def weak_part(review_text, limit=1800):
    """Review blocks that carry criticism (weaknesses / questions / strengths_and_weaknesses / limitations), what a user would paste as 'the concerns'."""
    blocks = re.split(r"\n\n(?=\[[a-z_]+\]\n)", review_text)
    keep = [b for b in blocks if re.match(r"\[(weaknesses|questions|strengths_and_weaknesses|limitations)\]", b)]
    return re.sub(r"\[[a-z_]+\]\n", "", "\n".join(keep) or review_text)[:limit]

def dup_papers(units, tests):
    """index papers whose title is a near-duplicate (token Jaccard >= 0.8) of a test paper's title: returns {test paper -> set(index papers)}."""
    pt = {}
    for u in units: pt.setdefault(u["paper"], u["title"])
    inv = collections.defaultdict(set)
    ptok = {p: set(toks(norm_title(t))) for p, t in pt.items()}
    for p, ts in ptok.items():
        for w in ts: inv[w].add(p)
    out = {}
    for t in tests:
        a = set(toks(norm_title(t["title"]))); cand = collections.Counter()
        for w in a:
            for p in inv.get(w, ()): cand[p] += 1
        hit = set()
        for p, c in cand.items():
            b = ptok[p]
            if a and b and len(a & b) / len(a | b) >= 0.8: hit.add(p)
        out[t["paper"]] = hit
    return out

class Retriever:
    def __init__(self, units, device="cuda"):
        import torch
        self.torch = torch; self.units = units; self.device = device
        self.cpu = device == "cpu"   # shared deployment without a GPU: full precision, no reranker
        self.texts = [u["concern"] for u in units]
        self.paper = np.array([u["paper"] for u in units])
        self.uid = [u["uid"] for u in units]
        self.types = np.array([u["type"] for u in units])
        # BM25 (bm25s)
        import bm25s
        self.bm25s = bm25s
        self.bm25 = bm25s.BM25(k1=1.2, b=0.75)
        self.bm25.index([toks(t) for t in self.texts], show_progress=False)
        # dense
        from sentence_transformers import SentenceTransformer
        self.enc = SentenceTransformer("BAAI/bge-m3", device=device)
        if not self.cpu: self.enc.half()
        cache = os.path.join(ROOT, "emb_units_bge-m3.npy")
        import hashlib
        sig = hashlib.sha256(("bge-m3|" + chr(10).join(u["uid"] + chr(9) + u["concern"] for u in units)).encode()).hexdigest()
        sigp = cache + ".sig"
        if os.path.exists(cache) and os.path.exists(sigp) and open(sigp).read() == sig:
            E = np.load(cache)
        elif self.cpu: raise RuntimeError("the embedding file does not match the library; build it on a GPU first")
        else:   # cache must match the ordered uids and texts exactly, not only the row count
            E = self.enc.encode(self.texts, batch_size=512, normalize_embeddings=True, show_progress_bar=False, convert_to_numpy=True)
            np.save(cache, E); open(sigp, "w").write(sig)
        self.E = torch.tensor(E, dtype=torch.float32 if self.cpu else torch.float16, device=device)
        self.rr = None   # on a CPU the reranker takes seconds per query, and fusion alone ranks about as well
        if not self.cpu:
            from sentence_transformers import CrossEncoder
            self.rr = CrossEncoder("BAAI/bge-reranker-v2-m3", device=device, max_length=1024, automodel_args={"torch_dtype": torch.float16})

    def bm25_scores(self, q):
        t = toks(q)
        return self.bm25.get_scores(t) if t else np.zeros(len(self.texts), dtype=np.float32)

    def dense_scores(self, q):
        e = self.enc.encode([q], normalize_embeddings=True, convert_to_tensor=True)
        e = e.float() if self.cpu else e.half()
        return (self.E @ e[0]).float().cpu().numpy()

    @staticmethod
    def topk(scores, mask, k):
        s = np.where(mask, scores, -1e9); idx = np.argpartition(-s, min(k, len(s) - 1))[:k]
        return idx[np.argsort(-s[idx])]

    def run(self, q, method, mask, rng):
        if method == "random":
            cand = np.flatnonzero(mask); sel = rng.choice(cand, K, replace=False); return sel, np.zeros(K)
        if method == "bm25":
            s = self.bm25_scores(q); i = self.topk(s, mask, K); return i, s[i]
        if method == "dense":
            s = self.dense_scores(q); i = self.topk(s, mask, K); return i, s[i]
        sb = self.bm25_scores(q); sd = self.dense_scores(q)
        ib = self.topk(sb, mask, POOL_N); idn = self.topk(sd, mask, POOL_N)
        rrf = collections.defaultdict(float)
        for r, i in enumerate(ib): rrf[int(i)] += 1 / (RRF_K + r + 1)
        for r, i in enumerate(idn): rrf[int(i)] += 1 / (RRF_K + r + 1)
        ranked = sorted(rrf, key=lambda i: -rrf[i])
        if method == "hybrid" or self.rr is None:
            return np.array(ranked[:K]), np.array([rrf[i] for i in ranked[:K]])
        top = ranked[:RERANK_N]
        sc = self.rr.predict([(q, self.texts[i]) for i in top], batch_size=64, show_progress_bar=False)
        o = np.argsort(-sc)[:K]
        return np.array([top[j] for j in o]), np.array([float(sc[j]) for j in o])

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sets", nargs="+", default=["T1", "T2", "DEV"])
    ap.add_argument("--qfield", default="query_para")
    ap.add_argument("--methods", nargs="+", default=["random", "bm25", "dense", "hybrid", "hybrid_rerank"])
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--embed-reviews", action="store_true")
    a = ap.parse_args()
    units = load_jsonl(os.path.join(DATA, "index_units.jsonl"))
    R = Retriever(units)
    if a.embed_reviews:
        for sname in ["TRAIN", "DEV", "T1", "T2"]:
            rows = load_jsonl(os.path.join(DATA, f"test_{sname}.jsonl"))
            E = R.enc.encode([r["review_text"][:6000] for r in rows], batch_size=32, normalize_embeddings=True, show_progress_bar=False)
            np.save(os.path.join(ROOT, f"emb_reviews_{sname}.npy"), E); json.dump([r["tid"] for r in rows], open(os.path.join(ROOT, f"emb_reviews_{sname}.tids.json"), "w")); print("embedded", sname, E.shape, flush=True)
    for sname in a.sets:
        tests = load_jsonl(os.path.join(DATA, f"test_{sname}.jsonl"))
        if a.limit: tests = tests[: a.limit]
        for t in tests: t["review_weak"] = weak_part(t["review_text"])
        dups = dup_papers(units, tests)
        print(sname, "n", len(tests), "near-dup index papers removed:", sum(len(v) for v in dups.values()), flush=True)
        for m in a.methods:
            rng = np.random.default_rng(0); out = []
            t0 = time.time()
            for t in tests:
                mask = ~np.isin(R.paper, list(dups[t["paper"]] | {t["paper"]}))
                s = time.time()
                i, sc = R.run(t[a.qfield], m, mask, rng)
                seen, keep = set(), []   # one precedent per (paper, reviewer): a reviewer's several concerns share one score decision
                for n, j in enumerate(i):
                    key = (R.paper[j], R.units[j]["reviewer"])
                    if key not in seen: seen.add(key); keep.append(n)
                i, sc = i[keep], np.asarray(sc)[keep]
                out.append(dict(tid=t["tid"], uids=[R.uid[j] for j in i], scores=[float(x) for x in sc], latency_ms=(time.time() - s) * 1000))
            p = os.path.join(RES, f"{sname}__{a.qfield}__{m}.jsonl")
            with open(p, "w", encoding="utf-8") as f:
                for r in out: f.write(json.dumps(r, ensure_ascii=False) + "\n")
            print(sname, m, f"{(time.time()-t0)/len(tests)*1000:.0f} ms/query", flush=True)

if __name__ == "__main__":
    main()
