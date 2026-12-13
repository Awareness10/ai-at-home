# Qwen4-35B-A3B heretic on 16 GB

How the current setup was found, what each setting does, and what didn't work. Measured 2026-12-09 on an
RTX 4070 Ti SUPER 16 GB (~1.1 GB used by the desktop and Sunshine), Ryzen 7 7700X, 32 GB DDR5, llama.cpp
`5e01c729d` + `patches/llama.cpp-dspark-vocab.patch` (the patch only matters for Inkling).

## The model

[Qwen4-35B-A3B](https://huggingface.co/Qwen/Qwen4-35B-A3B) (Alibaba, Apache-2.0, released 2026-12-03):
35B-parameter MoE with 3B active (256 experts of width 512, 8 routed + 1 shared), 40 layers in a 3:1 pattern
of Gated DeltaNet (linear attention, fixed-size state) and Qwen Sparse Attention (2 KV heads, a lightning
indexer picks at most 2048 tokens to attend to), 4-branch hyper-connections, a 1-layer MTP head, 1M native
context, text + image + video input. On top: a **20B-parameter n-gram embedding table** (bigrams/trigrams
looked up at layer 2) that costs no compute, only storage.

We run [OS-Software's Uncensored Heretic v2](https://huggingface.co/OS-Software/Qwen4-35B-A3B-Uncensored-Heretic-v2-GGUF)
at unsloth's UD-Q4_K_XL (24.7 GB + the 11.5 GB n-gram table). Their edit (OT-Ridge on attention and
DeltaNet output projections of layers 18-39 + low-rank edits on 128 of the routed experts in layers 18-31)
gives, on their tests: refusals 206/208 → 17/208, MMLU 81.6 → 80.5, HumanEval 90.0 → 93.9, KL 0.07 against
the original quant. UD-Q4_K_XL is the format they evaluated.

### Why this file

| Candidate (all "heretic") | Why not / why |
|---|---|
| **OS-Software v2, UD-Q4_K_XL** | Lowest refusals with published MMLU/HumanEval; unsloth's file layout, so unsloth's n-gram tables and MTP update apply byte for byte |
| synthetic0x/Qwen4-35B-A3B-Heretic-GGUF (most downloads) | V1 still refuses 44% on its own judged test; the V2 LoRA fixes that but costs 4 points of GPQA and 4x more unfinished thinking. Single-file GGUFs |
| Smaller formats (UD-Q3_K_XL, IQ3) | Would leave more VRAM for the expert cache, but nobody evaluated the heretic edit at those; 4-bit experts were worth keeping |

### MTP graft

OS-Software's files (2026-12-06) predate Qwen's MTP update (2026-12-07; unsloth measured accepted length
2.51 → 3.07 with 3 drafts). Their NOTICE.txt says the MTP layer (blk.40) and the header are unchanged from
unsloth's original release, and the header matches unsloth's updated file byte for byte, so
`scripts/graft_mtp.py` copies the updated layer's 594 MB in place. model.yml has the sha256 before and after.

## Where the memory goes

| Part | Size | Where |
|---|---|---|
| Backbone: attention, DeltaNet, shared experts, hyper-connections, output head | 2.3 GB | GPU |
| Routed experts, 41 layers (incl. MTP) | 20.4 GB | RAM (mmap) + an LRU cache of 6.5 GB in VRAM |
| n-gram table (`per_layer_token_embd`) | 11 GB | disk; only the rows a prompt uses are read (`--lazy-mode on`) |
| Sparse-attention KV cache, q8_0 | 10.6 KB/token: 1.36 GB at 128K | GPU |
| Indexer key cache | 2.7 KB/token: 0.34 GB at 128K | GPU |
| DeltaNet state | 63 MB, any context | GPU |
| Prompt compute buffers (main + MTP) | grow with context x ubatch: ~1.6 GB for the MTP context alone at 192K/ub 2048 | GPU |

So the whole context costs ~13 KB per token, about a tenth of a dense model of this size. What limits
context on 16 GB is the prompt compute buffer, which scales with context x ubatch.

## Current setup and numbers

`run.sh` defaults: 128K context, ubatch 2048, all routed experts in RAM with a 6500 MiB GPU cache
(`--moe-cache-mib 6500 --moe-cache-cpu-share 0.5`), n-gram table lazily read from disk, built-in MTP with
2 drafts, q8_0 KV, flash attention, effort `high` unless the request says otherwise, sampling
1.0 / 0.95 / 20 / 0 (Qwen's thinking-mode recommendation). **Peak VRAM 15.1-15.3 GB.** RAM: the experts
are mmapped (page cache), the process itself stays small; ~22 GB of RAM still available while serving.

`bench/speed.py` (16K-token prompt; follow-up = 1.5K new tokens on a cached prompt; 500 tokens of code and
of prose at effort `none`; 2 repetitions):

| Config (`bench/configs.txt`) | Prefill t/s | Follow-up t/s | Code t/s (accept) | Prose t/s (accept) | VRAM peak |
|---|---|---|---|---|---|
| **default** | 1599 | 1405 | **104.5** (0.80) | **89.8** (0.41) | 15.3 GB |
| CPU share 0 (`MOE_CPU_SHARE=0`) | 1621 | 1460 | 95.6 (0.75) | 91.2 (0.43) | 15.3 GB |
| CPU share 0.25 | 1610 | 1430 | 94.4 (0.74) | 85.6 (0.40) | 15.3 GB |
| 3 drafts (`DRAFT_N=3`) | 1607 | 1462 | 105.8 (0.65) | 77.5 (0.27) | 15.3 GB |
| no MTP (`SPEC=0`) | 1755 | 1592 | 78.5 | 88.1 | 13.6 GB |
| MTP from before the graft | 1614 | 1465 | 98.3 (0.67) | 88.0 (0.40) | 15.1 GB |

Run-to-run noise is about ±3 t/s. The sweep that found the default used `--quick` (4K prompt, 1 repetition):

| Quick config | Prefill t/s | Code t/s (accept) | Prose t/s (accept) | VRAM peak |
|---|---|---|---|---|
| all experts in RAM, no cache, 3 drafts | 1393 | 54.7 (0.68) | 34.8 (0.30) | 8.7 GB |
| cache 5000 / 6000 / 7000 MiB, 3 drafts | 1577 / 1700 / 1617 | 80.4 / 88.5 / 98.7 | 70.2 / 75.8 / 79.3 | 13.7 / 14.7 / 15.7 GB |
| 12 expert layers fixed on the GPU (`CPU_MOE=29`) | 1789 | 74.5 (0.61) | 50.7 (0.27) | 15.4 GB |
| cache 6500, 3 drafts / 2 drafts | 1597 / 1598 | 93.6 / 95.4 | 76.8 / 88.2 | 15.2 GB |
| 64K, cache 8300, 2 drafts | 1591 | 102.2 (0.78) | 90.8 (0.41) | 15.0 GB |
| 192K, ub 1024, cache 5000 | 1023 | 85.7 (0.76) | 77.0 (0.37) | 14.2 GB |
| 256K, ub 512, cache 4500 | 614 | 80.5 (0.78) | 75.4 (0.39) | 14.2 GB |

opencode smoke test (fix a failing `median` test in a two-file repo, `opencode run --standalone`): 25 s,
correct fix, ran the tests before and after.

## Context length

**128K is the realistic best for agentic coding on this card**, and it's the default. `bench/longctx.py` (real
C++ source as the prompt, a made-up constant planted at 30% depth, effort `low`), default settings:

| Prompt tokens | Prefill | Prefill t/s | Generation t/s | Found the constant |
|---|---|---|---|---|
| 16K | 10.5 s | 1568 | 87.6 | yes |
| 33K | 19.9 s | 1650 | 103.6 | yes |
| 66K | 40.4 s | 1624 | 87.9 | yes |
| 98K | 61.1 s | 1610 | 84.4 | yes |
| 123K | 76.1 s | 1617 | 85.2 | yes |

("Found" = the constant is in the answer, not just the thinking. An earlier run up to 127K: 81 s prefill,
78 t/s generation.)

Prefill speed stays flat and generation loses only ~10-15% at 123-127K, because the sparse attention reads at most
2048 selected tokens per step and 30 of 40 layers have a fixed-size state. In an agent loop only the new
tokens of each step are processed (the rest comes from the prompt cache), so the ~80 s is paid once, or
after the cache is evicted.

Beyond 128K, the prompt compute buffer forces a smaller ubatch:

| Context | Settings | Prefill t/s | Generation t/s | Notes |
|---|---|---|---|---|
| 64K | `CTX=65536 MOE_CACHE=8300` | 1590 | 102 code / 91 prose | only ~+5% over 128K |
| **128K** | default | 1600 | 104 / 90 (78-85 at 123-127K deep) | |
| 192K | `CTX=196608 UBATCH=1024 MOE_CACHE=5000` | ~990 | 76 at 190K deep | 190K prompt: 3.2 min prefill, constant found; 14.0 GB, so ~1000 MiB more cache would fit |
| 256K | `CTX=262144 UBATCH=512 MOE_CACHE=4500` | ~610 | 80 / 75 (quick, shallow) | a full 250K prompt would take ~7 min to prefill |

192K works if a session really needs it; 256K is usable for one-off long-document reads, not for an agent
loop. opencode compacts at its context limit minus its buffer, so set `limit.context` to the server's CTX
(opencode/opencode.json.in has 131072).

## How we got there

| Step | Effect |
|---|---|
| All experts in RAM, MTP (3 drafts) | 1393 prefill, 54.7 code / 34.8 prose t/s, 8.7 GB VRAM |
| **GPU expert cache** `--moe-cache-mib` 5000 / 6000 / 7000 | code 80 / 89 / 99, prose 70 / 76 / 79. ~+9 t/s per GB |
| Fixed expert layers instead (`--n-cpu-moe 29`, 12 layers on the GPU, same VRAM as cache 6500) | 74.5 / 50.7: worse. Routing is skewed, so a cache holds the experts that matter; fixed layers hold all of a few layers |
| 2 drafts instead of 3 | prose 77 → 88 (acceptance 0.29 → 0.43), code same |
| `--moe-cache-cpu-share 0.5` | the CPU computes half of the cache misses instead of uploading the experts: +3-6 t/s on code |
| ubatch 1024 instead of 2048 | saves 650 MB but prefill 1600 → 1060 t/s; not worth it at 128K |

## Things that didn't work / gotchas

- **Fixed expert layers + cache** (`CPU_MOE=34 MOE_CACHE=3500`) and `CPU_MOE=27`: OOM.
- **192K / 256K at ubatch 2048**: the MTP context's prompt compute buffer (1.6 / 2.0 GB) doesn't fit;
  use the ubatch values in run.sh's header.
- **The model's own chat template rejects efforts other than xhigh/high/low/off.** opencode's `medium`
  got a 400 from llama.cpp, and `chat_template_kwargs: {"reasoning_effort": "none"}` raised in the template.
  `templates/qwen4.jinja` is the same template with aliases: none → off, minimal → low, medium → high,
  max → xhigh. Requests with no effort get `high` (Qwen's default and recommendation for agentic work).
- **Thinking is preserved across turns by default** (`preserve_thinking`), so earlier reasoning stays in the
  context; opencode sends it back as `reasoning_content`.
- The VRAM cache is allocated in full at start, so the "VRAM after load" is the peak; 7000 MiB peaked at
  15.65 GB, too close to the ~15.8 GB at which the lock screen froze once.

## Effort `low`, Swift and heretic v3 against the default

Measured 2026-12-13, same tasks and limits as in the next section, settings of v3.1.0 (8192 tokens per thought, guard
plugin). Only the model or the effort differs. All files are UD-Q4_K_XL.

- **Swift**: [Swift-Qwen4 heretic](https://huggingface.co/OS-Software/Swift-Qwen4-35B-A3B-Uncensored-Heretic-GGUF), a
  finetune that thinks less ([original card](https://huggingface.co/ukisai/Swift-Qwen4-35B-A3B)), with the same kind of edit.
- **v3**: [heretic v3](https://huggingface.co/OS-Software/Qwen4-35B-A3B-Uncensored-Heretic-v3-GGUF), the successor of our v2.

| Hidden tests passed | v2 `high` (default) | v2 `low` | Swift `high` | Swift `xhigh` | v3 `high` |
|---|---|---|---|---|---|
| `pool` (of 16) | 16, 13, 16, 15 | 13, 14, 14, 14 | 14, 15, 15, 16 | 16, 15, 16, 15 | 16, 15, 15, 14 |
| `sheet` (of 14) | 13, 13, 14, 11 | 12, 14, 13, 14 | 13, 13, 13, 13 | 14, 13, 10, 12 | 11, 13, 10, 10 |
| `platformer` (of 10) | 10, 10, 7, 10 | 9, 7, 10, 10 | 10, 10, 9, 7 | 10, 10, 10, 10 | 7, 10, 10, 9 |
| Average | 92% | 90% | 92% | **95%** | 87% |
| Everything right, of 12 | 6 | 4 | 3 | **7** | 3 |
| Time, average | 683 s | 520 s | **223 s** | 356 s | 293 s |
| Stopped at 20 minutes | 4 | 1 | 0 | 0 | 0 |
| Output tokens, average | 58K | 46K | 18K | 30K | 25K |

| Small command line tasks | v2 `high` | Swift `high` | Swift `xhigh` | v3 `high` |
|---|---|---|---|---|
| `rustlog` (of 15), `gitmerge` (of 14), one run each | 15, 14 | 15, 14 | 15, 14 | 15, 14 |
| `cwords` (of 15) | 15, 14, 14, 14, 14, 14 | 13 | 12, 14, 14, 13, 14 | 10 |

- Swift saves time without a visible loss of score. At `xhigh` it takes half the time of the default. Its lead of 2-3
  points is within the noise of 12 runs; the time and the missing timeouts are the clear difference.
- Swift is weaker on `cwords` (13.4 against 14.2 on average) and at `xhigh` uneven on `sheet` (10 to 14). It misses
  `test_bad_formula_changes_nothing` in 7 of 8 runs, v2 at `high` in 1 of 4.
- v2 at `low` is faster than at `high`, but never got `pool` completely right.
- v3 is the weakest here, mostly because of `sheet`.
- Not measured: v2 at `xhigh`, long sessions, anything but coding.

## opencode: 400 or 8192 tokens per thought

Measured in the night to 2026-12-13 with `bench/agent/`: hidden tests, 20 minutes per run, opencode 2.5.0. This
replaces the choice of 400 in the next section, which came from runs of 7-9 minutes.

**Three tasks with hard bugs**, hidden tests passed per run:

| Task (untouched) | 400, v3.0.0 | 3072 | 8192, same rules | 8192, other rules |
|---|---|---|---|---|
| `pool` (7/16) | 14, 15, 15 | 14, 14 | 16, 13, 16, 15 | 15, 15, 14, 14 |
| `sheet` (3/14) | 14, 13, **3** | 13, 13 | 13, 13, 14, 11 | 13, 13, 12, 11 |
| `platformer` (4/10) | 7, 7, **4** | 7, 6 | 10, 10, 7, 10 | 10, 10, 10 |

| | 400 (9 runs) | 8192, same rules (12 runs) |
|---|---|---|
| Everything right | 1 | 6 |
| Hidden tests passed, average | 74% | 92% |
| Worst run | 3 of 14 | 7 of 10 |
| Ended at the 80-step limit | 5 | 0 |
| Stopped at 20 minutes | 0 | 4 |
| Time, average | 506 s | 683 s |

- The two bad runs at 400 (3/14 and 4/10) used all 80 steps on scripts and never changed the code. No run at 8192 did.
- `platformer` was solved completely in 6 of 7 runs at 8192 (without the LoRA) and in none of 5 below that. On `pool` and `sheet` the scores
  are alike apart from the one bad run.
- 90% of the thoughts that end by themselves are shorter than ~2700 tokens. But cutting at 3072 gave the scores of 400:
  the few long thoughts are where hard bugs get solved.
- At 8192 the code was often right long before the run ended (`platformer` at 279 s of 378 s, 808 s of 1200 s).
  `bench/agent/timeline.py` shows this per run.

**Command line tasks**, one run per setting: the Rust project (build errors, missing feature, commit) 15/15 except one 14/15
at effort `low`; the git task (merge with conflicts, delete a branch, fix on a new branch) 14/14 in all seven
settings; the C project (`make check` with AddressSanitizer) 14 or 15 of 15. They take 1-4 minutes. The budget makes no difference.

**What did not help** (in the column "other rules", or on its own):

- Shorter `AGENTS.md` with "use the project's commands, edit early, stop when done" and five instead of seven skills:
  no better, and 11-12 of 14 on `sheet` with the strictest version. The v3.0.0 rules and skills stay.
- A last step "compare your work with the request" before the end: 14 runs, no hidden test gained in the 11 where it can be
  scored, 30-50% more time. (The three git runs were complete at the end, snapshots don't show when.)
- Effort `low` with 8192: 15/16, 13/14, 10/10 in one run per task. The longer test is in the section above.
- The [opencode LoRA](https://huggingface.co/harness-hub/Qwen4-35B-A3B-opencode-adapted-xhigh-preview)
  (`scripts/lora_to_gguf.py`, effort `xhigh`): 14/16, 13/14, 4/10 and slower. It was trained on the original model, not heretic.
  Note: llama-server applies a LoRA at scale 1 to requests that don't name it, also with `--lora-init-without-apply`.

**`guard` plugin**: in these runs its reminders fired in 3 of the runs at 3072 or 8192 and a failing check was never needed, because
the model ran the tests itself. So its effect on scores is not shown. What it does fix: `git rebase --continue` opened an
editor and blocked a run for 120 s.

Limits of these numbers: few runs, small projects (up to ~300 lines), tasks written by us, and the 8192 runs partly with the
plugin and the 400 runs without.

## opencode: prompt size, thinking budget, skills

Measured 2026-12-12 with a logging proxy between opencode 2.5.0 and llama-server.

**Fixed prompt: ~11.5K → 5.7K tokens per request**, with seven skills, a todo list and library docs added.

| Cut or moved | How |
|---|---|
| ~13 skills of Claude Code and opencode's `report`, found through `~/.claude/skills` | `skill` denied for `*`, then allowed by name |
| `~/.claude/CLAUDE.md`, which opencode loads if it has no global `AGENTS.md` | `setup.sh` links our `AGENTS.md` to `~/.config/opencode/` |
| Code Mode (`execute`) and its catalog: image/video generation, automations, session tools | denied; Qwen used `execute` to simulate code in JavaScript |
| 15 Playwright tools | only the `browser` subagent has them |

`web_docs` calls Context7's HTTP API directly: one tool of ~590 characters and one call per lookup, where
Context7's MCP server needs two. opencode caches MCP tool lists, so a new tool shows up from the second run.

**Thinking budget.** Without a limit the model can think until the output limit (32K tokens in one step).
`reasoning_budget_tokens` in the model's `options` goes through to llama-server, which ends the thought with
`reasoning_budget_message`. Same bug each time (`voxel-sandbox`, swimming code that breaks jumping on dry
ground), fresh session, scored with hidden tests:

| Budget per step | Time limit | Steps | Both reported bugs fixed | Nothing else broken | Committed |
|---|---|---|---|---|---|
| 1500 | 9 min | 17 | no | - | no |
| 1500 | 9 min | 25 | yes | no | no |
| 400 | 9 min | 37 | yes | no | no |
| 400 | 9 min | 43 | yes | no | no |
| 400 | 20 min | 146 | yes | yes | no, kept polishing a test |
| 400 | 15 min | 54 | no | - | no |

So this bug is at the edge of what the model can do alone, and six runs don't prove a difference. 400 was the
default in v3.0.0 because it acts more often and prints values instead of tracing code by hand. Small tasks (a one-file
function with tests, a broken button on a page) went right the first time.

**Five other tasks** (`bench/agent/`, 2026-12-12, one run each, 7 minutes at most, hidden tests passed; * = stopped
at the limit):

| Task | 400 | 800 | 1500 |
|---|---|---|---|
| `cents`: floats to whole cents in 7 modules | 16/16 | 16/16 | 16/16 |
| `merge3`: three-way merge from a spec | 18/18 | 18/18* | 18/18* |
| `pool`: three bugs in an async worker pool | 14/16 | 14/16 | 15/16 |
| `sheet`: three bugs in a spreadsheet engine | 13/14 | 14/14 | 13/14* |
| `platformer`: three physics bugs (untouched: 4/10) | 4/10* | 1/10* | 3/10* |
| Total time | 1606 s | 1541 s | 1749 s |

The scores are too close to pick a winner from one run each (400 also scored 2/18 in a trial of `merge3`, with 8
minutes). 1500 was the slowest and no better. At 400 the platformer run never edited a file: it found the causes,
but the thought was cut off before it got to a fix (42 of 48 thoughts), and each time it followed the second half
of `reasoning_budget_message`, "or print the real values and run it". The last eight scripts printed the same output.

**Edit-only message** (`platformer`, two runs each, same 7 minutes): "I edit the file now with my best fix so far, then
run the tests" instead of "make the simplest edit, or print the real values" gave 4/10 and 8/10 at 400, 4/10 and 7/10
at 800. Better than 4/10 and 1/10 with the old message, but one of the four still never edited the code.

What those runs have in common is `systematic-debugging`: both runs without any edit followed it and tried to
reproduce all three bugs first. The best `platformer` run (8/10) and the only complete `sheet` run (14/14) never
loaded a skill. That is a hint from few runs, not proof. The skill says nothing about several bugs in one report.

**Reply limit.** A tight budget can push the thinking elsewhere: one 400 run wrote 115,000 characters of
analysis into a notes file through the shell, up to the old limit of 32,768 tokens (over 6 minutes). With
`limit.output` 12288 that costs 2.4 minutes at most, and it fits in the 16,000 tokens opencode keeps free.

What did not help alone: effort `low`, and rules such as "think briefly". What helps most is a design: the
only early run that finished had 10 lines on when the swim code should act and when not. Use `xhigh`
or your own words for that.

**Step limit.** `steps: 80` ends a run that goes in circles with a status report; any reply continues it. In
one run the model had a correct fix after ~70 steps and spent 75 more on a test it could not get to fail on
the old code. opencode sends the limit notice as an assistant message, which llama-server continues by default
(one token, silent end), hence `--no-prefill-assistant` in `run.sh`.
