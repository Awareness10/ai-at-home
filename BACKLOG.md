# Backlog

Next steps, most useful first. Measurements and background: `docs/benchmarking.md` (agent tests), `docs/qwen4.md` (current model) and `docs/inkling.md`.

- **Qwen4: Swift `high` or `xhigh`?** `high` is a third faster, `xhigh` scored 3 points more, which can be chance
  (`docs/benchmarking.md`). 8 more rounds each would tell (about 4 hours).
- **Qwen4: rules in the README that the model never checks**, the most common miss. An `AGENTS.md` rule "try every rule of
  the README once" is worth a test.
- **llama.cpp update**: d521ac526 (faster sparse attention with a quantized KV cache) is newer than our build. Compare
  with `bench/speed.py`. [Issue 34508](https://github.com/ggml-org/llama.cpp/issues/34508) reports wrong output from the
  in-graph expert cache, not reproduced upstream (`LLAMA_MOE_CACHE_IN_GRAPH=0` turns it off).
- **Qwen4: stop when done.** At 8192 the code is often right minutes before the run ends. Telling it to stop made it
  careless, so look for a signal in code: the project's check passed and N steps without an edit.
- **`AGENTS.md` per project** with the exact build, test, run and lint commands, and a `Check:` line for the guard plugin.
- **Qwen4: is the overthinking from the heretic edit?** Run the same task on the original UD-Q4_K_XL
  (~25 GB download).
- **Qwen4: Q8_0 n-gram table** (`--ple` with unsloth's `engram/Qwen4-35B-A3B-engram-Q8_0.gguf_file`, 21.8 GB on
  disk, no VRAM): unsloth reports ~6% lower KL on UD-Q4_K_XL. It stays on disk, so only disk space and a
  little more read I/O; measure with `bench/speed.py default` and a KL/needle check.
- **Qwen4: vision**: `mmproj-Qwen4-35B-A3B-BF16.gguf` (0.9 GB) with `--no-mmproj-offload` or ~900 MiB less
  `MOE_CACHE`; then opencode `modalities`.
- **Qwen4: DFlash2 drafter** (unsloth `MTP/dflash-Qwen4-35B-A3B-Q4_K_M.gguf`, 0.24 GB, added 2026-12-09):
  compare against the built-in MTP (0.80 acceptance on code at 2 drafts is a high bar).
- **Qwen4: 192K default?** 192K fits at 14.0 GB with ubatch 1024 and cache 5000; ~1000 MiB more cache
  should fit. Prompt processing drops to ~1000 t/s, so only if sessions really outgrow 128K.

- **More agent tasks** for `bench/agent/`: one that needs 30K+ tokens of context, a docs lookup with web tools.
- **Drop the last llama.cpp patch** (Inkling's padded drafter vocabulary) once the drafter is reconverted with
  upstream's converter, or upstream sizes `markov_w1` from the tensor.
- **Vision**: download `mmproj` (~0.6 GB), add a `VISION=1` knob to `run.sh` with `--no-mmproj-offload`
  if VRAM is short, check that the drafter stays active after image input, then set opencode's
  `modalities` to image + text.
- **More context**: 56K fits at 15.8 GB. Driving the monitor from the Ryzen iGPU would free ~0.8 GB of VRAM
  (desktop, Sunshine, terminals) for 64K + drafter.
- **Smaller drafter footprint**: the drafter's compute buffer scales with its full 201K-token vocabulary.
  A vocabulary shortlist (a community report claims 150 t/s on a 9070 XT with one) isn't in any public PR;
  watch for it.
- **opencode: write big files in steps**: an `AGENTS.md` rule ("over ~200 lines: skeleton first, then one
  feature per edit") if long files turn out to be a problem.
- **opencode `headerTimeout`** (default 5 min): raise it if two sessions at once time out; with
  `--parallel 1` a queued request gets no headers until its turn.
