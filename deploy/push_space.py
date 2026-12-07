"""Create or update the Hugging Face Space (needs a PRO account and HF_TOKEN).

  python push_space.py create                 make the Space and its bucket, private until it has been tried
  python push_space.py data <DOJO_ROOT>       upload the library and its embeddings to the bucket (run where those files are)
  python push_space.py volumes                mount the bucket and the thread datasets into the Space
  python push_space.py code <file with the link key>   upload code and page; only the hash of the key leaves this machine
  python push_space.py protected              code stays private, the page becomes reachable by its link
"""
import os, sys, glob, hashlib, tempfile, shutil
from huggingface_hub import HfApi, Volume

api = HfApi()
SPACE = os.environ.get("RD_SPACE") or api.whoami()["name"] + "/rebuttal-dojo"
BUCKET = SPACE   # the private storage carries the same name as the Space
USER = SPACE.split("/")[0]
THREADS = ["iclr", "neurips", "icml", "acl", "colm"]
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
cmd = sys.argv[1]
if cmd == "create":
    api.create_repo(SPACE, repo_type="space", space_sdk="docker", private=True, exist_ok=True)
    api.create_bucket(BUCKET, private=True, exist_ok=True)
elif cmd == "data":
    src = sys.argv[2]
    files = [("data/index_units.jsonl", "lib/data/index_units.jsonl"), ("emb_units_bge-m3.npy", "lib/emb_units_bge-m3.npy"),
             ("emb_units_bge-m3.npy.sig", "lib/emb_units_bge-m3.npy.sig")]
    api.batch_bucket_files(BUCKET, add=[(os.path.join(src, a), b) for a, b in files])
elif cmd == "volumes":
    api.set_space_volumes(SPACE, [Volume(type="bucket", source=BUCKET, mount_path="/data")]
                          + [Volume(type="dataset", source=f"{USER}/rebuttal-{c}", mount_path=f"/threads/{c}") for c in THREADS])
elif cmd == "code":
    key = open(sys.argv[2], encoding="utf-8").read().strip()
    assert len(key) >= 20, "the link key is too short"
    with tempfile.TemporaryDirectory() as d:
        for f in glob.glob(os.path.join(ROOT, "deploy", "space", "*")): shutil.copy(f, d)
        os.makedirs(os.path.join(d, "dojo"))
        for f in glob.glob(os.path.join(ROOT, "dojo", "*.py")) + [os.path.join(ROOT, "dojo", "rubric_lr.json")]: shutil.copy(f, os.path.join(d, "dojo"))
        shutil.copytree(os.path.join(ROOT, "web", "dist"), os.path.join(d, "web", "dist"))
        with open(os.path.join(d, "key.sha256"), "w") as f: f.write(hashlib.sha256(key.encode()).hexdigest())
        api.upload_folder(folder_path=d, repo_id=SPACE, repo_type="space", delete_patterns=["web/dist/**", "dojo/**"])
elif cmd == "protected":
    api.update_repo_settings(SPACE, repo_type="space", visibility="protected")
else:
    sys.exit(__doc__)
print("ok", cmd, SPACE)
