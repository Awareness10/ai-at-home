# ai-at-home

Run a strong open-weight LLM on one consumer PC and use it for chat (from a phone, too) and as a local
coding agent in [opencode](https://opencode.ai). The model is **Inkling 2 Mini** (26B MoE, 3.4B active,
uncensored build), fully on a 16 GB GPU with speculative decoding:

| | |
|---|---|
| Generation | ~82 tok/s on code, ~59 on prose, ~87 on a real coding task (up to 110 in agent sessions) |
| Prompt processing | ~1,770 tok/s |
| Context | 48K tokens (56K possible) |
| Extras | Local web search (SearXNG), page fetching and a headless browser the model can use |

Built for an RTX 4070 Ti SUPER (16 GB) + Ryzen 7 7700X + 32 GB RAM on Linux. Other 16 GB NVIDIA cards
should work as is; anything else needs retuning (see [docs/inkling.md](docs/inkling.md)).

## Quick start

Once set up (below):

```sh
systemd-run --user --unit=ai --collect -p WorkingDirectory=$PWD ./run.sh   # start the server
./status.sh                                                                  # is it up? VRAM?
opencode                                                                     # coding agent, in any project
systemctl --user stop ai                                                     # stop
```

- **Chat**: http://localhost:8080 (llama.cpp web UI). From a phone on the same network use the PC's IP,
  or run `scripts/mdns-alias.sh` and open http://llm.local:8080.
- **opencode**: the default model is `llama/inkling-2-mini`. Thinking effort: `ctrl+p` → variant
  (`none` / `low` / `medium` / `high`; default `medium`).
- **Any OpenAI client**: base URL `http://localhost:8080/v1`, any API key.

Run the server as a systemd unit as shown: if memory runs out, the system kills that unit instead of
your terminal. Settings are environment variables documented at the top of [`run.sh`](run.sh), e.g.
`SPEC=0 CTX=65536 ./run.sh` for 64K context without the drafter.

## Setup from scratch

You need an NVIDIA GPU with the CUDA toolkit, git, cmake, [`uv`](https://docs.astral.sh/uv/) and Node.js.
About 15 GB of downloads.

```sh
# 1. llama.cpp: upstream pinned + the two Inkling PRs that aren't merged yet (patches/)
scripts/build-llama.sh                       # CUDA_ARCH=89 (RTX 40) by default

# 2. The model (pinned URL + sha256 in model.yml) and the drafter (converted locally, ~2 GB download)
mkdir -p models/inkling-2-mini
curl -L -o models/inkling-2-mini/Inkling-2-Mini-Uncensored-AD-IQ3_S.gguf \
  https://huggingface.co/AtomicChat/Inkling-2-Mini-Uncensored-GGUF/resolve/40886ab636cabb4decf4998224f790b462ab048e/Inkling-2-Mini-Uncensored-AD-IQ3_S.gguf
scripts/make-drafter.sh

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
| `run.sh` | Start llama-server with Inkling and its tuned settings (+ SearXNG and the tools) |
| `status.sh` | Model, context, drafter, busy/idle, VRAM |
| `setup.sh` | Write `mcp/mcp.json` and `opencode/opencode.json` from their `*.in` templates; link opencode's config |
| `model.yml` | Model files: pinned URLs, sha256, and how the drafter is built |
| `scripts/` | `build-llama.sh`, `make-drafter.sh` (+ `fetch_tensors.py`), `mdns-alias.sh` |
| `patches/` | The llama.cpp changes we carry until they're merged upstream |
| `opencode/` | opencode config template and UI settings |
| `mcp/` | Tools for the model: `web_search` / `web_fetch` (`mcp/web/`) and a filtered headless browser |
| `searxng/` | Local search engine launcher and config template (source in `searxng/src`, not in git) |
| `bench/` | `speed.py` (speed + VRAM per config), `refusal.py`, `oneshot/` (one-prompt coding test) |
| `docs/` | [`inkling.md`](docs/inkling.md): measurements and gotchas; [`model-history.md`](docs/model-history.md): earlier models |
| `BACKLOG.md` | What's next |

Not in git: `models/`, `llama.cpp/`, `searxng/src/`, virtualenvs, generated configs, benchmark logs.

## Working on it

- **Measure before changing defaults.** Stop the server, close WebGL browser tabs, then
  `bench/speed.py` (every config in `bench/configs.txt`, ~2 min each) or `bench/speed.py default ub1024`.
  Results go to `bench/results.jsonl`; `bench/speed.py --report` prints the latest per config.
- **Quality checks** against the running server: `bench/refusal.py`, and `bench/oneshot/run.py <label>`
  (watch it with `tail -f bench/oneshot/out/<label>.live.txt`, then `mcp/web/.venv/bin/python bench/oneshot/check.py` on the page).
- **VRAM is the limit.** Defaults peak at 15.5 GB; above ~15.8 GB the desktop has frozen before.
- **After editing `opencode/opencode.json.in`**: `./setup.sh && opencode service restart`.
- **Keep tool names stable** (`web_search`, `web_fetch`, `browser_*`): renaming breaks open web UI chats.
- **When llama.cpp PRs #32740 and #32218 are merged**, drop `patches/` and build plain master
  (see the header of `scripts/build-llama.sh`).
