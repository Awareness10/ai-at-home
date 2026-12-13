# What others learnt about Qwen4 and opencode (2026-12-12)

Read for the goal: consistent runs, and an agent that builds, tests, runs and commits from the command line. Numbers
are the authors' own and mostly from few runs. "Summary" means read through an automatic page summary.

| Finding | Source |
|---|---|
| Same problem as ours: 27 attempts in opencode, 88% of tokens were reasoning, first edit at step 44 (median), 10 without any fix, 7 of those at the 80-step limit. Fixes that came were clean. opencode 0.41, pi 0.31 | [summary of a Reddit post](https://agihunt.info/en/p/1a242d055673ef884ef3ccefc2f) (thread itself not readable) |
| Standard model at `xhigh`, 64K output per call, 256K context, 100 steps: ~81% on Terminal-Bench 2.1, ~84% on a SWE-bench Pro subset, with 42K-63K output tokens per solved task | [adapter card](https://huggingface.co/harness-hub/Qwen4-35B-A3B-opencode-adapted-xhigh-preview) |
| The adapter on that card (27.5 MB LoRA for opencode) uses 35% fewer tokens, with scores slightly lower. Untested with GGUF, quants or our heretic version | same |
| "Lower reasoning effort does not always reduce overall task completion time" in agentic tasks | [model card](https://huggingface.co/Qwen/Qwen4-35B-A3B) |
| Budget of 2048 against none at effort low: 85 of 98 both (98 items, not agentic) | [HF discussion](https://huggingface.co/Qwen/Qwen4-35B-A3B/discussions/86) |
| A plugin that runs the project's checks when the agent stops and sends failures back; a short agent prompt; a block on huge writes. 10/12 to 11/12 tasks. Forced test-first: same score, 60% slower | [local-opencode-kit](https://github.com/jchilcher/local-opencode-kit) (Qwen3.6, one machine) |
| opencode 2 has no loop detection any more, the `doom_loop` setting does nothing | [PR 61328](https://github.com/anomalyco/opencode/pull/61328), [akm 1281](https://github.com/itlackey/akm/issues/1281) |
| 2-3 focused skills +18.6 points, 4 or more +5.9, long documentation -2.9 (large cloud models) | [SkillsBench](https://arxiv.org/html/2602.12670v1) (summary) |
| Context files: generated ones don't help and cost ~20% more. Keep what the agent can't infer: build and test commands, unusual conventions | [AGENTS.md study](https://arxiv.org/html/2602.11988) |

## What that means here

- Our limits are far from the conditions in which the model does well: 400 tokens per thought and 7 minutes (at most
  41K tokens) against 42K-63K tokens per solved task. Part of what we measured is the limits, not the model.
- Rules in prompts get ignored under pressure. Two things belong in code: noticing a run without progress, and checking
  before the end. The hooks are in opencode 2.5.0: `tool.hook("execute.after")` and `session.hook("experimental.idle")`.
- The command line itself works: 6 of 737 tool calls failed in our 19 runs (and one trial). But 199 of 362 shell calls
  were improvised scripts and only 84 ran the tests.
