"""Shared helpers for Rebuttal Dojo data prep and evaluation (runs in WSL)."""
import os, json, re, random, collections
from huggingface_hub import hf_hub_download

TOK = os.environ.get("HF_READ_TOKEN") or os.environ.get("HF_TOKEN")
OUT = os.environ.get("DOJO_ROOT") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "exp")
DATA = os.path.join(OUT, "data")
os.makedirs(DATA, exist_ok=True)

INDEX_SETS = [("iclr", 2023), ("iclr", 2024), ("iclr", 2025), ("icml", 2025),
              ("neurips", 2023), ("neurips", 2024), ("neurips", 2025),
              ("neurips-db", 2024), ("neurips-db", 2025)]
TEST_SETS = {"T1": ("iclr", 2026), "T2": ("neurips", 2026)}

def repo_of(conf):
    return "xxxxxxk/rebuttal-" + ("neurips" if conf.startswith("neurips") else conf)

def hf(conf, path):
    try:   # cached copy first: avoids one HEAD request per file (HF rate-limits those)
        return hf_hub_download(repo_of(conf), path, repo_type="dataset", token=TOK, local_files_only=True)
    except Exception:
        return hf_hub_download(repo_of(conf), path, repo_type="dataset", token=TOK)

def load_jsonl(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]

def load_index(conf, year):
    return load_jsonl(hf(conf, f"index/{conf}_{year}.jsonl"))

def load_qwen_tags(conf, year):
    return {d["id"]: d for d in load_jsonl(hf(conf, f"index/tags_qwen_{conf}_{year}.jsonl"))}

def load_gpt_tags(conf, year):
    try:
        return {d["id"]: d for d in load_jsonl(hf(conf, f"index/tags_{conf}_{year}.jsonl"))}
    except Exception:
        return {}

def suffix(name):
    return name.split("_")[-1] if name else name

def dump_jsonl(rows, p):
    with open(p, "w", encoding="utf-8") as f:
        for r in rows: f.write(json.dumps(r, ensure_ascii=False) + "\n")
