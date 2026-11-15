#!/usr/bin/env bash
# Which model is llama-server running? Usage: ./status.sh [port]
PORT=${1:-8080}
if ! props=$(curl -sf --max-time 2 "http://127.0.0.1:$PORT/props"); then
  echo "No llama-server answering on :$PORT"
  pgrep -a llama-server >/dev/null && echo "(a llama-server process exists: still loading?)"
  exit 1
fi
python3 -c '
import json, sys
d = json.loads(sys.argv[1])
s = d.get("default_generation_settings", {})
print("model:  ", d.get("model_path"))
print("served: ", d.get("model_alias"), " (pick this model in opencode)")
print("context:", s.get("n_ctx"))
' "$props"
args=$(ps -o args= -C llama-server | head -1)
grep -q -- "--spec-type" <<<"$args" && echo "spec:    $(grep -oE -- '--spec-type [^ ]+' <<<"$args" | cut -d' ' -f2)"
echo "VRAM:    $(nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader)"
