"""Build test sets T1 (ICLR 2026) and T2 (NeurIPS 2026): reviewer-level raised/kept labels, cleaned initial review,
the authors' real response, and one query concern (aligned to a raw review paragraph)."""
import zlib, os, sys
from common import *
from concurrent.futures import ThreadPoolExecutor

N_PER = int(os.environ.get("N_PER", 500))
SEED = 0
FIELDS = ("summary", "strengths", "weaknesses", "questions", "strengths_and_weaknesses", "limitations")
LEAK = re.compile(r"(post[- ]?rebuttal|after (the |your |this )?(author[s' ]*)?(rebuttal|response|discussion|revision|clarification)|"
                  r"\[?\b(edit|update)d?\b\]?\s*[:\-]|\b(raise|raised|raising|increase|increased|increasing|upgrade|upgraded|lower|lowered|"
                  r"keep|kept|maintain|maintained|adjust|adjusted|change|changed|update|updated|improve|improved)\b[^.\n]{0,25}\b(score|rating|recommendation)\b|"
                  r"\b(score|rating)\b[^.\n]{0,20}\b(from|to)\s*\d)", re.I)
TOK_RE = re.compile(r"[a-z0-9]+")

def val(c, k):
    v = c.get(k)
    return v.get("value") if isinstance(v, dict) else v

def clean_review(content):
    parts, removed = [], 0
    for k in FIELDS:
        v = val(content, k)
        if not v or not isinstance(v, str): continue
        kept = []
        for line in v.split("\n"):
            sents = re.split(r"(?<=[.!?])\s+", line)
            ok = []
            for s in sents:
                if LEAK.search(s): removed += 1
                else: ok.append(s)
            kept.append(" ".join(ok))
        txt = "\n".join(kept).strip()
        if txt: parts.append(f"[{k}]\n{txt}")
    return "\n\n".join(parts), removed

def align_paragraph(review_text, concern):
    paras = [p.strip() for p in re.split(r"\n+", review_text) if len(p.strip()) > 40 and not p.startswith("[")]
    ct = set(TOK_RE.findall(concern.lower()))
    best, bs = None, 0
    for p in paras:
        pt = set(TOK_RE.findall(p.lower()))
        if not pt: continue
        s = len(ct & pt) / (len(ct) ** 0.5 * len(pt) ** 0.5)
        if s > bs: best, bs = p, s
    return best, bs

def thread_for(forum, review_id, window_h=None):
    """The review, the authors' notes posted before the reviewer's first reply (only those within `window_h` hours of the first one if given), that time."""
    notes = forum["notes"]
    kind = lambda n: n["invitations"][0].split("/")[-1]
    who = lambda n: n["signatures"][0].split("/")[-1]
    kids = collections.defaultdict(list)
    for n in notes[1:]: kids[n.get("replyto")].append(n)
    rev = next(n for n in notes[1:] if n["id"] == review_id)
    me = who(rev)
    desc = []
    def walk(i):
        for k in sorted(kids.get(i, []), key=lambda n: n["cdate"]):
            desc.append(k); walk(k["id"])
    walk(review_id)
    desc.sort(key=lambda n: n["cdate"])
    t_r = next((n["cdate"] for n in desc if who(n) == me), None)
    resp = [n for n in desc if who(n) == "Authors" and (t_r is None or n["cdate"] < t_r)]
    if window_h and resp: resp = [n for n in resp if n["cdate"] <= resp[0]["cdate"] + window_h * 3600e3]
    txt = []
    for n in resp:
        # NeurIPS and ICML post the main reply as a "Rebuttal" note whose text is in `rebuttal`; ICLR uses `comment`
        c = n["content"]; s = "\n".join(str(val(c, k)) for k in ("title", "rebuttal", "comment") if val(c, k))
        txt.append(s)
    return rev, "\n\n".join(txt), t_r

SPECS = [  # name, [(conf, year)], n per conf, need_query
    ("T1", [("iclr", 2026)], 700, True),
    ("T2", [("neurips", 2026)], 700, True),
    ("DEV", [("iclr", 2025), ("neurips", 2025)], 300, True),
    ("TRAIN", [("iclr", 2025), ("neurips", 2025)], 1500, False),
]

