#!/bin/bash
# Retrieval service first (CPU, in this container), then the web server on the port the Space expects.
# Anyone may open the page and runs on their own API key. A visitor who came with the link key (?k=) uses the owner's key,
# which the owner adds as a Space secret (OPENROUTER_API_KEY), up to the budget below.
# Volumes (set by push_space.py): a private bucket at /data holds the library and the spending record, the datasets with the
# full OpenReview threads are mounted read-only under /threads.
set -e
cd "$(dirname "$0")"
export DOJO_ROOT=/data/lib RD_THREADS=/threads RD_SPEND_FILE=/data/state/spend.json RD_DEVICE=cpu OMP_NUM_THREADS=2 RD_RETR_URL=http://127.0.0.1:8765
export RD_PRESETS=$PWD/presets.json RD_BUDGET_USD=5 RD_NO_CACHE=1 RD_LOG_RUNS=0 RD_PUBLIC=1
export RD_CUSTOM_HOSTS=openrouter.ai,api.openai.com,api.deepseek.com,dashscope-intl.aliyuncs.com,api.together.xyz,generativelanguage.googleapis.com
export RD_TOKEN_SHA256=$(cat key.sha256)
export OPENROUTER_OTHER_API_KEY="${OPENROUTER_API_KEY:-}"
python dojo/retr_server.py --port 8765 &
RETR=$!
until python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8765', timeout=3)" 2>/dev/null; do
  kill -0 $RETR || { echo "retrieval service stopped"; exit 1; }
  sleep 3
done
exec python dojo/server.py --host 0.0.0.0 --port 7860
