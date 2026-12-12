---
name: writing-plans
description: Use when a task needs more than about three edits or touches several files. Produces a short plan to follow step by step.
---

# Writing plans

A plan records decisions, so that no step needs rethinking.

Write it to `docs/plans/YYYY-MM-DD-<name>.md` if the project keeps plans there, otherwise in your reply:

- **Goal**: one sentence.
- **Design**: the mechanism in 3-8 lines. Name functions, fields and constants with their values. State the exact condition under which new behaviour is active, and when it is not.
- **Unchanged**: behaviour that must stay the same, and the test or command that shows it.
- **Steps**: 2-7 steps. Each names its files, the test that proves it, and ends with passing tests and a commit.

Check the design against its opposite: list two situations where the new code must do nothing, and give each a test.

Then put the steps in the todo list and do them in order. If a step shows the design is wrong, stop, change the design in the plan, and redo that step. Don't patch around it.
