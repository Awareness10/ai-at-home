#!/usr/bin/env bash
# Is the model server up, and with what? Usage: ./status.sh [port]
PORT=${1:-8080}
URL=http://127.0.0.1:$PORT
if ! props=$(curl -sf --max-time 2 "$URL/props"); then
  echo "No llama-server answering on :$PORT"
  pgrep -a llama-server >/dev/null && echo "(a llama-server process exists: still loading?)"
  exit 1
fi
python3 -I - "$props" <<'PY'
import json, sys
d = json.loads(sys.argv[1])
print("model:  ", d.get("model_alias"), f"({d.get('model_path')})")
print("context:", d.get("default_generation_settings", {}).get("n_ctx"))
PY
args=$(ps -o args= -C llama-server | grep -- '--model ' | head -1)
grep -q -- "--spec-type" <<<"$args" && echo "drafter: $(grep -oE -- '--spec-type [^ ]+' <<<"$args" | cut -d' ' -f2), n-max $(grep -oE -- '--spec-draft-n-max [0-9]+' <<<"$args" | cut -d' ' -f2)"
busy=$(curl -sf --max-time 2 "$URL/slots" | python3 -I -c "import json,sys; print('busy' if any(s.get('is_processing') for s in json.load(sys.stdin)) else 'idle')" 2>/dev/null)
echo "slot:    ${busy:-unknown}"
echo "VRAM:    $(nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader)"
