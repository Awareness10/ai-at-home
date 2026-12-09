# Inkling 2 Mini on 16 GB

> Since 2026-12-09 the default model is Qwen4-35B-A3B ([qwen4.md](qwen4.md)); Inkling runs with
> `MODEL=inkling ./run.sh`. On llama.cpp `5e01c729d` (upstream master, where both PRs below are merged, plus
> the one-line drafter fix in `patches/llama.cpp-dspark-vocab.patch`) the default config measured
> 2476 prefill (4K prompt) / **98.6 code (0.44) / 69.4 prose (0.19)** t/s with `--quick`, peak 15.7 GB
> (0.2 GB more than below: keep an eye on it). The tables below are from the November build.

How the current setup was found, what each setting does, and what didn't work. Measured 2026-11-22 on
an RTX 4070 Ti SUPER 16 GB (~0.8 GB used by the desktop), llama.cpp `8d60873d` + `patches/llama.cpp-inkling.patch` (deleted since; that build is tag `pre-qwen4-2026-12-09` in ./llama.cpp).

## The model

[Inkling 2 Mini](https://thinkingmachines.ai/news/inkling-2-mini/) (Thinking Machines, Apache-2.0):
26.4B-parameter MoE, 3.4B active, 128 experts (8 per token), 24 blocks of which blocks 6-17 run **three
times per token** (a "looped" core, so llama.cpp unrolls it to 48 layers), 1M native context, text +
image input. 20 of the 24 blocks use 1024-token sliding-window attention, so the KV cache is small
(~17 KB per token at q8_0: 0.8 GB for 48K). No RoPE: positions come from a learned relative-position bias.

We run [AtomicChat's uncensored build](https://huggingface.co/AtomicChat/Inkling-2-Mini-Uncensored-GGUF)
at IQ3_S (13.3 GB). Its edit removes one refusal direction per layer (rank-1); AtomicChat reports
0% refusals on harmful test prompts (from 100%), XSTest over-refusal 4% → 0%, tool calls 20/20, and
MMLU -1.5 points. Our `bench/refusal.py`: 0/8 refused (stock model: 7/8).

Reported benchmarks are mostly the lab's own: SWE-bench Verified 79.2%, MCP Atlas 82.7%, ties
Qwen3.8-27B on the Artificial Analysis index. On this machine it beat Qwen3.8 on the one-shot test
(working page on the first try) and in tokens per second with the drafter.

## Current setup and numbers

`run.sh` defaults: everything on the GPU, 48K context, ubatch 512, DSpark drafter (Q4_0, n-max 3,
q4_0 draft KV, draft ubatch 64), q8_0 KV, flash attention, effort `medium`, sampling 1.0 / 1.0 / 0 / 0.

`bench/speed.py` (16K-token prompt; follow-up = 1.5K new tokens on a cached prompt; 500 tokens of code
and of prose at effort `none`):

| Config (`bench/configs.txt`) | Prefill t/s | Follow-up t/s | Code t/s (accept) | Prose t/s (accept) | VRAM peak |
|---|---|---|---|---|---|
| **default** (48K, ub 512, drafter) | 1770 | 1448 | 82.3 (0.43) | 59.1 (0.20) | 15.5 GB |
| ub 1024 | 1822 | 1523 | 82.4 (0.43) | 59.2 (0.20) | 15.9 GB |
| 56K, ub 512 | 1771 | 1470 | 82.3 (0.43) | 59.1 (0.20) | 15.8 GB |
| 56K, ub 1024 / 64K, ub 512 (with drafter) | OOM | | | | |
| 64K, no drafter, ub 1024 (`SPEC=0 CTX=65536 UBATCH=1024`) | 1877 | 1518 | 64.1 | 64.1 | 15.7 GB |

On a real task (the one-shot 3D world, `bench/oneshot/`, thinking + 450 lines of code) the drafter
accepts more: **87 t/s (54%)** against 62 t/s without it. Code in an agent session reached 110 t/s (74%).

ubatch 512 is the default because 1024 buys only 3% prefill for 350 MB, and peaks near 15.8 GB have
frozen the lock screen before. `CTX=57344` (56K) also fits if nothing else uses VRAM.

## How we got there (54 → 82-110 t/s)

| Step | Effect |
|---|---|
| Stock llama.cpp, IQ3_S, 4 expert blocks in RAM, 32K | 751 t/s prefill, 54 t/s |
| Offload real blocks with `-ot` instead of `--n-cpu-moe` | `--n-cpu-moe` counts the 48 unrolled layers, so values > 6 also put looped passes' shared weights in RAM (duplicated and slower). `-ot 'blk\.2[0-3]\.ffn_.*_exps=CPU'` targets real blocks |
| **PR #32740** (indexed flash-attention bias) | The dense bias tensor (~200 B x context x ubatch, 51 GB at 128K/2048) disappears: prefill 751 → 1359, 3 GB of VRAM freed, 128K loads |
| All experts back on the GPU | 64 t/s (every block in RAM costs ~5%; offloading now only hurts) |
| **PR #32218** (DSpark drafter), own Q4_0 conversion | +30% on code, +40% on a real task, -8% on prose |
| q4_0 draft KV + `--spec-draft-n-ubatch 64` | Drafter's buffers 1.6 GB → small enough for 48K |

## Things that didn't work

- **64K + drafter**: OOM even with q4_0 draft KV. Pick 48K + drafter or 64K without.
- **`--spec-draft-p-min`**: Inkling's DSpark has no confidence head; a non-zero value makes the server
  log an error and silently run **without** the drafter.
- **Draft lengths other than 3**: 2 and 4 are slower; variable lengths rebuild the graph (~25 ms each,
  per PR #32773's measurements). PR #32773's adaptive pausing conflicts with the current #32218.
- **f16 KV**: +1 t/s for 2x the cache.
- **96K+ context**: OOM without offloading experts.
- **Other quants/variants**: see [model-history.md](model-history.md#inkling-2-mini-variants-we-tried)
  (Q4_K too big, drofn + LoRA 33% slower, IsValorum abliterated breaks drafter acceptance).
- **Published drafter GGUFs**: old format; `scripts/make-drafter.sh` converts our own.

## Gotchas

- **Thinking**: the template ignores `enable_thinking`; send `reasoning_effort`
  (`none` 0.0, `minimal` 0.1, `low` 0.2, `medium` 0.7, `high` 0.9, `xhigh`/`max` 0.99). It still thinks
  a little at `none`, and can spend a 600-token budget thinking before answering. The server default
  (`EFFORT=medium`) applies when a request sends none; opencode's variants send their own.
- **The llama.cpp patch** pins PR #32740 at `be0bf1fb`: later versions moved the CUDA kernel and the
  Inkling graph change into a follow-up PR (not yet posted on 2026-11-22). Check both PRs before
  rebasing; when they're merged, drop the patch.
- **Headless Chromium with `--use-angle=vulkan`** reports false WebGL shader errors for three.js Points
  + shadows on NVIDIA. `bench/oneshot/check.py` uses the OpenGL backend.
- **WebGL tabs** in Firefox hold VRAM and GPU time: close them before benchmarking.

## Sources

- [Thinking Machines: Introducing Inkling 2 Mini](https://thinkingmachines.ai/news/inkling-2-mini/)
- [AtomicChat uncensored GGUF](https://huggingface.co/AtomicChat/Inkling-2-Mini-Uncensored-GGUF),
  [Unsloth guide](https://unsloth.ai/docs/models/inkling-2-mini) (sampling, DSpark flags)
- llama.cpp PRs: [#32694](https://github.com/ggml-org/llama.cpp/pull/32694) (model, merged),
  [#32740](https://github.com/ggml-org/llama.cpp/pull/32740) (indexed bias),
  [#32218](https://github.com/ggml-org/llama.cpp/pull/32218) (DSpark),
  [#32773](https://github.com/ggml-org/llama.cpp/pull/32773) (16 GB measurements: draft KV, graph rebuilds)
- [drofn/Inkling-2-Mini-16GB-GGUF](https://huggingface.co/drofn/Inkling-2-Mini-16GB-GGUF) (bias buffer
  formula, NVFP4 mixes)
