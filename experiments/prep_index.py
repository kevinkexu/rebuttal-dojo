"""Build the precedent index: one unit per (paper, reviewer, concern) from qwen4-max tags of accepted papers <= 2025."""
import os, sys
from common import *
units = []
stats = collections.Counter()
for conf, year in INDEX_SETS:
    idx = {d["id"]: d for d in load_index(conf, year)}
    tags = load_qwen_tags(conf, year)
    for pid, t in tags.items():
        meta = idx.get(pid)
        if not meta: stats["no_meta"] += 1; continue
        for rv in t.get("reviewers", []):
            for ci, c in enumerate(rv.get("concerns", [])):
                units.append(dict(uid=f"{conf}{year}:{pid}:{rv['reviewer']}:{ci}", paper=pid, conf=conf, year=year,
                                  title=meta.get("title"), reviewer=rv["reviewer"], stance=rv.get("initial_stance"),
                                  type=c["type"], concern=c["concern"], response=c["author_response"],
                                  strategies=c["author_strategies"], outcome=c["outcome"],
                                  score_change=rv.get("score_change"), convinced=rv.get("convinced")))
        stats[f"{conf}{year}"] += 1
    print(conf, year, len(tags), flush=True)
dump_jsonl(units, os.path.join(DATA, "index_units.jsonl"))
print("units", len(units), dict(stats))
print(collections.Counter(u["type"] for u in units).most_common())