def main():
    rng = random.Random(SEED)
    only = sys.argv[1:]
    out_stats = {}
    for tname, confs, n_per, need_q in SPECS:
        if only and tname not in only: continue
        rows_all = []
        for conf, year in confs:
            idx = load_index(conf, year); tags = load_qwen_tags(conf, year); gpt = load_gpt_tags(conf, year)
            cands = []
            for d in idx:
                t = tags.get(d["id"])
                if not t: continue
                qrev = {suffix(r["reviewer"]): r for r in t["reviewers"]}
                for r in d["reviews"]:
                    m = r.get("score_change_mention")
                    if m not in ("raised", "kept") or not r.get("n_reviewer_replies"): continue
                    q = qrev.get(suffix(r["reviewer"]))
                    if not q or not q.get("concerns"): continue
                    agree = (m == "raised" and q["score_change"] == "raised") or (m == "kept" and q["score_change"] == "unchanged")
                    cands.append((d, r, q, agree))
            st = out_stats.setdefault(tname, {})
            st[f"{conf}{year}_regex_candidates"] = len(cands)
            st[f"{conf}{year}_regex_raised"] = sum(1 for c in cands if c[1]["score_change_mention"] == "raised")
            st[f"{conf}{year}_consensus"] = sum(1 for c in cands if c[3])
            rng.shuffle(cands)
            pick = cands[: int(n_per * (1.3 if not need_q else 2.6))]
            def build(item, conf=conf, year=year, gpt=gpt):
                d, r, q, agree = item
                try:
                    forum = json.load(open(hf(conf, f"{conf}/{year}/{d['id']}/forum.json"), encoding="utf-8"))
                    rev, resp, t_r = thread_for(forum, r["id"])
                except Exception as e:
                    return None
                text, removed = clean_review(rev["content"])
                if len(text) < 200 or len(resp) < 50: return None
                row = dict(tid=f"{tname}:{d['id']}:{r['reviewer']}", set=tname, conf=conf, year=year, paper=d["id"], title=d["title"],
                           reviewer=r["reviewer"], label=r["score_change_mention"], label_evidence=r.get("score_change_evidence"),
                           consensus=bool(agree), review_text=text, leak_sentences_removed=removed, author_response=resp,
                           review_mdate=rev.get("mdate"), first_reviewer_reply=t_r, qwen_stance=q.get("initial_stance"))
                if need_q:
                    rr = random.Random(zlib.crc32((d["id"] + "|" + r["reviewer"]).encode()))  # stable across processes; the released data files are the canonical sample
                    order = list(range(len(q["concerns"]))); rr.shuffle(order)
                    para = None
                    for ci in order:
                        pp, sc = align_paragraph(text, q["concerns"][ci]["concern"])
                        if pp and sc >= 0.25: para, cidx, sim = pp, ci, sc; break
                    if para is None: return None
                    c = q["concerns"][cidx]
                    row.update(query_para=para, query_concern=c["concern"], query_type=c["type"], query_strategies=c["author_strategies"],
                               query_outcome=c["outcome"], align_sim=round(sim, 3))
                    g = gpt.get(d["id"])
                    if g:
                        gr = {suffix(x["reviewer"]): x for x in g["reviewers"]}.get(suffix(r["reviewer"]))
                        if gr:
                            row["gpt_types"] = sorted({x["type"] for x in gr["concerns"]})
                            row["gpt_type_agree"] = c["type"] in row["gpt_types"]
                return row
            with ThreadPoolExecutor(8) as ex: rows = [x for x in ex.map(build, pick) if x]
            rows_all += rows[:n_per]
        dump_jsonl(rows_all, os.path.join(DATA, f"test_{tname}.jsonl"))
        st = out_stats[tname]
        st.update(final=len(rows_all), raised=sum(1 for x in rows_all if x["label"] == "raised"),
                  consensus=sum(1 for x in rows_all if x["consensus"]),
                  consensus_raised=sum(1 for x in rows_all if x["consensus"] and x["label"] == "raised"),
                  leak_removed=sum(x["leak_sentences_removed"] for x in rows_all),
                  gpt_covered=sum(1 for x in rows_all if x.get("gpt_type_agree") is not None),
                  gpt_agree=sum(1 for x in rows_all if x.get("gpt_type_agree")))
        print(tname, st, flush=True)
    json.dump(out_stats, open(os.path.join(DATA, f"test_stats_{'_'.join(only) or 'all'}.json"), "w"), indent=1)

if __name__ == "__main__":
    main()
