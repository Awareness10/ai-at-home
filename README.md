# ai-at-home

Run a strong open-weight LLM on one consumer PC and use it for chat (from a phone, too) and as a local
coding agent in [opencode](https://opencode.ai). The model is **Swift-Qwen4-35B-A3B** (Qwen4 trained to think less;
35B MoE, 3B active, plus a 20B n-gram table; uncensored "heretic" build) on a 16 GB GPU + 32 GB RAM: the experts live in RAM with a
6.5 GB GPU cache of the busy ones, the n-gram table stays on disk, and the built-in MTP head drafts tokens:

| | |
|---|---|
| Generation | ~104 tok/s on code, ~90 on prose (~80-85 with 120K+ tokens in context) |
| Prompt processing | ~1,600 tok/s, flat up to 128K |
| Context | 128K tokens (192K and 256K possible with slower prompt processing) |
| Hard coding tasks | 95% of hidden tests passed, 6 minutes on average ([how we test](docs/benchmarking.md)) |
| Extras | Local web search (SearXNG), page fetching and a headless browser the model can use |

Earlier models are one switch away: `MODEL=qwen4-v2 ./run.sh` (Qwen4 heretic v2, thinks about twice as long) and
`MODEL=inkling ./run.sh` (Inkling 2 Mini, fully on the GPU, 48K context, ~99 tok/s code / ~69 prose).

Built for an RTX 4070 Ti SUPER (16 GB) + Ryzen 7 7700X + 32 GB RAM on Linux. Other 16 GB NVIDIA cards
should work as is; anything else needs retuning (see [docs/qwen4.md](docs/qwen4.md)).

## Quick start

Once set up (below):

```sh
systemd-run --user --unit=ai --collect -p KillMode=mixed -p WorkingDirectory=$PWD ./run.sh   # start the server
./status.sh                                                                  # is it up? VRAM?
opencode                                                                     # coding agent, in any project
systemctl --user stop ai                                                     # stop
```

- **Chat**: http://localhost:8080 (llama.cpp web UI). From a phone on the same network use the PC's IP,
  or run `scripts/mdns-alias.sh` and open http://llm.local:8080.
- **opencode**: the default model is `llama/qwen4-35b-a3b`. Thinking effort: `ctrl+p` → variant
  (`off` / `low` / `high` / `xhigh`; default `xhigh`; `high` is faster).
  Each step may think for at most 8192 tokens. The `guard` plugin (`opencode/plugins/guard`) runs the project's
  tests when the model stops after an edit, and sends failures back to it. It finds the command in Makefile,
  package.json, Cargo.toml or a Python test folder; a line ``Check: `make lint test` `` in the project's `AGENTS.md`
  sets your own. The model loads a skill
  by itself; force one with `@systematic-debugging` etc. in your message. Web pages are checked by the `browser` subagent.
- **Any OpenAI client**: base URL `http://localhost:8080/v1`, any API key.

Run the server as a systemd unit as shown: if memory runs out, the system kills that unit instead of
your terminal. Settings are environment variables documented at the top of [`run.sh`](run.sh), e.g.
`CTX=196608 UBATCH=1024 MOE_CACHE=5000 ./run.sh` for 192K context, or `MODEL=inkling ./run.sh`.

## Setup from scratch

