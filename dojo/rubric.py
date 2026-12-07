"""Rubric-LR score predictor: an LLM rates the review and the author's draft on 10 dimensions (measurement only), a logistic regression trained on 2025 TRAIN maps them to P(reviewer raises the score)."""
import os, json, math
from llm import chat, parse_json, REPLY_MAX, REVIEW_MAX
DIMS = ["concern_severity", "resolved_by_reply", "new_evidence_in_reply", "promises_without_evidence", "reply_defensive_tone",
        "reviewer_open_to_change", "reviewer_borderline_stance", "number_of_distinct_concerns", "reply_addresses_all_concerns", "reply_concedes_limits"]
LLM_SYS = ("You measure features of a peer-review exchange. You are given a reviewer's initial review and the authors' reply. Rate each dimension as an integer "
           "from 1 (very low or none) to 5 (very high), and answer only with JSON using exactly these keys: " + ", ".join(DIMS) +
           ". concern_severity: how serious the reviewer's main criticisms are. resolved_by_reply: how well the reply resolves them. new_evidence_in_reply: new experiments, numbers or proofs in the reply. "
           "promises_without_evidence: promises such as 'we will add' without evidence. reply_defensive_tone: how defensive or dismissive the reply is. reviewer_open_to_change: how much the review's language suggests the reviewer can be moved. "
           "reviewer_borderline_stance: 5 if the review reads as borderline, 1 if strongly negative or strongly positive. number_of_distinct_concerns: count, capped at 5. reply_addresses_all_concerns: share of concerns the reply answers. reply_concedes_limits: honest acknowledgement of limitations.")
REPLY_DIMS = {"resolved_by_reply", "new_evidence_in_reply", "promises_without_evidence", "reply_defensive_tone", "reply_addresses_all_concerns", "reply_concedes_limits"}
_M = json.load(open(os.path.join(os.path.dirname(__file__), "rubric_lr.json")))
NICE = {"concern_severity": "Concern severity", "resolved_by_reply": "Concerns resolved by the reply", "new_evidence_in_reply": "New evidence in the reply",
        "promises_without_evidence": "Promises without evidence", "reply_defensive_tone": "Defensive tone", "reviewer_open_to_change": "Reviewer open to change",
        "reviewer_borderline_stance": "Borderline stance", "number_of_distinct_concerns": "Number of distinct concerns",
        "reply_addresses_all_concerns": "Reply addresses all concerns", "reply_concedes_limits": "Reply concedes limits"}
def logit(v, only=None):
    z = [(x - m) / s for x, m, s in zip(v, _M["mean"], _M["scale"])]
    use = [c * zz if (only is None or d in only) else 0.0 for c, zz, d in zip(_M["coef"], z, DIMS)]
    return _M["intercept"] + sum(use)

def sig(x): return 1 / (1 + math.exp(-x))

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
