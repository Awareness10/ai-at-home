# Backlog

Next steps for the Inkling setup, most useful first. Measurements and background: `docs/inkling.md`.

- **Agentic quality on real work.** Speed and one-shot are measured; multi-step opencode sessions aren't.
  Build 3-5 agent tasks with a `check.sh` each (a multi-file refactor, a long-file exact edit, a task that
  needs 30K+ tokens of context, a docs lookup with web tools), verify each check fails on the untouched repo,
  then compare effort `low` / `medium` / `high` on pass rate, time and tokens. Watch for the model running
  slow commands (it once grepped the whole home directory).
- **Drop the llama.cpp patch** when PRs #32740 (and its CUDA follow-up) and #32218 are merged: rebuild plain
  master, rerun `bench/speed.py default`, compare.
- **Vision**: download `mmproj` (~0.6 GB), add a `VISION=1` knob to `run.sh` with `--no-mmproj-offload`
  if VRAM is short, check that the drafter stays active after image input, then set opencode's
  `modalities` to image + text.
- **More context**: 56K fits at 15.8 GB. Driving the monitor from the Ryzen iGPU would free ~0.8 GB of VRAM
  (desktop, Sunshine, terminals) for 64K + drafter.
- **Smaller drafter footprint**: the drafter's compute buffer scales with its full 201K-token vocabulary.
  A vocabulary shortlist (a community report claims 150 t/s on a 9070 XT with one) isn't in any public PR;
  watch for it.
- **opencode: write big files in steps**: an `AGENTS.md` rule ("over ~200 lines: skeleton first, then one
  feature per edit"), plus the `web-build` / `web-check` skills from the old lean agent (see
  `docs/model-history.md`) if web work needs them.
- **opencode `headerTimeout`** (default 5 min): raise it if two sessions at once time out; with
  `--parallel 1` a queued request gets no headers until its turn.