You need an NVIDIA GPU with the CUDA toolkit, git, cmake, [`uv`](https://docs.astral.sh/uv/) and Node.js.
About 36 GB of downloads (+15 GB for Inkling).

```sh
# 1. llama.cpp: upstream master pinned + a one-line fix for Inkling's drafter (patches/)
scripts/build-llama.sh                       # CUDA_ARCH=89 (RTX 40) by default

# 2. The model (pinned URLs + sha256 in model.yml)
mkdir -p models/qwen4-35b-a3b-swift && cd models/qwen4-35b-a3b-swift
R=https://huggingface.co/OS-Software/Swift-Qwen4-35B-A3B-Uncensored-Heretic-GGUF/resolve/6e756eda6afacf513878395e435ba72364288f1d
curl -LO $R/Swift-Qwen4-35B-A3B-Uncensored-Heretic-UD-Q4_K_XL-00001-of-00002.gguf
curl -LO $R/Swift-Qwen4-35B-A3B-Uncensored-Heretic-UD-Q4_K_XL-00002-of-00002.gguf
cd ../..

# (optional) heretic v2 for MODEL=qwen4-v2: its files in model.yml, then scripts/graft_mtp.py as described there

# (optional) Inkling 2 Mini for MODEL=inkling: its file in model.yml, then the drafter (~2 GB download)
#   scripts/make-drafter.sh

# 3. Web tools: search engine, page fetcher, headless browser
git clone https://github.com/searxng/searxng searxng/src
uv venv --python 3.13 searxng/.venv && uv pip install --python searxng/.venv/bin/python -r searxng/src/requirements.txt
uv venv --python 3.13 mcp/web/.venv && uv pip install --python mcp/web/.venv/bin/python httpx==0.28.1 trafilatura==2.3.1 pypdf==6.20.0 playwright==1.65.2
mcp/web/.venv/bin/python -m playwright install chromium      # for web_fetch's browser fallback and bench/oneshot/check.py
(cd mcp/playwright && npm ci && node node_modules/playwright-core/cli.js install chromium)   # the Playwright MCP server (browser tools)

# 4. Machine-specific config (absolute paths) and the opencode config link
./setup.sh
```

Without the web tools, start with `SEARCH=0 BROWSER=0 ./run.sh`. Tested with SearXNG `ef0ec03`.

## Repo layout

| Path | What |
|---|---|
| `run.sh` | Start llama-server with Swift-Qwen4 (or `MODEL=qwen4-v2`, `MODEL=inkling`) and its tuned settings (+ SearXNG and the tools) |
| `status.sh` | Model, context, drafter, busy/idle, VRAM |
| `setup.sh` | Write `mcp/mcp.json` and `opencode/opencode.json` from their `*.in` templates; link opencode's config and `AGENTS.md` |
| `model.yml` | Model files: pinned URLs, sha256, the MTP graft and how Inkling's drafter is built |
| `templates/` | `qwen4.jinja`: Qwen4's chat template with effort aliases (`none`, `medium`, ...) |
| `scripts/` | `build-llama.sh`, `graft_mtp.py`, `make-drafter.sh` (+ `fetch_tensors.py`), `mdns-alias.sh` |
| `patches/` | The llama.cpp change we carry (Inkling's padded drafter vocabulary) |
| `opencode/` | opencode config template, UI settings, the model's rules (`AGENTS.md`) and its skills (`skills/`, see [`SKILLS.md`](opencode/SKILLS.md)) |
| `mcp/` | Tools for the model: `web_search` / `web_fetch` / `web_docs` (`mcp/web/`) and a filtered headless browser |
| `searxng/` | Local search engine launcher and config template (source in `searxng/src`, not in git) |
| `bench/` | `speed.py` (speed + VRAM per config), `longctx.py` (long prompts: speed + recall), `refusal.py`, `oneshot/`, `agent/` (coding tasks with hidden tests) |
| `docs/` | [`benchmarking.md`](docs/benchmarking.md): agent tests, results and why the setup is what it is; [`qwen4.md`](docs/qwen4.md) and [`inkling.md`](docs/inkling.md): measurements and gotchas; [`model-history.md`](docs/model-history.md): earlier models |
| `BACKLOG.md` | What's next |

Not in git: `models/`, `llama.cpp/`, `searxng/src/`, virtualenvs, generated configs, benchmark logs.

## Working on it

- **Measure before changing defaults.** Stop the server, close WebGL browser tabs, then
  `bench/speed.py` (every config in `bench/configs.txt`, ~3 min each) or `bench/speed.py default q4-share0`.
  Results go to `bench/results.jsonl`; `bench/speed.py --report` prints the latest per config.
- **Quality checks** against the running server: `bench/refusal.py`, `bench/longctx.py`, and `bench/oneshot/run.py <label>`
  (watch it with `tail -f bench/oneshot/out/<label>.live.txt`, then `mcp/web/.venv/bin/python bench/oneshot/check.py` on the page).
- **VRAM is the limit.** Defaults peak at 15.1-15.3 GB; above ~15.8 GB the desktop has frozen before.
  Qwen4's expert cache turns spare VRAM into speed (~+8 t/s per GB), so free VRAM means a bigger `MOE_CACHE`.
- **After editing `opencode/opencode.json.in`**: `./setup.sh && opencode service restart`. A new skill also needs an
  `allow` line under `permissions` there; every other skill on the machine is hidden from the model.
- **Web tool tests**: `mcp/web/.venv/bin/python -m unittest discover mcp/web/tests`.
- **Keep tool names stable** (`web_search`, `web_fetch`, `web_docs`, `browser_*`): renaming breaks open web UI chats.
- **Updating llama.cpp**: change `BASE` in `scripts/build-llama.sh`, rebuild, rerun `bench/speed.py default`.
