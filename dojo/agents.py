"""Prompts and role pipeline for the Rebuttal Dojo agents (role-play reviewer panel + AC aggregation, no new method).

Agents: ConcernAnalyst (split + type; used by the demo), PrecedentRetriever (tool, see retrieve.py), ReviewerPanel (3 personas),
AreaChair (aggregation), ResponseCoach (gap list; qualitative only).  Evaluation uses the reviewer / AC agents to predict
whether the reviewer raises the score (prob_raised), with the author's real response as input (Setting B) or without it (Setting A).
"""
import re, json, random
from llm import chat, parse_json, REPLY_MAX, REVIEW_MAX

OUTCOME_WORDS = re.compile(r"\b(convinc\w*|satisf\w*|rais\w*|resolv\w*|accept\w*|increas\w*|improv\w* (?:my|the) (?:score|rating))\b", re.I)

def fmt_precedents(units, with_outcome=True, max_chars=420):
    out = []
    for i, u in enumerate(units, 1):
        resp = u["response"]
        if not with_outcome: resp = OUTCOME_WORDS.sub("[...]", resp)
        s = (f"Precedent {i} ({u['conf'].upper()} {u['year']}, concern type: {u['type'].replace('_', ' ')})\n"
             f"  Reviewer concern: {u['concern'][:max_chars]}\n"
             f"  Authors' response: {resp[:max_chars]}\n"
             f"  Authors' strategies: {', '.join(u['strategies']) if u['strategies'] else 'n/a'}")
        if with_outcome:
            sc = {"raised": "raised their score", "unchanged": "kept their score", "lowered": "lowered their score"}.get(u.get("score_change"), "score change unknown")
            s += f"\n  What happened: the reviewer {sc}; concern outcome: {u['outcome'].replace('_', ' ')}."
        out.append(s)
    return "\n\n".join(out)

BASE_SYS = ("You simulate an ML conference reviewer after the author rebuttal. You are given the reviewer's own initial review"
            "{resp_clause}{prec_clause}. Estimate the probability that this reviewer RAISES their overall score after the discussion "
            "(instead of keeping it). Reply with JSON only: {{\"prob_raised\": <integer 0-100>, \"reaction\": \"<one or two sentences in the reviewer's voice>\"}}.")

PERSONAS = {
    "skeptic": "You are The Skeptic: a demanding, high-bar reviewer. You have zero tolerance for promises such as 'will add in the camera-ready'; you only move on hard evidence, concrete numbers or clearly narrowed claims.",
    "pragmatist": "You are The Pragmatist: a balanced reviewer. You check whether the core concern was answered directly and whether the effort is reasonable, and you compare with how similar discussions usually end.",
    "bigpicture": "You are The Big-Picture reviewer: a lenient, contribution-focused reviewer. You care whether the rebuttal keeps the paper's core contribution, motivation and positioning intact; honest clarifications and acknowledged limitations make you willing to raise your score.",
}

def _sys(persona, has_resp, has_prec, with_outcome):
    s = BASE_SYS.format(resp_clause=", the authors' rebuttal" if has_resp else "",
                        prec_clause=(", and precedents: similar concerns from past accepted papers" + (" with what happened to the reviewer's score" if with_outcome else "") if has_prec else ""))
    return (PERSONAS[persona] + " " if persona else "") + s

def reviewer_messages(row, setting, precedents, with_outcome=True, persona=None):
    has_resp = setting == "B"; has_prec = bool(precedents)
    u = f"=== Initial review ===\n{row['review_text'][:REVIEW_MAX]}\n"
    if has_resp: u += f"\n=== Authors' rebuttal ===\n{row['author_response'][:REPLY_MAX]}\n"
    if has_prec: u += f"\n=== Precedents (use as evidence about how such discussions tend to go; do not copy) ===\n{fmt_precedents(precedents, with_outcome)}\n"
    u += "\nReturn the JSON now."
    return [{"role": "system", "content": _sys(persona, has_resp, has_prec, with_outcome)}, {"role": "user", "content": u}]

def prob(text):
    d = parse_json(text)
    if not d: return None
    try: return min(100.0, max(0.0, float(d["prob_raised"]))) / 100
    except Exception: return None

AC_SYS = ("You are the Area Chair. Three reviewers with different viewpoints each gave their probability that the reviewer in question raises the score after the rebuttal. "
          "Combine them into one final probability using the evidence, and say in one sentence what the rebuttal still lacks. "
          "Reply with JSON only: {\"prob_raised\": <integer 0-100>, \"verdict\": \"<one sentence>\", \"gaps\": [\"<short item>\", ...]}.")

def prec_summary(units):
    if not units: return ""
    r = sum(1 for u in units if u.get("score_change") == "raised"); k = sum(1 for u in units if u.get("score_change") == "unchanged")
    import collections
    strat = collections.Counter(x for u in units if u.get("score_change") == "raised" for x in u["strategies"]).most_common(4)
    return (f"Top-{len(units)} retrieved precedents: reviewer raised in {r}, kept in {k}. Strategies most common in the raised cases: "
            + (", ".join(f"{a} ({b})" for a, b in strat) or "n/a") + ".")

def ac_messages(row, panel_outputs, precedents, with_outcome=True):
    u = ("=== Initial review ===\n" + row['review_text'][:REVIEW_MAX] + "\n\n=== Authors' rebuttal ===\n" + row['author_response'][:REPLY_MAX] + "\n\n=== Panel ===\n")
    for k, t in panel_outputs.items():
        d = parse_json(t) or {}
        u += "[%s] prob_raised=%s reaction: %s\n" % (k, d.get('prob_raised'), d.get('reaction'))
    if precedents and with_outcome:
        u += "\n=== Precedent statistics ===\n" + prec_summary(precedents) + "\n"
    u += "\nReturn the JSON now."
    return [{"role": "system", "content": AC_SYS}, {"role": "user", "content": u}]
