#!/usr/bin/env bash
# Start llama-server (OpenAI API + web UI on :8080) with one of the tuned models, plus the local SearXNG
# search engine and the web/browser tools. Measurements: docs/qwen4.md and docs/inkling.md.
#
#   MODEL=qwen4    (default) Swift-Qwen4-35B-A3B Uncensored Heretic, UD-Q4_K_XL: 35B MoE (3B active) with a
#                  20B n-gram table read from disk on demand; part of the experts in RAM; built-in MTP drafter.
#                  Swift is Qwen4 trained to think less, see docs/benchmarking.md
#   MODEL=qwen4-v2 the default up to and including v3.1.0: Qwen4-35B-A3B Uncensored Heretic v2, same settings, effort high
#   MODEL=inkling  Inkling 2 Mini Uncensored IQ3_S (26B MoE, 3.4B active), fully on the GPU, DSpark drafter
#
# Needs llama.cpp from scripts/build-llama.sh and the files in model.yml.
#
# Common env overrides:
#   CTX           context length (qwen4: 131072, inkling: 49152). See the model sections below
#   UBATCH        prompt batch (qwen4: 2048, inkling: 512)
#   SPEC=1        speculative decoding (0 = off)
#   DRAFT_N       draft tokens per step (qwen4: 2, inkling: 3)
#   EFFORT        default thinking effort for requests without reasoning_effort
#                 (qwen4: xhigh / high / low / off, default xhigh, qwen4-v2: high; inkling: none/minimal/low/medium/high/xhigh)
#   ALIAS         model name in /v1/models (opencode's model id): qwen4-35b-a3b / inkling-2-mini
#   THREADS=8, CACHE_RAM=4096 (MiB of saved conversation states), LOAD_MODE=auto (mmap; see
#                 docs/model-history.md for the out-of-memory kill that "none" caused)
#   SEARCH=1      start SearXNG (searxng/run.sh) for the web_search tool
#   BROWSER=1     web_search/web_fetch + headless browser tools (MCP, mcp/mcp.json)
#   PORT=8080, HOST=0.0.0.0 (0.0.0.0 = reachable from the LAN/Tailscale; 127.0.0.1 = this PC only)
# Qwen4 only (VRAM: 15.2 GB peak at the defaults; every 1000 MiB of MOE_CACHE is ~+8 t/s):
#   CPU_MOE=41    expert layers kept in RAM (the first N of 41; layer 40 is the MTP layer). All of them:
#                 the cache below beats fixed expert layers on the GPU (74 vs 94 t/s code at the same VRAM)
#   MOE_CACHE=6500  MiB of VRAM for an LRU cache of the experts in RAM (0 = off: 55 t/s)
#   MOE_CPU_SHARE=0.5  share of cache misses computed on the CPU instead of uploaded to the GPU
#   Longer context: the prompt compute buffer grows with CTX x UBATCH, so lower both UBATCH and MOE_CACHE:
#     CTX=196608 UBATCH=1024 MOE_CACHE=5000 (prefill 1000 t/s), CTX=262144 UBATCH=512 MOE_CACHE=4500 (600 t/s)
# Extra arguments are passed to llama-server.
set -euo pipefail
cd "$(dirname "$0")"
[[ -f mcp/mcp.json ]] || ./setup.sh   # machine-specific configs from the *.in templates
MODEL=${MODEL:-qwen4}
SPEC=${SPEC:-1}
BROWSER=${BROWSER:-1}
SEARCH=${SEARCH:-1}
PORT=${PORT:-8080}
HOST=${HOST:-0.0.0.0}

common=(
  --parallel 1 -ngl 999 -fit off -t "${THREADS:-8}"
  --load-mode "${LOAD_MODE:-auto}" --cache-ram "${CACHE_RAM:-4096}"
  --batch-size 2048
  --cache-type-k q8_0 --cache-type-v q8_0
  --flash-attn on --jinja
  # opencode ends a run at its step limit with an assistant message that asks for a summary. By default
  # llama-server continues such a message instead of answering it, and the run ends without a word
  --no-prefill-assistant
  --host "$HOST" --port "$PORT"
)

