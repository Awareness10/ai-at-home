# Future benchmarking

Where the tuning work stopped on 2026-10-26, what is still open, and how to pick it up.
Finished results are in [llama-cpp-tuning.md](llama-cpp-tuning.md).

## Where we stopped

The agent benchmark (`bench/agent.py`, 4 variants × 3 tasks × 2 runs) was stopped after 10 of 24
runs: the machine ran out of memory and `systemd-oomd` killed the server (cause and fix in
[llama-cpp-tuning.md](llama-cpp-tuning.md#out-of-memory-kills-2026-10-26)). The 10 valid runs,
one run per cell (`bench/agent.py --report`):

| Variant | Pass | Mean time | Steps | Tool calls | Failed calls | Reasoning chars/run |
|---|---|---|---|---|---|---|
| base (19 tools, high) | 3/3 | 37 s | 6.0 | 8.0 | 0.3 | 2342 |
| slim (9 tools, high) | 3/3 | 37 s | 6.3 | 8.7 | 1.3 | 2595 |
| slim-medium | 2/2 | 22 s | 6.0 | 7.5 | 0.5 | 815 |
| slim-style (9 tools, working-style overlay) | 2/2 | 34 s | 5.0 | 6.5 | 0.5 | 1370 |

Missing: `slim-medium` and `slim-style` on `fix-bug` (the hardest task, three bugs), and the whole
second repetition. Every finished run passed, so the tasks may be too easy to show quality
differences; so far the variants differ only in speed.

## What was applied anyway, and how sure we are

| Change (in `~/.jcode`, backup in `~/.jcode/backup-2026-10-26/`) | Evidence | Confidence |
|---|---|---|
| Tool allow-list: bash, read, write, edit, apply_patch, agentgrep, todo, websearch, webfetch | The other 11 tools were never called in 202 logged calls; prompt 10.2K → 5.4K tokens; slim passed everything base passed | High it doesn't hurt; speed gain not shown yet |
| `prompt-overlay.md` + "Working style" section | Targets failures seen in the sessions (bare `python` in uv projects, stale `old_string`, one read per turn); fewest steps in 2 runs | Low: 2 runs |
| Effort stays `high` | Medium was 40% faster in 2 runs but its hardest task never ran | Open |

Note: `[tools] enabled` is global in jcode, so the allow-list also applies when using Claude in
jcode. `enabled = []` restores all tools.

## Open questions, in priority order

1. **Finish the agent matrix.** `bench/agent.py -r 2` (≈ 15–20 min). Main question: does medium
   effort hold up on `fix-bug`? If so, try `EFFORT=medium` as jcode's default.
2. **Harder agent tasks.** Every run passes now, so the suite can only measure speed. Ideas:
   - a uv project task that needs a library's docs (Textual testing: the session where the model
     probed with `python -c` for minutes instead of reading the guide)
   - a multi-file refactor (rename a function used in 5 files, keep tests green)
   - a long-file edit where `old_string` must be exact (the most common edit failure)
   - a task that needs 30K+ tokens of context, to see whether the 2-bit model degrades
   Add one as `bench/agent-tasks/<name>/` with `prompt.txt`, `repo/` and `check.sh`; verify that
   `check.sh` fails on the untouched repo and passes on a hand-made fix before trusting it.
3. **Memory headroom.** Measure the server's peak memory during an agent run
   (`systemctl --user show ai-bolt -p MemoryPeak` after the run) with `CACHE_RAM=4096` vs `0`.
   Then decide whether `LOAD_MODE=none` is safe together with `CACHE_RAM=0`, and whether its
   prefill gain is real: it was +10% in the first speed run and 0% in the second.
4. **Why one saved conversation state is ~2.4 GB.** Probably Mamba checkpoints (up to 32 per
   slot, at least 8192 tokens apart). Try `--ctx-checkpoints 8` or a larger
   `--checkpoint-min-step` and check prompt reuse in a two-turn jcode session (the server log
   shows `f_keep` and how many tokens each request processed).
5. **Small prompt batches.** A 51-token tool result took 590 ms: batches over 32 tokens copy all
   16 GB of RAM experts to the GPU. Try `GGML_OP_OFFLOAD_MIN_BATCH=64` / `128` (env var of
   llama-server) and time a few agent runs.
6. **Display on the Ryzen iGPU** frees ~0.75 GB of VRAM → `MOE_CACHE≈5700`. Rerun
   `bench/speed.py cache-5000` and a 5700 config, and check that peak VRAM stays under ~15.6 GB.
7. **The thinking test is too easy** (`bench/reasoning.py`: on and medium both 12/12). Add
   harder problems before concluding anything about medium vs full beyond token cost.
8. **After llama.cpp updates**, rerun `bench/speed.py default old-2026-10-25` and compare with
   `bench/speed.py --report`. Watch for ik_llama.cpp adding Nemotron-H
   ([issue #2689](https://github.com/ikawrakow/ik_llama.cpp/issues/2689)).

## How to run things safely

- **Run long benchmarks as user services**, not from a terminal or Claude Code: if memory runs
  out, `systemd-oomd` kills the whole cgroup, and on 2026-10-26 that was the kitty terminal with
  everything in it.

  ```sh
  systemd-run --user --unit=agent-bench --collect --working-directory=$PWD \
      --setenv=PATH="$PATH" -p StandardOutput=file:/tmp/agent-bench.log bench/agent.py -r 2
  tail -f /tmp/agent-bench.log
  ```

  The server the same way: `systemd-run --user --unit=ai-bolt --collect --working-directory=$PWD --setenv=PATH="$PATH" ./run-bolt.sh`
  (stop with `systemctl --user stop ai-bolt`).
- **Watch memory** while experimenting: `free -h`, `journalctl -f | grep -i oomd`.
- **`bench/speed.py` needs the GPU to itself** (stop the server first); **`bench/agent.py` and
  `bench/reasoning.py` need the server running** on :8080.
- `bench/agent.py` never touches `~/.jcode`: each run copies the config into a temporary
  `JCODE_HOME` and works in a temporary git repo (path in each result's `workdir`).
- Variant names in `bench/agent-variants.txt` spell out tools and overlay, so old results stay
  comparable after `~/.jcode` changes; `current` means whatever `~/.jcode` has at the time.
