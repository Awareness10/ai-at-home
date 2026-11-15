#!/usr/bin/env bash
# Qwen3.6-35B-A3B (unsloth UD-Q4_K_XL, MTP build) on RTX 4070 Ti SUPER 16GB + 32GB RAM.
# Same layout as run-bolt.sh: shared weights, attention/DeltaNet layers and KV cache on the GPU,
# routed experts of the last NCMOE blocks in system RAM, plus an optional GPU LRU expert cache.
# Speculative decoding uses the model's own multi-token-prediction head (no separate drafter).
# Meant for opencode (see opencode.json / docs/qwen3.6.md) and the llama.cpp web UI.
#
# Env overrides:
#   MODEL=heretic  (default) stock = unsloth UD-Q4_K_XL; heretic = llmfan46 uncensored-heretic Native-MTP-Preserved
#              Q4_K_M (10/100 refusals vs 83, KL 0.0015; keeps the MTP head);
#              q38 = Qwen3.8-27B dense, ISTA GSQ-RCO IQ3_S + MTP (11.3 GB, fully on the GPU, temp 1.0,
#              served as qwen3.8-27b; EFFORT=medium default, the template's own default is xhigh);
#              q38h = same, but 0bserverx RVN Heretic GSQ-RCO IQ3_S + MTP (refusals 0-1/100, KL ~0.0085)
#   NCMOE      blocks (of 40) whose experts stay in RAM; the rest live on the GPU (default 26 stock, 25 heretic)
#   MOE_CACHE  GPU expert cache in MiB for the RAM experts (0 = off)
#   CTX=131072 context length (native 262144; KV is small: 10 of 40 layers have attention)
#   SPEC=1     MTP speculative decoding (0 to disable); DRAFT_N max draft tokens per step
#   THINK=1    thinking on by default (0 = off); a request can override with
#              chat_template_kwargs.enable_thinking. Thinking from earlier turns is kept in the
#              prompt (preserve_thinking), so the client must send reasoning_content back
#   BUDGET=8192 max thinking tokens per reply when the request doesn't set reasoning_budget_tokens
#              (opencode variants off/low/medium/high send none/512/2048/8192); -1 = unlimited
#   TEMP/TOP_P/TOP_K/PRESENCE  sampling defaults; Qwen's "precise coding, thinking" preset.
#              For general chat Qwen recommends TEMP=1.0 PRESENCE=1.5
#   LOAD_MODE, CACHE_RAM, THREADS, UBATCH, SEARCH, BROWSER, PORT, HOST: as in run-bolt.sh
set -euo pipefail
cd "$(dirname "$0")"
[[ -f mcp/mcp.json ]] || ./setup.sh   # machine-specific configs from mcp/mcp.json.in etc.
D=models/qwen3.6-35b-a3b; ALIAS=qwen3.6-35b-a3b; extra=()
case ${MODEL:=heretic} in
  q38|q38h) D=models/qwen3.8-27b; ALIAS=qwen3.8-27b; GGUF=Qwen3.8-27B-GSQ-RCO-IQ3_S-mtp.gguf
           [[ $MODEL == q38h ]] && GGUF=RVN-Qwen3.8-27B-Heretic-GSQ-RCO-IQ3_S-mtp.gguf
           NCMOE=0; TEMP=${TEMP:-1.0}; CTX=${CTX:-49152}; UBATCH=${UBATCH:-512};  # 64K / ub 2048 OOM; 48K peaks 15.8 GB
           extra=(--reasoning-effort "${EFFORT:-medium}") ;;  # dense: no experts
  stock)   GGUF=Qwen3.6-35B-A3B-UD-Q4_K_XL.gguf; NCMOE=${NCMOE:-26} ;;   # 20 OOMs
  heretic) GGUF=Qwen3.6-35B-A3B-uncensored-heretic-Native-MTP-Preserved-Q4_K_M.gguf; NCMOE=${NCMOE:-25} ;;  # smaller file
  *) echo "MODEL must be stock, heretic, q38 or q38h" >&2; exit 2 ;;
esac
MOE_CACHE=${MOE_CACHE:-0}
CTX=${CTX:-131072}
SPEC=${SPEC:-1}
THINK=${THINK:-1}
LOAD_MODE=${LOAD_MODE:-auto}
CACHE_RAM=${CACHE_RAM:-4096}
THREADS=${THREADS:-8}
BROWSER=${BROWSER:-1}
SEARCH=${SEARCH:-1}
PORT=${PORT:-8080}
HOST=${HOST:-0.0.0.0}

args=(
  --model "$D/$GGUF"
  --ctx-size "$CTX" --parallel 1          # MTP does not support -np > 1
  -ngl 999 --n-cpu-moe "$NCMOE" --moe-cache-mib "$MOE_CACHE" -t "$THREADS"
  --load-mode "$LOAD_MODE" --cache-ram "$CACHE_RAM"
  --batch-size "${BATCH:-2048}" --ubatch-size "${UBATCH:-2048}"
  --cache-type-k q8_0 --cache-type-v q8_0
  --flash-attn on --jinja
  --reasoning "$([[ $THINK == 1 ]] && echo on || echo off)"
  --chat-template-kwargs '{"preserve_thinking":true}'
  --reasoning-budget "${BUDGET:-8192}"
  --alias "$ALIAS" "${extra[@]}"
  --temp "${TEMP:-0.6}" --top-p "${TOP_P:-0.95}" --top-k "${TOP_K:-20}" --min-p 0
  --presence-penalty "${PRESENCE:-0.0}"
  --host "$HOST" --port "$PORT"
)
if [[ $SPEC == 1 ]]; then
  args+=(--spec-type draft-mtp --spec-draft-n-max "${DRAFT_N:-2}")
fi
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
trap 'kill -TERM "$LLAMA_PID" 2>/dev/null' INT TERM
wait "$LLAMA_PID"; status=$?
wait "$LLAMA_PID" 2>/dev/null
exit "$status"
