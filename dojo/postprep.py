"""Post-processing of the prepared sets: make TRAIN disjoint from DEV/T1/T2 at paper level, report sizes and the mdate sub-sample."""
import os, json, collections
from common import *

def rd(n): return load_jsonl(os.path.join(DATA, f"test_{n}.jsonl"))

dev, t1, t2, tr = rd("DEV"), rd("T1"), rd("T2"), rd("TRAIN")
block = {r["paper"] for r in dev + t1 + t2}
tr2 = [r for r in tr if r["paper"] not in block]
dump_jsonl(tr2, os.path.join(DATA, "test_TRAIN.jsonl"))
print("TRAIN", len(tr), "->", len(tr2), "raised", sum(r["label"] == "raised" for r in tr2) / len(tr2))
for n, rows in (("T1", t1), ("T2", t2), ("DEV", dev)):
    y = sum(r["label"] == "raised" for r in rows) / len(rows)
    sub = [r for r in rows if r.get("first_reviewer_reply") and r.get("review_mdate") and r["review_mdate"] <= r["first_reviewer_reply"]]
    L = [len(r["review_text"]) for r in rows]; A = [len(r["author_response"]) for r in rows]
    print(n, len(rows), f"raised={y:.3f}", f"mdate<=reply subset={len(sub)}", f"avg review chars={sum(L)/len(L):.0f} resp chars={sum(A)/len(A):.0f}",
          "types", len({r['query_type'] for r in rows}), "papers", len({r["paper"] for r in rows}))
