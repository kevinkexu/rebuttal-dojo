"""Rubric-LR score predictor: an LLM rates the review and the author's draft on 10 dimensions (measurement only), a logistic regression trained on 2025 TRAIN maps them to P(reviewer raises the score)."""
import os, json, math
from llm import chat, parse_json, REPLY_MAX, REVIEW_MAX
from baselines2 import LLM_SYS, DIMS
_M = json.load(open(os.path.join(os.path.dirname(__file__), "rubric_lr.json")))
NICE = {"concern_severity": "Concern severity", "resolved_by_reply": "Concerns resolved by the reply", "new_evidence_in_reply": "New evidence in the reply",
        "promises_without_evidence": "Promises without evidence", "reply_defensive_tone": "Defensive tone", "reviewer_open_to_change": "Reviewer open to change",
        "reviewer_borderline_stance": "Borderline stance", "number_of_distinct_concerns": "Number of distinct concerns",
        "reply_addresses_all_concerns": "Reply addresses all concerns", "reply_concedes_limits": "Reply concedes limits"}
def score(backend, review, draft):
    msg = [{"role": "system", "content": LLM_SYS}, {"role": "user", "content": f"=== Initial review ===\n{review[:REVIEW_MAX]}\n\n=== Authors' reply ===\n{draft[:REPLY_MAX]}\n\nReturn the JSON now."}]
    d = parse_json(chat(backend, msg, max_tokens=200)) or {}
    if not all(isinstance(d.get(k), (int, float)) for k in DIMS): return None
    r = {k: float(d[k]) for k in DIMS}
    z = [(r[k] - m) / s for k, m, s in zip(DIMS, _M["mean"], _M["scale"])]
    contrib = [c * v for c, v in zip(_M["coef"], z)]
    p = 1 / (1 + math.exp(-(_M["intercept"] + sum(contrib))))
    top = sorted(zip(DIMS, contrib, [r[k] for k in DIMS]), key=lambda t: -abs(t[1]))[:3]
    return dict(prob=p, base=_M["base_rate"], ratings=r, drivers=[dict(dim=k, label=NICE[k], push=("up" if c > 0 else "down"), rating=v) for k, c, v in top], auroc=_M["auroc"])
