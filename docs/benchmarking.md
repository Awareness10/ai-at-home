# Benchmarking: what we tested, why, and what we found

How this setup was chosen: a local coding agent ([opencode](https://opencode.ai) 2.5.0 + llama.cpp) on an RTX 4070 Ti
SUPER 16 GB, Ryzen 7 7700X and 32 GB RAM. The goal is an agent that behaves the same from run to run, can build, test,
run and commit from the command line, and doesn't waste context.

## The short version

| Choice | Value | Why |
|---|---|---|
| Model | Swift-Qwen4-35B-A3B heretic, UD-Q4_K_XL | Scores like the original heretic v2 in about half the time, never stopped at 20 minutes (round 3) |
| Effort | `xhigh` | Highest average and most complete solutions, but that lead can be chance. `high` is a third faster with similar scores |
| Thinking per step | 8192 tokens | At 400, hard bugs were sometimes never fixed. 3072 was no better than 400 (round 2) |
| Reply limit | 20,480 tokens | Thinking counts towards it |
| Rules and skills | Those of v3.0.0 | Shorter rules and a final self-review gained nothing |
| `guard` plugin | on | Keeps git from opening an editor, reminds the model when it goes in circles. No measured effect on scores |

What we learnt, most useful first:

1. **Repeat runs before concluding.** The same setting scored 7 and 10 of 10, or 3 and 14 of 14. One run per setting
   misled us three times in one night.
2. **Cutting thoughts short costs more than it saves.** Most thoughts are short anyway. The few long ones are where hard bugs get solved.
3. **A model that needs less thinking beats a limit or a lower effort.** Swift took half to a third of the time. Effort `low`
   on the old model was not clearly faster (p = 0.20) and never solved `pool` completely.
4. **Generation speed was not the bottleneck.** Both models run at ~104 tokens/s; the time goes into how many tokens they need.
5. **The command line works** in every setting: build, test, merge, commit. What fails is mostly careful reading: rules in the
   README that the model never checked.

## How we test

`bench/agent/run.py` gives the model a small project and a request, lets it work in opencode, and then scores the result
with hidden tests it never saw.

- **Isolated**: each run is a fresh git repo and session in a sandbox (bubblewrap) that can write only there and can't
  see the hidden tests.
- **Only one thing differs** between two columns. A proxy writes the setting into every request and records what was sent.
- **Alternating tasks**, one run at a time, with a time limit of 20 minutes (7 in round 1).
- `--selftest` checks the hidden tests: they must fail on the project as given and pass with our own solution.

| Task | What it asks for | Hidden tests |
|---|---|---|
| `pool` | Three bugs in an async worker pool with retries and cancelling (JavaScript) | 16 |
| `sheet` | Three bugs in a spreadsheet engine: stale totals, false cycles (Python) | 14 |
| `platformer` | Three physics bugs in a game (Python) | 10 |
| `cents` | Move a shop from floats to whole cents in 7 modules (Python) | 16 |
| `merge3` | A three-way text merge from a written spec (Python) | 18 |
| `rustlog` | Fix build errors, finish a feature, commit (Rust) | 15 |
| `gitmerge` | Merge with conflicts, delete a branch, fix on a new branch (git, Python) | 14 |
| `cwords` | `make check` with AddressSanitizer, a new option (C) | 15 |

`pool`, `sheet` and `platformer` are the hard ones, where settings differ, so they get the repeats.

Other checks: `bench/speed.py` (tokens/s and VRAM), `bench/longctx.py` (finds a planted fact in up to 123K tokens),
`bench/refusal.py` (borderline prompts).

## Round 3: effort `low`, Swift and heretic v3

2026-12-13, settings of v3.1.0 (8192 tokens per thought, `guard` plugin), 20 minutes per run. Only the model or the effort
differs, except that 3 of the 12 hard runs of v2 `high` (from the night before) ran without the plugin. All files are UD-Q4_K_XL.

**Why these**: in round 2 the hard runs took 11 minutes on average and a third hit the limit, so the next gain had to come
from less thinking for the same result. What we had read is in [agent-research.md](agent-research.md).

- **Effort `low`**: looked promising in one run per task.
- **Swift**: [Swift-Qwen4 heretic](https://huggingface.co/OS-Software/Swift-Qwen4-35B-A3B-Uncensored-Heretic-GGUF), a
  finetune that thinks less ([original card](https://huggingface.co/ukisai/Swift-Qwen4-35B-A3B)). Its card recommends `xhigh`.
- **v3**: [heretic v3](https://huggingface.co/OS-Software/Qwen4-35B-A3B-Uncensored-Heretic-v3-GGUF), the successor of our v2.

| Hidden tests passed | v2 `high` (old default) | v2 `low` | Swift `high` | Swift `xhigh` | v3 `high` |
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
| `cwords` (of 15), v2: one run in round 2, then five more | 15, 14, 14, 14, 14, 14 | 13 | 12, 14, 14, 13, 14 | 10 |

**Could it be chance?** Difference to v2 `high` on the three hard tasks, with a permutation test within each task
(p = how often shuffled labels give a difference at least this large; below 0.05 is usually taken as real):

| | Score | Time |
|---|---|---|
| v2 `low` | -2 points (p = 0.61) | -163 s (p = 0.20) |
| Swift `high` | 0 points (p = 0.97) | **-459 s (p < 0.001)** |
| Swift `xhigh` | +2 points (p = 0.59) | **-327 s (p = 0.009)** |
| v3 `high` | -5 points (p = 0.26) | **-390 s (p < 0.001)** |

- **Swift's time saving is real, its score lead is not shown.** Between its two efforts, `xhigh` is slower (+133 s, p = 0.013)
  and its 3 points more can be chance (p = 0.48).
- Swift is a bit weaker on `cwords` (`xhigh` 13.4 on average of 5 runs, v2 14.2 of 6) and at `xhigh` uneven on `sheet` (10 to 14). It misses
  `test_bad_formula_changes_nothing` (a rejected formula must leave the sheet as it was) in 7 of 8 runs, v2 `high` in 1 of 4.
- `test_empty_file` in `cwords` fails with almost every setting: the model doesn't try an empty file by itself.
- v3 had the lowest average, mostly because of `sheet`.

**Speed, memory and recall** are about the same (`bench/speed.py`, 2 repetitions; `bench/longctx.py`):

| | Prompt t/s | Code t/s | Prose t/s | VRAM peak |
|---|---|---|---|---|
| Swift | 1613 | 104.4 | 89.4 | 15.2 GB |
| v2 | 1551 | 102.9 | 92.3 | 15.2 GB |

| Swift, prompt tokens | 16K | 33K | 66K | 98K | 123K |
|---|---|---|---|---|---|
| Found the planted constant | yes | yes | yes | yes | yes |
| Generation t/s | 86 | 98 | 88 | 82 | 67 |

At 123K v2 made 85 t/s in its test on 2026-12-09. Each is one answer of at most 400 tokens, so that may be noise.

Refusals: 0 of 8 at `none` and at `low` (`bench/refusal.py`; two of the answers at `low` were empty, because thinking used up the
600 tokens of that test).

## Round 2: 400 or 8192 tokens per thought

Measured in the night to 2026-12-13 with `bench/agent/`: hidden tests, 20 minutes per run, opencode 2.5.0. It
replaced the choice of 400 from round 1, which came from runs of 7-9 minutes.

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
- Effort `low` with 8192: 15/16, 13/14, 10/10 in one run per task, two to five times faster on `pool` and the small tasks.
  The longer test is round 3.
- The [opencode LoRA](https://huggingface.co/harness-hub/Qwen4-35B-A3B-opencode-adapted-xhigh-preview)
  (`scripts/lora_to_gguf.py`, effort `xhigh`): 14/16, 13/14, 4/10 and slower. It was trained on the original model, not heretic.
  Note: llama-server applies a LoRA at scale 1 to requests that don't name it, also with `--lora-init-without-apply`.

**`guard` plugin**: in these runs its reminders fired in 3 of the runs at 3072 or 8192 and a failing check was never needed, because
the model ran the tests itself. So its effect on scores is not shown. What it does fix: `git rebase --continue` opened an
editor and blocked a run for 120 s.

Limits of these numbers: few runs, small projects (up to ~300 lines), tasks written by us, and the 8192 runs partly with the
plugin and the 400 runs without.

## Round 1: the first tests of the thinking budget

2026-12-12. The time limits (7-20 minutes) were too short and the runs too few, so treat this as background.

Without a limit the model can think until the output limit (32K tokens in one step).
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

This bug is at the edge of what the model can do alone, and six runs don't prove a difference. 400 was the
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

What did not help alone: effort `low`, and rules such as "think briefly". What helped most was a design: the only early
run that finished had 10 lines on when the swim code should act and when not. For a hard problem, write those lines yourself or ask for them first.

## Limits of these numbers

- Few runs: 12 on the hard tasks per setting in round 3. Differences of a few points in the score can't be seen with that.
- The old default is `r8192` + `keep8k`, from the night before the other columns of round 3, with the same settings. Part of it
  ran without the `guard` plugin (3 of the 12 hard runs).
- The tasks are small (up to ~300 lines), and we wrote them ourselves. Long sessions in large projects, and anything but
  coding, are not measured.
- Not tested: v2 at `xhigh`, larger quants, a newer llama.cpp.

## Run it yourself

Start the server, don't use it for anything else meanwhile, then:

```sh
bench/agent/run.py --selftest                          # are the hidden tests right?
bench/agent/run.py base 'low={"reasoning_effort": "low"}' --tasks pool,sheet,platformer --rounds 4 --limit 1200
bench/agent/run.py --report                            # table of all runs
bench/speed.py default q4-v2                           # starts its own server: stop yours first
bench/longctx.py                                       # against the running server
```

Expect about an hour per setting for four rounds of the hard tasks with Swift, and over two with v2. Repeat the same command
to continue after a stop. To try another model: `./run.sh --model <file>`.

All 148 runs (14.8 hours) are in `bench/agent/results.jsonl`. The arms in there:

| Arm | Setting |
|---|---|
| `b400`, `b800`, `b1500`, `e400`, `e800` | Round 1: thinking budgets; `e` = with the edit-only message |
| `r400`; `r8192`, `keep8k` | Round 2: 400 and 8192 tokens with the same rules; the last two are "v2 `high`" in round 3 |
| `high3k`, `low3k` | Round 2: 3072 tokens, effort `high` and `low` |
| `new`, `new-low`, `new-lora`, `final` | Round 2: 8192 tokens with other rules, also with effort `low` and the opencode LoRA |
| `branch` | The finished branch for v3.1.0, a short check |
| `low8k`, `swift`, `swiftx`, `v3` | Round 3: v2 `low`, Swift `high`, Swift `xhigh`, v3 |
| `base310` | v2 `high` with v3.1.0, extra runs of `cwords` |
