# llama.cpp tuning: Nemotron 3.5 Bolt on 16 GB VRAM + 32 GB RAM

Measured 2026-10-26 on llama.cpp `a55c16e`. Hardware: RTX 4070 Ti SUPER 16 GB (PCIe 4.0 x16),
Ryzen 7 7700X (8 cores), 32 GB DDR5, CachyOS. Model: `NVIDIA-Nemotron-3.5-Bolt-74B-A9B-24GB.gguf`
(IQ2_XXS experts, NVFP4/Q8_0 rest) with the LiLiCorr DFlash drafter.

## Result

| | Before | After | Change |
|---|---|---|---|
| Code generation | 62 t/s | 95–97 t/s | **+55%** |
| Prose generation | 43 t/s | 67–68 t/s | **+57%** |
| Prompt processing (~17K tokens) | 1276 t/s | 1235–1306 t/s | about the same |
| VRAM peak (incl. ~0.75 GB desktop) | | 15.4 GB | |

What changed in `run-bolt.sh` (the old setup is `NCMOE=64 MOE_CACHE=0 LOAD_MODE=auto`):

1. **GPU expert cache** (`--n-cpu-moe 88 --moe-cache-mib 5000`). All routed experts live in RAM;
   the 5 GB the GPU used for fixed expert layers is now an LRU cache of the most used experts.
   This is the whole speed-up.
2. **Memory limits** (corrected 2026-10-26 after two out-of-memory kills, see below):
   mmap loading stays (`LOAD_MODE=auto`) and the prompt cache is capped at 4 GB (`CACHE_RAM=4096`).
3. **Ctrl+C fix**: llama-server runs under `setsid`. Before, Ctrl+C reached both the script and
   the server; the script's trap then sent a second signal, the server logged "Received second
   interrupt, terminating immediately" and sometimes crashed and hung holding ~15 GB of VRAM
   (the likely cause of the earlier "next start OOMs" problem).

## Why the GPU sat at 40%

| Fact | Number | Meaning |
|---|---|---|
| Layers | 88: 40 with experts, 9 with attention, the rest Mamba | KV cache is tiny (~0.6 GB at 128K, q8_0) |
| Expert weights | 15.9 GiB of 20.5 GiB; 496 experts/layer, 9 used per token | each token touches ~1.8% of them |
| RAM read bandwidth (measured) | 58 GB/s | about the ceiling for a single-CCD Ryzen 7000 |
| RAM read per token, old setup | ~200 MB (10.8 GiB of experts in RAM) | ≈ 3.4 ms of a 19 ms token |
| Threads 8 → 7 → 6 | 62 → 58 → 52 t/s code | CPU *compute* bound, not RAM bound |

The CPU spends most of each token decoding IQ2_XXS experts (an expensive format on CPU) and
syncing with the GPU after every expert layer; the GPU waits meanwhile. More RAM speed would not
help. Moving expert math to the GPU does: with the cache, a hit runs on the GPU and only misses
are copied over PCIe.

The "21.7 GB free" in btop was mostly the 22 GB model file in the page cache (mmap), which Linux
can drop at any time. That's also what makes mmap safe on 32 GB: under memory pressure Linux drops
expert pages and re-reads them from disk later (slower) instead of the system running out of memory.

### Out-of-memory kills (2026-10-26)

`--load-mode none` (copy the RAM experts into process memory, ~10% faster prefill in one of two
measurements) plus llama.cpp's default 8 GB prompt cache ran the machine out of RAM during the agent
benchmark: `systemd-oomd` killed the kitty terminal scope (108 processes, incl. Claude Code and the
server) at 22:15 and the server at 22:30 (unit peak 26.5 GB + 10.8 GB swap). Why:

- With `none`, ~16 GB of experts are anonymous memory; the only way to free it is swap, and swap
  here is zram (compressed RAM), so pressure stays high and oomd kills the unit.
- The prompt cache saves each conversation's state for reuse. Here one state measured ~2.4 GB (most likely mostly
  Mamba checkpoints), so 8 GB = three of them. Every agent-benchmark run is a new conversation.

