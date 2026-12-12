# Changelog

Versions follow [semver](https://semver.org). A change of default model, of
`run.sh` defaults or of the generated opencode config is a major bump, since
anyone pulling gets a different setup.

## v2.0.1 — 2026-12-12

Clean shutdown of the server.

- **`run.sh`**: waits until llama-server has really exited. `set -e` used to end
  the script at the first interrupted `wait`, while the server was still
  shutting down.
- **README**: the `systemd-run` command sets `KillMode=mixed`. Without it,
  llama-server gets TERM from both systemd and `run.sh`, and aborts its cleanup
  ("Received second interrupt").

## v2.0.0 — 2026-12-09

Qwen4-35B-A3B heretic replaces Inkling 2 Mini as the default model.

- **Default model**: OS-Software Qwen4-35B-A3B-Uncensored-Heretic-v2, UD-Q4_K_XL.
  Experts and the n-gram table stay in RAM, with a 6.5 GB GPU expert cache.
  Context is 128K. About 104 t/s on code and 85 t/s on prose, with MTP drafting.
- **MTP graft**: `scripts/graft_mtp.py` splices unsloth's updated MTP layer into
  the heretic file. It checks that the headers match and verifies the result
  with sha256.
- **Chat template**: `templates/qwen4.jinja` accepts effort aliases
  (none/minimal/medium/max). It reconciles `enable_thinking` with
  `reasoning_effort` instead of returning HTTP 500.
- **`run.sh`**: `MODEL=qwen4|inkling`, plus knobs for CTX, UBATCH, MOE_CACHE,
  MOE_CPU_SHARE, SPEC, DRAFT_N and EFFORT. Inkling is still available with
  `MODEL=inkling`.
- **opencode**: the default model is `llama/qwen4-35b-a3b`, with 128K context
  and effort variants off/low/high/xhigh. Run `./setup.sh` again to regenerate
  the config.
- **llama.cpp**: now upstream master `5e01c729d` plus a one-line DSpark fix
  (`patches/llama.cpp-dspark-vocab.patch`).
  `patches/llama.cpp-inkling.patch` is removed.
- **bench**: Qwen4 sweep configs and results. `bench/longctx.py` is a
  needle-in-a-haystack test that measures prefill and generation speed up to
  123K tokens.
- **docs**: new `docs/qwen4.md`. README, model history and backlog are updated.

## v1.0.0 — 2026-11-28

Baseline tag for the state before versioning began.

- Inkling 2 Mini with its own Q4_0 DSpark drafter is the default (IQ3_S, 48K).
- Fully on the GPU, with the patch `patches/llama.cpp-inkling.patch`.
- MCP web tools (search, fetch with a Playwright fallback) and SearXNG.
- The opencode config is generated from templates by `setup.sh`.
