#!/usr/bin/env bash
# Which model is llama-server running? Works for run-qwen.sh / run-bolt.sh and router mode
# (run-router.sh). Usage: ./status.sh [port]
PORT=${1:-8080}
URL=http://127.0.0.1:$PORT
if ! models=$(curl -sf --max-time 2 "$URL/models" || curl -sf --max-time 2 "$URL/v1/models"); then
  echo "No llama-server answering on :$PORT"
  pgrep -a llama-server >/dev/null && echo "(a llama-server process exists: still loading?)"
  exit 1
fi
python3 - "$URL" "$models" <<'PY'
import json, sys, urllib.request, urllib.parse
url, models = sys.argv[1], json.loads(sys.argv[2])["data"]
router = any("status" in m for m in models)
if router:
    loaded = [m["id"] for m in models if m["status"]["value"] == "loaded"]
    print("mode:    router (models.ini); switches model on request")
    print("loaded: ", ", ".join(loaded) or "none")
    print("models: ", ", ".join(m["id"] for m in models))
    query = "?model=" + urllib.parse.quote(loaded[0]) if loaded else None
else:
    print("mode:    single model")
    query = ""
if query is not None:
    d = json.load(urllib.request.urlopen(url + "/props" + query, timeout=5))
    print("file:   ", d.get("model_path"))
    if not router:
        print("served: ", d.get("model_alias"))
    print("context:", d.get("default_generation_settings", {}).get("n_ctx"))
PY
args=$(ps -o args= -C llama-server | grep -- '--model ' | head -1)
grep -q -- "--spec-type" <<<"$args" && echo "spec:    $(grep -oE -- '--spec-type [^ ]+' <<<"$args" | cut -d' ' -f2)"
echo "VRAM:    $(nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader)"
