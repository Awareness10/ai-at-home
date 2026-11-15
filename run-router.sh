#!/usr/bin/env bash
# Router mode: one llama-server on :8080 that starts the model each request asks for, using the
# presets in models.ini (qwen3.6-heretic, qwen3.6, qwen3.8-heretic, qwen3.8, nemotron-bolt).
# Only one model is loaded at a time; asking for another one unloads the current model first
# (a switch takes a while, then runs at full speed). Pick the model in opencode or the web UI.
#
# Env overrides:
#   DEFAULT=qwen3.6-heretic  model loaded at startup (DEFAULT= to start empty)
#   SEARCH=1, BROWSER=1, PORT=8080, HOST=0.0.0.0: as in run-qwen.sh
set -euo pipefail
cd "$(dirname "$0")"
[[ -f mcp/mcp.json ]] || ./setup.sh
BROWSER=${BROWSER:-1}
SEARCH=${SEARCH:-1}
PORT=${PORT:-8080}
HOST=${HOST:-0.0.0.0}
DEFAULT=${DEFAULT-qwen3.6-heretic}

args=(--models-preset models.ini --models-max 1 --host "$HOST" --port "$PORT")
if [[ $BROWSER == 1 ]]; then
  args+=(--mcp-servers-config mcp/mcp.json)
fi
SEARX_PID=""
if [[ $SEARCH == 1 ]] && ! curl -sf -o /dev/null --max-time 2 http://127.0.0.1:8888/healthz; then
  ./searxng/run.sh > "${XDG_RUNTIME_DIR:-/tmp}/searxng.log" 2>&1 &
  SEARX_PID=$!
  echo "Started SearXNG (pid $SEARX_PID, log ${XDG_RUNTIME_DIR:-/tmp}/searxng.log)"
fi
cleanup() { [[ -n $SEARX_PID ]] && kill "$SEARX_PID" 2>/dev/null; }
trap cleanup EXIT

# setsid + one forwarded TERM: see run-bolt.sh (avoids the "second interrupt" hang holding VRAM).
setsid ./llama.cpp/build/bin/llama-server "${args[@]}" "$@" &
LLAMA_PID=$!
if [[ -n $DEFAULT ]]; then   # load the default model once the router answers
  ( for _ in $(seq 60); do curl -sf -o /dev/null "http://127.0.0.1:$PORT/health" && break; sleep 1; done
    curl -sf -o /dev/null -X POST "http://127.0.0.1:$PORT/models/load" -H 'Content-Type: application/json' \
         -d "{\"model\":\"$DEFAULT\"}" || echo "could not preload $DEFAULT" >&2 ) &
fi
trap 'kill -TERM "$LLAMA_PID" 2>/dev/null' INT TERM
wait "$LLAMA_PID"; status=$?
wait "$LLAMA_PID" 2>/dev/null
exit "$status"
