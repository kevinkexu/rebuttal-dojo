"""Publish the library and evaluation sets as a Hugging Face dataset with the same name as the Space.

  python push_dataset.py <DOJO_ROOT>     needs HF_TOKEN; the embeddings are copied from the Space's bucket
"""
import os, sys, glob
from huggingface_hub import HfApi

api = HfApi()
REPO = os.environ.get("RD_DATASET") or api.whoami()["name"] + "/rebuttal-dojo"
HERE = os.path.dirname(os.path.abspath(__file__))
src = sys.argv[1]
api.create_repo(REPO, repo_type="dataset", private=False, exist_ok=True)
api.upload_file(path_or_fileobj=os.path.join(HERE, "dataset", "README.md"), path_in_repo="README.md", repo_id=REPO, repo_type="dataset")
api.upload_folder(folder_path=src, repo_id=REPO, repo_type="dataset",
                  allow_patterns=["data/index_units.jsonl", "data/test_T1.jsonl", "data/test_T2.jsonl", "data/test_DEV.jsonl", "data/test_TRAIN.jsonl",
                                  "judge/judge_T*.json", "judge/qtype_T2.json", "judge_check/pool.json", "judge_check/judge.json",
                                  "eval_steps/labels_items.json", "eval_steps/labels_judge.json", "eval_steps/parser_items.json", "eval_steps/parser_judge.json", "eval_steps/coach_gaps.json"])
for f in ["emb_units_bge-m3.npy", "emb_units_bge-m3.npy.sig"]:
    api.copy_files(f"hf://buckets/{REPO}/lib/{f}", f"hf://datasets/{REPO}/{f}")
print("ok", REPO)
