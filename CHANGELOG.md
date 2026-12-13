# Changelog

Versions follow [semver](https://semver.org). Major: something that worked
before stops working or needs changes by hand, such as another default model or
a removed option. Minor: new features and better defaults. Patch: fixes.

## v4.0.0 — 2026-12-13

A model that thinks less for the same result.

- **Upgrading**: download the new model (README, step 2; its second file is the
  same as the old one's, so a copy saves 11.5 GB), then restart the server and
  run `./setup.sh && opencode service restart`.
- **Default model**: OS-Software Swift-Qwen4-35B-A3B-Uncensored-Heretic,
  UD-Q4_K_XL. On the hard coding tasks it scores like the old one in about half
  the time, and no run hit the 20-minute limit. `MODEL=qwen4-v2` starts the old
  one.
- **Default effort**: `xhigh` (`high` for `MODEL=qwen4-v2`).
- **`docs/benchmarking.md`**: how we test, all results, and why the setup is
  what it is.

## v3.1.0 — 2026-12-13

Room to think, and a plugin that keeps the model on course.

- **Upgrading**: `./setup.sh && opencode service restart`.
- **Thinking budget**: 8192 tokens per step instead of 400, also with `xhigh`.
  With 400, two of nine runs on hard bugs ended without any fix. Simple tasks
  take about as long as before, hard ones can take 10-20 minutes.
- **Reply limit**: 20,480 tokens, because thinking counts towards it.
- **`guard` plugin**: runs the project's tests when the model stops after an
  edit, reminds it when it only runs commands, and keeps git from opening an
  editor, which blocked a run for two minutes.
- **`bench/agent/`**: eight tasks with hidden tests to compare settings.

## v3.0.0 — 2026-12-12

opencode tuned for Qwen4: half the fixed prompt, less overthinking, skills.

- **Upgrading**: `./setup.sh && opencode service restart`, and restart the
  server. `setup.sh` now also links `~/.config/opencode/AGENTS.md`. It keeps a
  file of your own there.
- **Smaller prompt**: 5.7K tokens instead of about 11.5K. Claude Code's skills
  and `CLAUDE.md`, Code Mode and the browser tools are no longer in every
  request.
- **Thinking budget**: at most 400 tokens per step, 6144 with `xhigh`.
- **Reply limit**: 12,288 tokens instead of 32,768, so a runaway reply ends
  after about 2.4 minutes instead of 6.
- **Skills**: brainstorming, writing-plans, test-driven-development,
  systematic-debugging and code-review (condensed from superpowers), plus
  git-workflow and frontend-design. See `opencode/SKILLS.md`.
- **`web_docs`**: current library docs from Context7. Library names and
  questions go to context7.com. Set `CONTEXT7_API_KEY` for higher rate limits.
- **`browser` subagent**: checks web pages and reports back in a few lines.
- **Step limit**: after 80 steps the model stops and reports where it is.
- **Todo list** (`experimental.todo`) is on. `git push` asks
  first. This catches the usual forms, not a push hidden in a script.
- **`run.sh`**: `--no-prefill-assistant`, so the model answers opencode's step
  limit notice instead of ending without a word.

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