Fix: back to mmap and `--cache-ram 4096`. If memory is tight again: `CACHE_RAM=0` disables the
cross-conversation cache (the current conversation still reuses its own cache on the GPU).

## All measurements

Exploratory runs (scratch script, ~17.7K-token prompt, 2 × 500 tokens per kind, thinking off,
seed 7, drafter on unless noted). "accept" = draft tokens accepted.

| Config | Prefill t/s | Code t/s (accept) | Prose t/s (accept) | VRAM after load |
|---|---|---|---|---|
| Old: `NCMOE=64`, mmap, 8 threads | 1276 | 62.6 (0.78) | 43.4 (0.44) | 15.1 GB |
| + `--load-mode none` (reverted: OOM risk) | 1406 | 61.9 | 43.1 | 15.1 GB |
| + 7 threads | 1433 | 57.7 | 39.9 | 15.1 GB |
| + 6 threads | 1428 | 52.4 | 36.3 | 15.1 GB |
| `NCMOE=80` + 3000 MiB cache | 1366 | 89.6 (0.82) | 64.0 (0.47) | 15.1 GB |
| **`NCMOE=88` + 5000 MiB cache (new default)** | 1251 | 94.6 (0.82) | 67.5 (0.44) | 14.9 GB |
| … + 16 threads | 1266 | 97.1 | 67.8 | 14.9 GB |
| … + drafter KV cache q8_0 | 1306 | 96.7 | 67.5 | 14.9 GB (no saving) |
| … + `--spec-draft-n-max 5` | 1258 | 97.2 (0.64) | 63.4 (0.32) | 15.2 GB |
| … no drafter | 1508 | 62.2 | 61.1 | 12.2 GB |
| No drafter + 8000 MiB cache | 1513 | 70.3 | 70.0 | 15.2 GB |
| 5800 MiB cache | OOM on first long prompt | | | |
| 4200 MiB cache + ubatch 4096 | OOM (2.4 GB compute buffer) | | | |

Rerun with the suite (`bench/speed.py`, 16K-token prompt; "follow-up" = 1.5K new tokens on a
cached prompt, like a tool result in an agent loop):

| Config | Prefill t/s | Follow-up t/s | Code t/s (accept) | Prose t/s (accept) | VRAM peak | Status |
|---|---|---|---|---|---|---|
| old-2026-10-25 | 1306 | 1175 | 62.1 (0.78) | 43.4 (0.44) | 15422 MiB | ok |
| default | 1286 | 1184 | 97.1 (0.82) | 67.8 (0.44) | 15392 MiB | ok |
| cache-5800 | – | – | – | – | 15708 MiB | OOM |

### What the numbers say

- **Expert cache: the big win.** It beats fixed expert layers for the same VRAM because routing is
  skewed: a few experts are used far more than others, and the cache keeps those. The more of
  the GPU's expert budget goes to the cache, the faster (3000 → 5000 MiB: 90 → 95 t/s code).
- **Cache size is capped by VRAM peaks, not by load.** 5800 MiB loads fine and then fails the first
  long prompt (needs a 1.6 GB compute buffer). The suite samples peak VRAM all through a run to
  catch this.
- **Drafter: keep it for coding.** It adds ~50% on code (well-predicted text) and costs ~3 GB of
  VRAM (weights + compute buffers; quantizing its KV cache saves nothing). Without it, that 3 GB
  can go to the cache: 70 t/s flat for any text and the fastest prefill. For mostly chat/prose,
  `SPEC=0` is as good or better.
- **Threads: 8** (= physical cores). Fewer is slower; 16 (SMT) is no faster.
- **Draft length 3** stays best; 5 drafts more tokens but more are rejected.
- **Bigger prompt batches (ubatch 4096)** need 2.4 GB more VRAM, which costs more cache than it gains.

## Thinking: worth it?

12 problems with checked answers (arithmetic, counting, code tracing, two trap questions),
`bench/reasoning.py`, one seed:

| Mode | Correct | Output tokens | Time |
|---|---|---|---|
| On (default) | 12/12 | 11,723 | 196 s |
| Medium (`medium_effort`) | 12/12 | 4,238 | 75 s |
| Off | 11/12 | 3,148 | 52 s |

