---
name: code-review
description: Use to review a diff before merging, or to handle review comments you received.
---

# Code review

**Reviewing**: read `git diff <base>...HEAD`, then the code around each hunk. Look for, in this order:

1. Requirements: is each thing that was asked really done? Try the hardest one by running it.
2. Conditions that are too wide or too narrow: when does the new code run although it shouldn't?
3. Tests that would pass with a wrong implementation, or limits looser than the request.
4. Edge cases: empty, zero, first, last, repeated, out of range.
5. Leftovers: debug code, stray files, unused constants, stale docs.

Report findings, worst first: file:line, what goes wrong with which input, how to fix it. Prove a finding with a test or command, or mark it as a guess. No praise, no style remarks a formatter would catch. "Nothing found" is a valid result.

**Receiving**: check each comment against the code before acting. Fix what is right, one at a time, with a test. Say plainly when a comment is wrong, and why.
