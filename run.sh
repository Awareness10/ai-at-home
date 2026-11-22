#!/usr/bin/env bash
# Inkling 2 Mini (26B MoE, 3.4B active, looped core) on an RTX 4070 Ti SUPER 16 GB, fully on the GPU,
# with the DSpark drafter for speculative decoding. Starts llama-server (OpenAI API + web UI on :8080),
# the local SearXNG search engine and the web/browser tools. Measurements: docs/inkling.md.
#
# Needs the patched llama.cpp from scripts/build-llama.sh and the files in model.yml
# (the drafter is made by scripts/make-drafter.sh).
#
# Env overrides:
#   CTX=49152     context length (15.5 GB peak). CTX=57344 also fits (15.8 GB) if nothing else uses VRAM;
#                 64K + drafter OOMs. SPEC=0 CTX=65536 gives 64K at ~64 t/s flat (no drafter)
#   UBATCH=512    prompt batch; 1024 is 3% faster prompt processing for 350 MB more VRAM
#   SPEC=1        DSpark speculative decoding (0 = off). +30-70% on code and real tasks, -8% on prose
#   DRAFT_N=3     draft tokens per step. Keep it fixed: every change of the verification batch size
#                 rebuilds the compute graph (~25 ms), so 3 beats 2, 4 and adaptive schemes
#   EFFORT=medium default thinking effort for requests without reasoning_effort
#                 (none/minimal/low/medium/high/xhigh). The template's own default is high (0.9),
#                 and Inkling ignores enable_thinking
#   ALIAS=inkling-2-mini  model name in /v1/models (opencode's model id)
#   THREADS=8, CACHE_RAM=4096 (MiB of saved conversation states), LOAD_MODE=auto (mmap; see
#                 docs/model-history.md for the out-of-memory kill that "none" caused)
#   SEARCH=1      start SearXNG (searxng/run.sh) for the web_search tool
#   BROWSER=1     web_search/web_fetch + headless browser tools (MCP, mcp/mcp.json)
#   PORT=8080, HOST=0.0.0.0 (0.0.0.0 = reachable from the LAN/Tailscale; 127.0.0.1 = this PC only)
# Extra arguments are passed to llama-server.
set -euo pipefail
cd "$(dirname "$0")"
[[ -f mcp/mcp.json ]] || ./setup.sh   # machine-specific configs from the *.in templates
D=models/inkling-2-mini
CTX=${CTX:-49152}
UBATCH=${UBATCH:-512}
SPEC=${SPEC:-1}
BROWSER=${BROWSER:-1}
SEARCH=${SEARCH:-1}
PORT=${PORT:-8080}
HOST=${HOST:-0.0.0.0}

args=(
  --model "$D/Inkling-2-Mini-Uncensored-AD-IQ3_S.gguf"
  --alias "${ALIAS:-inkling-2-mini}"
  --ctx-size "$CTX" --parallel 1
  # Every expert on the GPU: blocks 6-17 run 3 times per token, so each block in RAM costs ~5%.
  # (--n-cpu-moe counts the 48 unrolled layers; if you must offload, use -ot on blocks 18-23.)
  -ngl 999 -fit off -t "${THREADS:-8}"
  --load-mode "${LOAD_MODE:-auto}" --cache-ram "${CACHE_RAM:-4096}"
  --batch-size 2048 --ubatch-size "$UBATCH"
  --cache-type-k q8_0 --cache-type-v q8_0
  --flash-attn on --jinja
  --reasoning-effort "${EFFORT:-medium}"
  # Thinking Machines / Unsloth recommendation: no truncation
  --temp 1.0 --top-p 1.0 --top-k 0 --min-p 0
  --host "$HOST" --port "$PORT"
)
if [[ $SPEC == 1 ]]; then
  args+=(--spec-type draft-dspark --spec-draft-model "$D/dspark-Inkling-2-Mini-Q4_0.gguf"
         --spec-draft-n-max "${DRAFT_N:-3}" --spec-draft-ngl 999
         # small draft batch + q4_0 draft KV: the f16 defaults overflow 16 GB
         --spec-draft-n-ubatch 64 --spec-draft-type-k q4_0 --spec-draft-type-v q4_0)
fi
if [[ $BROWSER == 1 ]]; then
  args+=(--mcp-servers-config mcp/mcp.json)
  # llama.cpp refuses MCP tools on a non-loopback address without an API key. The phone reaches the
  # web UI over LAN/Tailscale and the firewall only allows those, so allow it there.
  [[ $HOST == 127.0.0.1 || $HOST == localhost ]] || args+=(--allow-unauthenticated-tools)
fi

SEARX_PID=""
if [[ $SEARCH == 1 ]] && ! curl -sf -o /dev/null --max-time 2 http://127.0.0.1:8888/healthz; then
  ./searxng/run.sh > "${XDG_RUNTIME_DIR:-/tmp}/searxng.log" 2>&1 &
  SEARX_PID=$!
  echo "Started SearXNG (pid $SEARX_PID, log ${XDG_RUNTIME_DIR:-/tmp}/searxng.log)"
fi
cleanup() { [[ -n $SEARX_PID ]] && kill "$SEARX_PID" 2>/dev/null; }
trap cleanup EXIT

# llama-server runs in its own session and gets exactly one TERM: when Ctrl+C reached both this
# script and the server, the server saw a "second interrupt", crashed and kept holding the VRAM.
setsid ./llama.cpp/build/bin/llama-server "${args[@]}" "$@" &
LLAMA_PID=$!
trap 'kill -TERM "$LLAMA_PID" 2>/dev/null' INT TERM
wait "$LLAMA_PID"; status=$?
wait "$LLAMA_PID" 2>/dev/null
exit "$status"