Off failed the letter-counting trap ("r" in "strawberry raspberry": answered 3, correct 6).

- **Medium effort is the sweet spot for chat** (now the server default): same accuracy here at ~⅓ of the tokens and time.
  Full thinking spent up to 1,000+ tokens re-checking answers it already had.
- **Keep full thinking for jcode / agent work.** These problems are short; multi-step tool use is
  where reasoning pays off, and NVIDIA's agentic scores (Terminal-Bench 2.1: 53.9) are with
  thinking on. The 12-problem set is too easy to show that difference.
- **Off** is fine for quick lookups, rewriting and formatting, but walks into traps.

### How it's set up

`reasoning_effort` (the OpenAI request field) picks the mode; `templates/nemotron-bolt.jinja`
maps it onto the model's switches:

| `reasoning_effort` | Mode |
|---|---|
| `minimal` | off |
| `low`, `medium` | medium effort |
| `high`, `xhigh`, `max` | full thinking |
| not sent | server default: `EFFORT` in `run-bolt.sh` (`medium`) |

- **Web UI chat** sends no effort, so it gets medium. Its thinking toggle still turns thinking off.
  Its Low/Medium/High/Max picker is different: a hard token cap on thinking (512/2048/8192/none).
- **jcode** sends `high` (`reasoning_effort = "high"` on the model in `~/.jcode/config.toml`).
  Change it in the TUI with `/effort <level>` or Alt+←/→. jcode's `none` sends nothing, so it
  falls back to the server default (medium); use `minimal` for off.
- Other clients: send `"reasoning_effort": "high"`, or the model's own
  `"chat_template_kwargs": {"enable_thinking": false}` / `{"medium_effort": true}`.

## Not done / ideas

- **Drive the monitor from the Ryzen iGPU** (Radeon 610M, motherboard HDMI/DP). Frees ~0.75 GB
  of VRAM (Hyprland, Sunshine, kitty) → ~5700 MiB cache. Costs gaming on that monitor
  unless you use PRIME offload.
- **ik_llama.cpp** (faster CPU MoE kernels) doesn't support `nemotron_h_moe` yet; a port was
  announced on 2026-10-18 ([issue #2689](https://github.com/ikawrakow/ik_llama.cpp/issues/2689)).
  Retest when it lands, though it has no DFlash drafter.
- **Expert pruning** (community builds that drop rarely used experts to fit 16 GB) would put
  everything on the GPU, at a quality cost. Not tried.
- `GGML_OP_OFFLOAD_MIN_BATCH` (when prompt batches copy RAM experts to the GPU): default 32 is
  fine; most prompts here are hundreds+ tokens.

## Rerun

```sh
pkill -x llama-server              # the suite needs the GPU
bench/speed.py --quick default     # ~1 min sanity check
bench/speed.py                     # every config in bench/configs.txt (~2–3 min each)
bench/speed.py --report            # latest result per config, as a markdown table
./run-bolt.sh &                    # then, against the normal server:
bench/reasoning.py                 # thinking on / medium / off (~5 min)
```

Add configs to `bench/configs.txt` (`name  KEY=value ...  --extra-flag ...`). Results append to
`bench/results.jsonl` with the llama.cpp commit, so after a llama.cpp update rerun and compare.

## Sources

- [llama.cpp PR #29887: MoE expert cache](https://github.com/ggml-org/llama.cpp/pull/29887) and
  [community summary of results](https://www.developersdigest.tech/blog/llama-cpp-moe-offload-n-cpu-moe-vs-moe-cache-2026)
- [MoE offload guide (Doctor-Shotgun, Hugging Face)](https://huggingface.co/blog/Doctor-Shotgun/llamacpp-moe-offload-guide)
- [NVIDIA model card: GGUF recipes and reasoning switches](https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Bolt-74B-A9B-24GB-GGUF)
- [ik_llama.cpp Nemotron-H port issue](https://github.com/ikawrakow/ik_llama.cpp/issues/2689)
- [Nemotron 3.5 Bolt benchmarks (DataLearner)](https://www.datalearner.com/en/ai-models/pretrained-models/nemotron-3-5-bolt-74b-a9b/analysis)
