# Backlog

Things we want to do. Open benchmarking questions for Nemotron Bolt are in `docs/future-benchmarking.md`.

- **Vision for Qwen (`VISION=1`)**: download the `mmproj` (~0.8 GB; the heretic repo ships its own) and add a
  `VISION=1` knob to `run-qwen.sh`. Unsloth says MTP and `--mmproj` can't be combined, but our llama.cpp
  (`a55c16e`) has code for drafting after image input (`common/speculative.cpp`), so test it: does the model
  describe a test image correctly, and is MTP still active and fast? ~0.9 GB VRAM on Qwen3.6 (14.1 GB now);
  on Qwen3.8 keep it on the CPU (`--no-mmproj-offload`). If it works, set the opencode model's `modalities`
  back to image + text, so `read` on a screenshot (or browser screenshots) shows the model the image.
- **Tune Qwen speed**: `bench/speed.py --model qwen` with `bench/configs-qwen.txt` has never been run
  (NCMOE split vs GPU expert cache, DRAFT_N, threads, ubatch). Current numbers come from two short requests.
- **opencode: write big files in steps**: an `AGENTS.md` rule ("over ~200 lines: skeleton first, then one
  feature per edit") so long `write` calls don't sit at "Preparing write…" for minutes.
- **opencode: `headerTimeout`** (default 5 min): raise it if two sessions at once cause timeouts, since a
  request queued behind a long generation gets no headers until its turn (`--parallel 1`).
- **froggeric Qwen chat template**: try it only if the model repeats the same failing tool call or stops
  mid-task; the official template works for us now.
- **Merge `feature/qwen-opencode` into `main`.**
