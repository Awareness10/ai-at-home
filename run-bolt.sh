#!/usr/bin/env bash
# Nemotron 3.5 Bolt 74B-A9B (NVIDIA 24GB IQ2 build) on RTX 4070 Ti SUPER 16GB + 32GB RAM.
# Shared weights, attention/Mamba layers and KV cache live on the GPU; the routed
# experts live in system RAM (--n-cpu-moe), and an LRU cache on the GPU holds the most
# used ones (--moe-cache-mib). See docs/llama-cpp-tuning.md and bench/ for measurements.
#
# Env overrides:
#   NCMOE=88   blocks whose experts go to RAM (88 = all; the GPU expert cache replaces fixed layers)
#   MOE_CACHE  GPU expert cache in MiB (default 5000 with the drafter, 8000 without; 0 = off,
#              then use NCMOE=64). More than ~5000 with the drafter runs out of VRAM on long prompts
#   LOAD_MODE=auto  mmap the model. "none" copies the ~16 GB of RAM experts into process memory:
#              maybe ~10% faster prefill, but Linux can no longer drop those pages under memory
#              pressure (zram swap barely helps), and systemd-oomd killed the server and the whole
#              terminal on 2026-10-26. Keep auto on 32 GB RAM.
#   CACHE_RAM=4096  MiB of RAM for saved conversation states (llama.cpp default 8192). One state is
#              ~2.4 GB here (KV + Mamba checkpoints), so 4096 keeps about one other conversation
#              (e.g. phone chat while jcode runs); 8192 + 16 GB of experts ran out of RAM
#   THREADS=8  CPU threads (= physical cores; 6-7 is slower, 16 is no faster)
#   EFFORT=medium  default thinking for requests that don't set reasoning_effort (web UI chat):
#              minimal = off, low/medium = the model's medium effort, high = full thinking.
#              jcode sends its own (/effort, alt+left/right); see templates/nemotron-bolt.jinja
#   CTX=131072 context length
#   UBATCH=2048 prompt batch (2048 ≈ 2x faster prompt processing than 512, needs ~1GB more VRAM)
#   SPEC=1     DFlash speculative decoding with the LiLiCorr drafter (0 to disable)
#   DRAFT_N=3  max draft tokens per step (3 = best balance of code vs prose speed)
#   VISION=0   load the vision projector (1 to enable; kept on CPU)
#   SEARCH=1   start the local SearXNG search engine (searxng/run.sh) with the model
#   BROWSER=1  give the model a headless web browser (Playwright MCP, allowlisted tools; see mcp/mcp.json)
#   PORT=8080
#   HOST=0.0.0.0 listen address (0.0.0.0 = reachable from LAN, e.g. http://llm.local:8080; 127.0.0.1 = this PC only)
set -euo pipefail
cd "$(dirname "$0")"
[[ -f mcp/mcp.json ]] || ./setup.sh   # machine-specific configs from mcp/mcp.json.in etc.
D=models/nemotron-bolt
NCMOE=${NCMOE:-88}
CTX=${CTX:-131072}
SPEC=${SPEC:-1}
if [[ $SPEC == 1 ]]; then MOE_CACHE=${MOE_CACHE:-5000}; else MOE_CACHE=${MOE_CACHE:-8000}; fi
LOAD_MODE=${LOAD_MODE:-auto}
CACHE_RAM=${CACHE_RAM:-4096}
THREADS=${THREADS:-8}
VISION=${VISION:-0}
BROWSER=${BROWSER:-1}
SEARCH=${SEARCH:-1}
PORT=${PORT:-8080}
HOST=${HOST:-0.0.0.0}

args=(
  --model "$D/NVIDIA-Nemotron-3.5-Bolt-74B-A9B-24GB.gguf"
  --ctx-size "$CTX" --parallel 1
  -ngl 999 --n-cpu-moe "$NCMOE" --moe-cache-mib "$MOE_CACHE" -t "$THREADS"
  --load-mode "$LOAD_MODE" --cache-ram "$CACHE_RAM"
  --batch-size "${BATCH:-2048}" --ubatch-size "${UBATCH:-2048}"
  --cache-type-k q8_0 --cache-type-v q8_0
  --flash-attn on --jinja
  --chat-template-file templates/nemotron-bolt.jinja   # model template + today's date
  --alias nemotron-bolt
  --temp 1.0 --top-p 0.95
  --reasoning-effort "${EFFORT:-medium}"
  --host "$HOST" --port "$PORT"
)
if [[ $SPEC == 1 ]]; then
  args+=(--spec-type draft-dflash --spec-draft-n-max "${DRAFT_N:-3}"
         --spec-draft-model "$D/NVIDIA-Nemotron-3.5-Bolt-74B-A9B-24GB-LiLiCorr.gguf"
         --spec-draft-ngl 999)
fi
if [[ $VISION == 1 ]]; then
  args+=(--mmproj "$D/mmproj-NVIDIA-Nemotron-3.5-Bolt-74B-A9B-24GB.gguf" --no-mmproj-offload)
fi
if [[ $BROWSER == 1 ]]; then
  args+=(--mcp-servers-config mcp/mcp.json)
fi
# SearXNG (web_search backend) runs only while the model runs. If one is already
# up (e.g. started by hand), leave it alone and don't stop it on exit.
SEARX_PID=""
if [[ $SEARCH == 1 ]] && ! curl -sf -o /dev/null --max-time 2 http://127.0.0.1:8888/healthz; then
  ./searxng/run.sh > "${XDG_RUNTIME_DIR:-/tmp}/searxng.log" 2>&1 &
  SEARX_PID=$!
  echo "Started SearXNG (pid $SEARX_PID, log ${XDG_RUNTIME_DIR:-/tmp}/searxng.log)"
fi
cleanup() { [[ -n $SEARX_PID ]] && kill "$SEARX_PID" 2>/dev/null; }
trap cleanup EXIT

# Run the server as a child so Ctrl+C / kill of this script also stops it,
# and stopping the server (e.g. pkill -x llama-server) also stops SearXNG.
# setsid: Ctrl+C reaches only this script, which forwards one TERM. Without it the server
# got SIGINT from the terminal plus TERM from the trap, took that as "second interrupt",
# exited from inside its signal handler and could crash and hang while holding the VRAM.
setsid ./llama.cpp/build/bin/llama-server "${args[@]}" "$@" &
LLAMA_PID=$!
trap 'kill -TERM "$LLAMA_PID" 2>/dev/null' INT TERM
wait "$LLAMA_PID"; status=$?
wait "$LLAMA_PID" 2>/dev/null   # if a signal interrupted the first wait
exit "$status"