case $MODEL in
qwen4 | qwen4-v2)
  FILE=models/qwen4-35b-a3b-swift/Swift-Qwen4-35B-A3B-Uncensored-Heretic-UD-Q4_K_XL-00001-of-00002.gguf
  DEFAULT_EFFORT=xhigh
  if [[ $MODEL == qwen4-v2 ]]; then
    FILE=models/qwen4-35b-a3b/Qwen4-35B-A3B-Uncensored-Heretic-v2-UD-Q4_K_XL-00001-of-00002.gguf
    DEFAULT_EFFORT=high
  fi
  args=(
    --model "$FILE"
    --alias "${ALIAS:-qwen4-35b-a3b}"
    --ctx-size "${CTX:-131072}" --ubatch-size "${UBATCH:-2048}"
    # The 20B n-gram table (11 GB, file 2 of 2) stays on disk: only the rows a prompt uses are read
    # (needs mmap: LOAD_MODE auto or mmap)
    -ot per_layer_token_embd=CPU --lazy-mode on
    --n-cpu-moe "${CPU_MOE:-41}" --moe-cache-mib "${MOE_CACHE:-6500}" --moe-cache-cpu-share "${MOE_CPU_SHARE:-0.5}"
    # The model's own template accepts only xhigh/high/low/off; ours adds aliases (none, minimal, medium)
    --chat-template-file templates/qwen4.jinja
    --reasoning-effort "${EFFORT:-$DEFAULT_EFFORT}"
    # Qwen's recommendation for thinking mode
    --temp 1.0 --top-p 0.95 --top-k 20 --min-p 0
  )
  # Built-in MTP layer (Qwen's 2026-12-07 version; v2's was replaced with scripts/graft_mtp.py). 2 drafts beat 3 on prose
  if [[ $SPEC == 1 ]]; then
    args+=(--spec-type draft-mtp --spec-draft-n-max "${DRAFT_N:-2}")
  fi
  ;;
inkling)
  D=models/inkling-2-mini
  # Every expert on the GPU: blocks 6-17 run 3 times per token, so each block in RAM costs ~5%.
  # CTX=57344 also fits (15.8 GB) if nothing else uses VRAM; 64K + drafter OOMs.
  # SPEC=0 CTX=65536 gives 64K without the drafter.
  args=(
    --model "$D/Inkling-2-Mini-Uncensored-AD-IQ3_S.gguf"
    --alias "${ALIAS:-inkling-2-mini}"
    --ctx-size "${CTX:-49152}" --ubatch-size "${UBATCH:-512}"
    # The template's own default is high (0.9), and Inkling ignores enable_thinking
    --reasoning-effort "${EFFORT:-medium}"
    # Thinking Machines / Unsloth recommendation: no truncation
    --temp 1.0 --top-p 1.0 --top-k 0 --min-p 0
  )
  if [[ $SPEC == 1 ]]; then
    # DRAFT_N: keep it fixed: every change of the verification batch size rebuilds the compute graph
    # (~25 ms), so 3 beats 2, 4 and adaptive schemes. Small draft batch + q4_0 draft KV: the f16
    # defaults overflow 16 GB.
    args+=(--spec-type draft-dspark --spec-draft-model "$D/dspark-Inkling-2-Mini-Q4_0.gguf"
           --spec-draft-n-max "${DRAFT_N:-3}" --spec-draft-ngl 999
           --spec-draft-n-ubatch 64 --spec-draft-type-k q4_0 --spec-draft-type-v q4_0)
  fi
  ;;
*) echo "unknown MODEL=$MODEL (qwen4, qwen4-v2 or inkling)" >&2; exit 1 ;;
esac
args+=("${common[@]}")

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
# A trapped signal interrupts wait, so wait again until the server is really gone (VRAM freed).
# "|| status" keeps set -e from ending the script at the interrupted wait.
status=0; wait "$LLAMA_PID" || status=$?
while kill -0 "$LLAMA_PID" 2>/dev/null; do
  status=0; wait "$LLAMA_PID" || status=$?
done
exit "$status"
