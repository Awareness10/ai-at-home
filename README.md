# ai-at-home

Run large open-weight LLMs on one consumer PC and use them for chat (from a phone, too) and for
coding agents. The models are bigger than the GPU's memory, so most of each model sits in system RAM
and llama.cpp keeps the parts that matter most on the GPU (MoE expert offloading).

Built for an RTX 4070 Ti SUPER (16 GB) + Ryzen 7 7700X + 32 GB RAM on Linux. On other hardware the
scripts work, but the memory settings will need retuning.

## Models

| Command | Model | Speed (code / prose) | Context | Notes |
|---|---|---|---|---|
| `./run-qwen.sh` | Qwen3.6-35B-A3B, uncensored "heretic" build | ~96 / ~79 tok/s | 128K | **Default for coding.** Fast, long context |
| `MODEL=stock ./run-qwen.sh` | Qwen3.6-35B-A3B, original | ~90 / ~78 tok/s | 128K | |
| `MODEL=q38h ./run-qwen.sh` | Qwen3.8-27B, heretic | ~78 / ~58 tok/s | 48K | Newer and dense; good for short, hard tasks. VRAM is nearly full |
| `MODEL=q38 ./run-qwen.sh` | Qwen3.8-27B, original | ~78 / ~56 tok/s | 48K | |
| `./run-bolt.sh` | Nemotron 3.5 Bolt 74B-A9B | ~97 / ~68 tok/s | 128K | The first setup; general chat |

`./run-router.sh` serves **all of them** on one port and switches automatically: whichever model a
request names (picked in opencode or the web UI) gets loaded, replacing the current one. A switch takes
~10 s, and the first minute after switching between Qwen3.6 and Qwen3.8 is slower while the model's
data reloads into RAM. Under the router, Qwen3.8 gets 32K context (the router itself needs some VRAM).

All of them start an OpenAI-compatible API and a chat web UI on port **8080**, plus a local
search engine (SearXNG) and web search/fetch/browser tools the model can use. Only one model
runs at a time (they all need the whole GPU).

## Setup from scratch

You need an NVIDIA GPU with the CUDA toolkit, [`uv`](https://docs.astral.sh/uv/), Node.js and the
Hugging Face CLI (`hf`). Downloads total ~12-25 GB per model.

```sh
# 1. llama.cpp with CUDA (CUDA_ARCHITECTURES=89 is the RTX 40 series)
git clone https://github.com/ggml-org/llama.cpp && cd llama.cpp
cmake -B build -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=89 && cmake --build build -j && cd ..

# 2. A model: URLs and sha256 sums for every file are in model.yml. For the default:
hf download llmfan46/Qwen3.6-35B-A3B-uncensored-heretic-Native-MTP-Preserved-GGUF \
  Qwen3.6-35B-A3B-uncensored-heretic-Native-MTP-Preserved-Q4_K_M.gguf --local-dir models/qwen3.6-35b-a3b

# 3. Web tools: search engine, page fetcher, headless browser
git clone https://github.com/searxng/searxng searxng/src
uv venv --python 3.13 searxng/.venv && uv pip install --python searxng/.venv/bin/python -r searxng/src/requirements.txt
uv venv --python 3.13 mcp/web/.venv && uv pip install --python mcp/web/.venv/bin/python httpx==0.28.1 trafilatura==2.3.1 pypdf==6.20.0
(cd mcp/playwright && npm ci && node node_modules/playwright-core/cli.js install chromium)

# 4. Machine-specific config (paths to this folder and to node); also links the opencode config
./setup.sh
```

Tested with llama.cpp `a55c16e` and SearXNG `ef0ec03`. Without the web tools, start with
`SEARCH=0 BROWSER=0`.

## Daily use

Start the server as a separate systemd unit, so an out-of-memory kill can't take your terminal with it:

```sh
systemd-run --user --unit=ai-qwen --collect -p WorkingDirectory=$PWD ./run-router.sh  # all models, switch on demand
systemd-run --user --unit=ai-qwen --collect -p WorkingDirectory=$PWD env MODEL=q38h ./run-qwen.sh  # or: one model
systemctl --user stop ai-qwen      # stop
./status.sh                        # which model is loaded, context, VRAM
```

- **Chat**: open http://localhost:8080. From a phone on the same Wi-Fi, use the PC's IP address,
  or run `./mdns-alias.sh` and open http://llm.local:8080.
- **Coding agent**: run [`opencode`](https://opencode.ai) in any project. Pick a model with `ctrl+p` →
  model (with the router, the server follows; with a single-model script, pick the one that's running), and switch thinking levels (`off` / `low` / `medium` / `high`)
  with `ctrl+p` → variant. After editing `opencode/opencode.json.in`, run `./setup.sh` and
  `opencode service restart`.
- **Any OpenAI client**: base URL `http://localhost:8080/v1`, any API key.

Settings (context size, how many experts go to RAM, speculative decoding, thinking defaults,
sampling) are environment variables documented at the top of `run-qwen.sh` and `run-bolt.sh`; the
router reads the same settings from `models.ini`. Change both when retuning a model.

## Repo layout

| Path | What |
|---|---|
| `run-router.sh`, `models.ini` | One server for all models, loading whichever a request asks for |
| `run-qwen.sh`, `run-bolt.sh` | Start llama-server with one model and its tuned settings (and SearXNG) |
| `status.sh`, `setup.sh` | Show what's running; write the machine-specific configs from the `*.in` templates |
| `model.yml` | Every model file: pinned download URL, sha256, size |
| `opencode/` | opencode config template and UI settings |
| `mcp/` | Tools the model can call: `web_search` / `web_fetch` (`mcp/web/`) and a filtered headless browser |
| `templates/` | Nemotron chat template with today's date added |
| `bench/` | Speed, thinking-accuracy and agent benchmarks |
| `docs/` | Tuning measurements and notes |
| `BACKLOG.md` | What we want to do next |

Not in git: `models/`, `llama.cpp/`, `searxng/src/`, the virtualenvs and the generated configs.

## Working on it

- **Next steps** are in `BACKLOG.md`. Next up: test image input (vision) together with speculative decoding.
- **Measure before changing defaults.** `bench/speed.py --model qwen` (or no flag for Bolt) starts
  each config in `bench/configs*.txt` on port 8091 and records speed and peak VRAM. Stop the main
  server first. `docs/llama-cpp-tuning.md` has the measurements behind the current settings.
- **VRAM is the limit.** Most settings are as high as they go without running out of memory on long
  prompts; going past ~15.8 GB has frozen the desktop's lock screen before.
- **RAM matters too.** Keep `LOAD_MODE=auto` (memory-mapped model). Loading the experts into process
  memory once got the terminal and the server killed by the system's out-of-memory handler.
- **Keep tool names stable** (`web_search`, `web_fetch`, ...): renaming them breaks chats already
  open in the web UI.
