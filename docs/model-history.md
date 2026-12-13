# Model history

Models this repo ran before the current one, what we learned from each, and where their code lives
now. Same machine throughout: RTX 4070 Ti SUPER 16 GB, Ryzen 7 7700X, 32 GB DDR5, CachyOS.
The current setup is in [qwen4.md](qwen4.md); Inkling 2 Mini still runs with `MODEL=inkling` ([inkling.md](inkling.md)).

| Period | Model | Best setup | Code / prose t/s | Context | Why we moved on |
|---|---|---|---|---|---|
| 2026-10-25 → 11-15 | Nemotron 3.5 Bolt 74B-A9B (NVIDIA IQ2 24 GB) | All experts in RAM + 5 GB GPU expert cache, LiLiCorr DFlash drafter | 97 / 68 | 128K | 2-bit experts, CPU-bound; Qwen3.6 was as fast with 4-bit weights |
| 2026-11-15 → 11-22 | Qwen3.6-35B-A3B "heretic" (Q4_K_M 21.8 GB) | 25 of 40 expert blocks in RAM, MTP drafter | 96 / 79 | 128K | Fast, but weaker on agentic benchmarks than Qwen3.8 / Inkling |
| 2026-11-15 → 11-22 | Qwen3.8-27B heretic (dense IQ3_S 12.2 GB) | Fully on the GPU, MTP drafter | 78 / 56 | 48K (32K under the router) | Context tight for opencode; Inkling ties it on benchmarks and runs faster |
| 2026-11-22 → 12-09 | Inkling 2 Mini (AtomicChat uncensored IQ3_S 13.3 GB) | Fully on the GPU, DSpark drafter | 82 / 59 (99 / 69 on llama.cpp `5e01c729d`) | 48K | Qwen4 is as fast with 128K context; still available as `MODEL=inkling` |
| 2026-12-09 → 12-13 | Qwen4-35B-A3B heretic v2 (UD-Q4_K_XL 24.7 GB + 11.5 GB n-gram table) | Experts in RAM + 6.5 GB GPU expert cache, n-gram table on disk, MTP | 104 / 90 | 128K | Swift does the same work in about half the time; still available as `MODEL=qwen4-v2` |
| 2026-12-13 → | **Swift-Qwen4-35B-A3B** heretic (same format and size) | The same, effort `xhigh` | 104 / 89 | 128K | current, see [benchmarking.md](benchmarking.md) |

The one-shot comparison of Qwen3.8 and Inkling (same "3D world in one HTML file" prompt, `bench/oneshot/`):
Inkling worked on the first try (174 s with the drafter); Qwen3.8 was faster (122 s) but produced a blank
page (a default import of `OrbitControls`, fixed by hand in `bench/oneshot/results/`).

## Nemotron 3.5 Bolt 74B-A9B

- **Files** (pinned): [NVIDIA-Nemotron-3.5-Bolt-74B-A9B-24GB.gguf](https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Bolt-74B-A9B-24GB-GGUF/resolve/e0fecb69cb3e5e4c5e8a056fa2aec98c78e91246/NVIDIA-Nemotron-3.5-Bolt-74B-A9B-24GB.gguf)
  (sha256 `91d63363e782c8a3d5f4be42816eba8e0d42dd2530bd07a7d0d2dc440599af75`, 22.0 GB),
  LiLiCorr drafter [NVIDIA-Nemotron-3.5-Bolt-74B-A9B-24GB-LiLiCorr.gguf](https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Bolt-74B-A9B-24GB-LiLiCorr-GGUF/resolve/182d2987939e12f458298b5d5f6ef98912f4ad6c/NVIDIA-Nemotron-3.5-Bolt-74B-A9B-24GB-LiLiCorr.gguf)
  (`080e1ea41c9562a7804dbf30c6fbd4d17e216c6b8ff666f88e6edb1816010194`).
