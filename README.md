# ai-at-home

Local LLM on an RTX 4070 Ti SUPER (16 GB) + 32 GB RAM: NVIDIA Nemotron 3.5 Bolt 74B-A9B
(24GB IQ2 GGUF) on llama.cpp, with MoE expert offloading to RAM, a web UI reachable from the
phone, and web search/browse tools.

## Run

```sh
./setup.sh             # once: write mcp/mcp.json and opencode/opencode.json for this machine (run scripts call it if missing)
./run-bolt.sh          # llama-server on :8080 (web UI + OpenAI API) and SearXNG on 127.0.0.1:8888
./run-qwen.sh          # alternative: Qwen3.6-35B-A3B (MTP speculative decoding), for opencode
./mdns-alias.sh        # optional: publish llm.local for phones on the same Wi-Fi
```

Tuning knobs are documented at the top of `run-bolt.sh` (`NCMOE`, `MOE_CACHE`, `LOAD_MODE`, `CTX`,
`UBATCH`, `SPEC`, `BROWSER`, `SEARCH`, ...); measurements in `docs/llama-cpp-tuning.md`.

## Layout

| Path | What |
|---|---|
| `run-bolt.sh` | Starts llama-server (expert offload, DFlash drafter, MCP tools) and SearXNG |
| `status.sh` | Which model llama-server is running (file, served name, context, MTP, VRAM) |
| `run-qwen.sh` | Qwen3.6-35B-A3B UD-Q4_K_XL (`unsloth/Qwen3.6-35B-A3B-MTP-GGUF`): NCMOE=26, MTP drafts, thinking kept across turns. ~90 t/s code / ~78 prose, 13 GB VRAM. `MODEL=heretic` = uncensored llmfan46 build (MTP kept, NCMOE=25): ~96 / ~79 t/s. `MODEL=q38` = Qwen3.8-27B dense (ISTA GSQ IQ3_S + MTP, all on GPU, 48K ctx): ~78 / ~56 t/s, 15.8 GB peak. `MODEL=q38h` = 0bserverx Heretic build of it, same speed |
| `opencode/opencode.json.in` | Template for opencode/opencode.json (symlinked from `~/.config/opencode/`): local llama.cpp provider, Qwen sampling, reasoning replayed via `interleaved`, web tools via MCP |
| `templates/nemotron-bolt.jinja` | The model's chat template plus today's date in the system prompt (rendered per request with `strftime_now`); `nemotron-bolt.orig.jinja` is the unmodified original |
| `setup.sh` | Writes `mcp/mcp.json` and `opencode/opencode.json` from their `.in` templates (this checkout's path, node), links opencode's config |
| `mcp/mcp.json.in` | MCP servers llama-server exposes as tools |
| `mcp/web/web_tools.py` | `web_search` (SearXNG, DuckDuckGo Lite fallback; reads the top 2 results and attaches the best-matching passages) and `web_fetch` (page → markdown) |
| `mcp/web/render.mjs` | Headless Chromium fallback for `web_fetch` |
| `mcp/mcp-filter.py` | Allowlist proxy for Playwright MCP (`browser_*` tools; blocks unsafe ones) |
| `searxng/run.sh` | Native SearXNG (no Docker) |
| `docs/llama-cpp-tuning.md` | Measured tuning results (expert cache, threads, drafter, thinking modes) |
| `bench/speed.py`, `bench/configs.txt` | Speed benchmark: runs `run-bolt.sh` configs on :8091, results in `bench/results.jsonl` |
| `bench/reasoning.py` | Thinking on / medium / off accuracy and token cost against a running server |
| `bench/agent.py`, `bench/agent-variants.txt`, `bench/agent-tasks/` | Agent benchmark: small coding tasks run through jcode, scored on pass/time/steps |
| `docs/future-benchmarking.md` | Open questions and how to resume the benchmarks |
| `BACKLOG.md` | Things we want to do next |

## Not in git (recreate)

Model download URLs (pinned to a commit) and sha256 sums are in `model.yml`.

| Path | How |
|---|---|
| `models/qwen3.6-35b-a3b/` | `hf download unsloth/Qwen3.6-35B-A3B-MTP-GGUF Qwen3.6-35B-A3B-UD-Q4_K_XL.gguf --local-dir models/qwen3.6-35b-a3b`; for `MODEL=heretic`: `hf download llmfan46/Qwen3.6-35B-A3B-uncensored-heretic-Native-MTP-Preserved-GGUF Qwen3.6-35B-A3B-uncensored-heretic-Native-MTP-Preserved-Q4_K_M.gguf --local-dir models/qwen3.6-35b-a3b` |
| `models/nemotron-bolt/` | `hf download nvidia/NVIDIA-Nemotron-3.5-Bolt-74B-A9B-24GB-GGUF` (+ `-LiLiCorr-GGUF` drafter) |
| `llama.cpp/` | `git clone https://github.com/ggml-org/llama.cpp` (tested at `a55c16e`), `cmake -B build -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=89 && cmake --build build -j` |
| `searxng/src/` | `git clone https://github.com/searxng/searxng searxng/src` (tested at `ef0ec03`) |
| `searxng/.venv/` | `uv venv --python 3.13 searxng/.venv && uv pip install --python searxng/.venv/bin/python -r searxng/src/requirements.txt` |
| `mcp/web/.venv/` | `uv venv --python 3.13 mcp/web/.venv && uv pip install --python mcp/web/.venv/bin/python httpx==0.28.1 trafilatura==2.3.1 pypdf==6.20.0` |
| `mcp/playwright/node_modules/` | `cd mcp/playwright && npm ci && node node_modules/playwright-core/cli.js install chromium` |
