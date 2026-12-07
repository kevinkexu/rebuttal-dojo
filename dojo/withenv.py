"""Run a script with variables taken from an env file, without the shell ever reading (and so possibly echoing) the file.
  python withenv.py <env file> <script.py> [args...]
Lines are `KEY=value` or `export KEY=value`, quotes optional."""
import os, sys, runpy

def load(path):
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if line.startswith("export "): line = line[7:].lstrip()
        if "=" in line and not line.startswith("#"):
            k, v = line.split("=", 1)
            os.environ[k.strip()] = v.strip().strip("\"'")

def from_files():
    """NAME_FILE=<path> in the environment sets NAME to that file's content, so no shell has to `cat` a key."""
    for k in [k for k in os.environ if k.endswith("_FILE") and k.startswith(("RD_", "LOCAL_"))]:
        if os.path.exists(os.environ[k]): os.environ[k[:-5]] = open(os.environ[k], encoding="utf-8").read().strip()

if __name__ == "__main__":
    load(sys.argv[1]); from_files(); script = sys.argv[2]; sys.argv = sys.argv[2:]
    sys.path.insert(0, os.path.dirname(os.path.abspath(script)))
    runpy.run_path(script, run_name="__main__")