- **Settings**: `--n-cpu-moe 88 --moe-cache-mib 5000` (llama.cpp PR #29887 GPU LRU expert cache),
  DFlash drafter n-max 3, ubatch 2048, 8 threads, 128K context, chat template with today's date added.
- **Measured** (llama.cpp `a55c16e`): code 62 → 97 t/s and prose 43 → 68 t/s from the expert cache
  alone (fixed expert layers waste VRAM on rarely used experts; routing is skewed). 5800 MiB cache
  loads, then OOMs on the first long prompt. Draft length 5 lost on prose. 6-7 threads slower than 8,
  16 no faster. No drafter + 8000 MiB cache: 70 t/s flat.
- **Thinking test** (12 checked problems): full 12/12 in 11.7K tokens, medium effort 12/12 in 4.2K,
  off 11/12 in 3.1K. Medium became the chat default.
- **Agent tool**: jcode (fork with `replay_reasoning`, since jcode dropped the model's thinking between
  tool calls). Agent benchmark (3 tasks x 4 variants) stopped at 10 of 24 runs; every finished run
  passed, so the tasks were too easy to separate variants. A 9-tool allow-list halved jcode's prompt.

## Qwen3.6-35B-A3B and Qwen3.8-27B

- **Files** (pinned):
  [Qwen3.6-35B-A3B-uncensored-heretic-Native-MTP-Preserved-Q4_K_M.gguf](https://huggingface.co/llmfan46/Qwen3.6-35B-A3B-uncensored-heretic-Native-MTP-Preserved-GGUF/resolve/fa96dc904fe4dafb415ca707afab30aee2d2e703/Qwen3.6-35B-A3B-uncensored-heretic-Native-MTP-Preserved-Q4_K_M.gguf) (`fc89d92377b27fe0f80eb683a5105d0921234c24f7c1d70ecc2356ddf994d781`),
  [Qwen3.6-35B-A3B-UD-Q4_K_XL.gguf](https://huggingface.co/unsloth/Qwen3.6-35B-A3B-MTP-GGUF/resolve/5bc3e238d916f48a861bac2f8a1990a0e9b7e98d/Qwen3.6-35B-A3B-UD-Q4_K_XL.gguf) (`55983c5a75a1ab969824077b3bb3de4146e82a9234072b48ad4e8f92ad3fe9f1`),
  [RVN-Qwen3.8-27B-Heretic-GSQ-RCO-IQ3_S-mtp.gguf](https://huggingface.co/0bserverx/Qwen3.8-27B-Heretic-GSQ-RCO-GGUF/resolve/1b65f1eb296b08113e89b43d8ab634c6b555bf98/RVN-Qwen3.8-27B-Heretic-GSQ-RCO-IQ3_S-mtp.gguf) (`a4adabb80876639edf19db8f9f8197492fa5c26e82ee1fdb6f7dd2136d7c70c1`),
  [Qwen3.8-27B-GSQ-RCO-IQ3_S-mtp.gguf](https://huggingface.co/ISTA-DASLab/Qwen3.8-27B-GSQ-RCO-GGUF/resolve/d562806dbafae37109975e970aae91b43e73b440/Qwen3.8-27B-GSQ-RCO-IQ3_S-mtp.gguf) (`58fd826723939933dc86f45b7fe04545cbc2de1c70f6fe2cdd3858c87a98c12f`).
- **Qwen3.6 settings**: `--n-cpu-moe 25` (20 OOMs on the compute buffer), MTP n-max 2, thinking on with
  `preserve_thinking`, budget 8192, temp 0.6 / top-p 0.95 / top-k 20 → 96 / 79 t/s, 3380 t/s prefill.
- **Qwen3.8 settings**: dense, all on GPU, 48K / ubatch 512 (64K or ubatch 2048 OOM, 15.8 GB peak),
  MTP n-max 2, `--reasoning-effort medium` (template default xhigh), temp 1.0 → 78 / 56 t/s.
- **opencode lean agent** (branch `opencode-lean`, `d8fa440`, deleted): opencode compacts at
  window - max(15%, 16K), which on 32K was 16.4K while the build agent's fixed prompt + tools took 11.5K,
  so sessions compacted every 1-3 steps and never finished. Fix: `compaction {buffer 8000, keep 4000}`,
  a ~800-token prompt, fewer tools, `small_model` removed (it swapped router models for every title).
  The generic parts (tool-output caps, Playwright `--snapshot-mode none`) are in today's opencode config.
- **Router mode** (`run-router.sh` + `models.ini`): one llama-server switching models on request
  (~9 s per switch). Removed with the old models; it also held ~270 MB of VRAM.

## Inkling 2 Mini variants we tried

| Variant | Result |
|---|---|
| AtomicChat Q4_K (16.5 GB) | Needs ~10 expert blocks in RAM: 44 t/s. Too big for 16 GB |
| drofn 16 GB mixes (NVFP4 experts, KLD 0.0133 at 13.4 GB) + AtomicChat's uncensoring LoRA via `--lora` | LoRA applies (refusals 7/8 → 0/8) but costs 33% speed (62 → 42 t/s); less VRAM headroom |
| IsValorum Abliterated APEX MiniPlus (13.0 GB) | 68 t/s at 64K without drafter (+6%), but drafts accept only 29% (abliteration shifts the distribution); no published quality data |
| Unsloth / drofn / IsValorum drafter GGUFs | Old format, rejected by current PR #32218 (`markov_w2` missing): we convert our own |

## Lessons that still apply

- **Run the server and long benchmarks as systemd user units.** On 2026-10-26 `systemd-oomd` killed the
  kitty terminal (with Claude Code inside) because `--load-mode none` copied 16 GB of experts into
  process memory and the prompt cache defaulted to 8 GB. Hence `LOAD_MODE=auto` and `CACHE_RAM=4096`.
- **One TERM to llama-server** (`setsid` in run.sh): a doubled Ctrl+C made it crash and hold the VRAM,
  so the next start OOMed.
- **Launch MCP servers directly** (the venv's python, not `uv run`): a wrapper process made llama-server
  hang on shutdown holding 14.6 GB.
- **Keep tool names stable** (`web_search`, `web_fetch`, `browser_*`): renaming breaks chats already
  open in the web UI.
- **VRAM above ~15.8 GB** froze hyprlock once (recovery: `allow_session_lock_restore`, restart hyprlock).
- **Close WebGL browser tabs before benchmarking**: three.js pages held ~400 MB and 21% of the GPU and
  turned 64 t/s into 56 t/s and working configs into OOMs.
- **Benchmark claims vs this machine**: Qwen3.8 and Inkling looked similar on paper; measured speed,
  VRAM fit and drafter acceptance decided it.

## Where the old code is

Everything removed is in git history before the commit "Inkling 2 Mini as the base".
`git show fda529b:run-qwen.sh`, `git show fda529b:run-bolt.sh`, `git show fda529b:docs/llama-cpp-tuning.md`
(full Nemotron tuning write-up), `git show fda529b:bench/agent.py` (jcode agent benchmark).
Deleted branches, recoverable while the commits exist: `opencode-lean` `d8fa44093c38055e974d54351c1add964c6fc634`,
`feature/nemo-codes` `9bed6557c54829e55835934ae99f52b90f1742d0` (an unfinished `bench/tui.py`),
`jcode` `27c9f148ee65d03cfa02bbc7885bc9df4180ea0e` (already merged).
