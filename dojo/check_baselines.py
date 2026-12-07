"""Baselines for the draft check ("does this reply answer this concern").

  zero   ask the model about one concern at a time (the 0-shot Self-Check style of FactSearch)
  few    the same with three worked examples (written by hand, not taken from the test sets)
  ours   outlook2.check: all concerns of a review together, and every claim of coverage needs a verbatim quote from the reply
All methods and the judge get the same definition of the three classes (DEFS), so a difference comes from the method and not from
knowing what the classes mean. Used by judge_check.py.
"""
import os, sys, json
sys.path.insert(0, os.path.dirname(__file__))
from llm import chat, parse_json, REPLY_MAX

STATUS = ("resolved", "partial", "unresolved")
DEFS = ("`resolved`: a specific answer, a new result or concrete evidence; pointing to specific material already in the paper counts. "
        "`partial`: answers only part of the concern, or makes a claim without evidence. "
        "`unresolved`: no answer, or only thanks, promises or restating. "
        "Politeness, length, confident tone and promises such as 'we will add' are not answers.")
SYS = ("You are given one concern from a peer review and the authors' reply. Decide whether the reply answers the concern. " + DEFS +
       " Reply with JSON only: {\"status\": \"resolved\" or \"partial\" or \"unresolved\"}.")
SHOTS = [
    ("The method is only evaluated on one dataset, so it is unclear whether it generalises.",
     "We ran the method on two further datasets. Accuracy rises from 71.2 to 74.0 on the second and from 63.5 to 66.1 on the third, the same margin as in the paper.", "resolved"),
    ("The paper reports no variance and no significance test for the main comparison.",
     "Thank you. We agree that variance matters. Our main result is averaged over three runs, and we believe the gain is meaningful.", "partial"),
    ("The cost of the extra retrieval step is never reported.",
     "We thank the reviewer for this insightful question. We will add a discussion of efficiency in the camera-ready version.", "unresolved"),
]

def ask(backend, concern, reply, few):
    msgs = [{"role": "system", "content": SYS}]
    for c, r, s in (SHOTS if few else []):
        msgs += [{"role": "user", "content": f"=== Concern ===\n{c}\n\n=== Authors' reply ===\n{r}"}, {"role": "assistant", "content": json.dumps({"status": s})}]
    msgs.append({"role": "user", "content": f"=== Concern ===\n{concern}\n\n=== Authors' reply ===\n{reply[:REPLY_MAX]}"})
    d = parse_json(chat(backend, msgs, max_tokens=300)) or {}
    return d.get("status") if d.get("status") in STATUS else None
