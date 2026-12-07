"""Fine-tuned encoder baseline: raised vs not raised, trained on TRAIN, epoch picked on DEV, scored once on T1/T2.
Usage: python train_encoder.py --model microsoft/deberta-v3-base --inp rr --max-len 512
inp: rr = review + authors' response, r = review only (control). Writes preds/{set}__baseline__enc_{tag}.jsonl (same format as the other baselines)."""
import os, sys, json, argparse, random, time
import numpy as np, torch
from transformers import AutoTokenizer, AutoModelForSequenceClassification, get_linear_schedule_with_warmup

ap = argparse.ArgumentParser()
ap.add_argument("--model", default="microsoft/deberta-v3-base"); ap.add_argument("--inp", default="rr", choices=["rr", "r"])
ap.add_argument("--max-len", type=int, default=512); ap.add_argument("--epochs", type=int, default=4); ap.add_argument("--bs", type=int, default=16)
ap.add_argument("--lr", type=float, default=2e-5); ap.add_argument("--seed", type=int, default=0); ap.add_argument("--tag", default=None)
a = ap.parse_args()
ROOT = os.environ.get("DOJO_ROOT") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "exp"); DATA = os.path.join(ROOT, "data"); PRED = os.path.join(ROOT, "preds"); os.makedirs(PRED, exist_ok=True)
tag = a.tag or (a.model.split("/")[-1] + "_" + a.inp)
random.seed(a.seed); np.random.seed(a.seed); torch.manual_seed(a.seed)
def load(n): return [json.loads(l) for l in open(os.path.join(DATA, f"test_{n}.jsonl"), encoding="utf-8") if l.strip()]
D = {n: load(n) for n in ("TRAIN", "DEV", "T1", "T2")}
y = lambda rows: np.array([1 if r["label"] == "raised" else 0 for r in rows])
tok = AutoTokenizer.from_pretrained(a.model)
def enc(rows):
    if a.inp == "rr": return tok([r["review_text"] for r in rows], [r["author_response"] for r in rows], truncation="longest_first", max_length=a.max_len)
    return tok([r["review_text"] for r in rows], truncation=True, max_length=a.max_len)
E = {n: enc(rows) for n, rows in D.items()}
model = AutoModelForSequenceClassification.from_pretrained(a.model, num_labels=2, dtype=torch.float32).cuda()
def batch(n, idx):
    b = tok.pad({k: [E[n][k][i] for i in idx] for k in E[n].keys() if k in ("input_ids", "attention_mask", "token_type_ids")}, return_tensors="pt")
    return {k: v.cuda() for k, v in b.items()}
def auroc(yy, s):
    from itertools import groupby
    o = np.argsort(s, kind="stable"); r = np.empty(len(s)); s2 = np.asarray(s)[o]; i = 0
    while i < len(s2):
        j = i
        while j + 1 < len(s2) and s2[j + 1] == s2[i]: j += 1
        r[o[i:j + 1]] = (i + j) / 2 + 1; i = j + 1
    p = yy == 1; return (r[p].sum() - p.sum() * (p.sum() + 1) / 2) / (p.sum() * (~p).sum())
@torch.no_grad()
def predict(n):
    model.eval(); out = []
    order = np.argsort([len(x) for x in E[n]["input_ids"]])
    step = max(1, min(32, 32 * 1024 // a.max_len))
    for i in range(0, len(order), step):
        idx = order[i:i + step]
        with torch.autocast("cuda", dtype=torch.bfloat16, enabled=os.environ.get("ENC_FP32")!="1"): lg = model(**batch(n, idx)).logits.float()
        out.append((idx, torch.softmax(lg, -1)[:, 1].cpu().numpy()))
    p = np.zeros(len(order))
    for idx, v in out: p[idx] = v
    return p
ytr = y(D["TRAIN"]); n = len(ytr)
opt = torch.optim.AdamW(model.parameters(), lr=a.lr, weight_decay=0.01)
steps = a.epochs * ((n + a.bs - 1) // a.bs); sch = get_linear_schedule_with_warmup(opt, int(0.1 * steps), steps)
best = (-1, None, None); log = []
for ep in range(a.epochs):
    model.train(); perm = np.random.permutation(n); t0 = time.time(); tl = 0
    for i in range(0, n, a.bs):
        idx = perm[i:i + a.bs]
        with torch.autocast("cuda", dtype=torch.bfloat16, enabled=os.environ.get("ENC_FP32")!="1"): lg = model(**batch("TRAIN", idx)).logits.float()
        loss = torch.nn.functional.cross_entropy(lg, torch.tensor(ytr[idx]).cuda())
        loss.backward(); torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0); opt.step(); sch.step(); opt.zero_grad(); tl += loss.item() * len(idx)
    pd = predict("DEV"); au = auroc(y(D["DEV"]), pd)
    log.append(dict(epoch=ep + 1, train_loss=tl / n, dev_auroc=float(au), sec=time.time() - t0)); print(log[-1], flush=True)
    if au > best[0]: best = (au, ep + 1, {s: predict(s) for s in ("T1", "T2")})
print("best epoch", best[1], "dev auroc", best[0])
for s in ("T1", "T2"):
    with open(os.path.join(PRED, f"{s}__baseline__enc_{tag}.jsonl"), "w") as f:
        for r, p in zip(D[s], best[2][s]): f.write(json.dumps(dict(tid=r["tid"], label="", fp="baseline", prob=float(p))) + "\n")
    print(s, "auroc", auroc(y(D[s]), best[2][s]))
json.dump(dict(args=vars(a), log=log, best_epoch=best[1], dev_auroc=float(best[0]), n_train=n), open(os.path.join(PRED, f"enc_{tag}_log.json"), "w"), indent=1)
