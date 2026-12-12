---
name: git-workflow
description: Use for branches, worktrees, splitting commits, resolving conflicts, merging or opening a pull request.
---

# Git workflow

- **Start**: `git status` and `git log --oneline -5`. Leave changes you didn't make alone. New work goes on a branch `feat/...` or `fix/...`.
- **Parallel work**: `git worktree add ../<repo>-<branch> -b <branch>`. Remove it with `git worktree remove` when merged.
- **Commit**: one logical change that builds and passes its tests. Stage files by name, and read `git diff --cached` first. Subject in the imperative, at most 72 characters, in the style of the log. Body only for the why.
- **Split a mixed tree**: commit file by file. For one file with two changes, write one part as a patch and use `git apply --cached`. Interactive flags (`-i`, `-p`) don't work here.
- **Conflict**: read both sides and the commits behind them, keep both intentions, then run the tests.
- **Finish**: tests and linter pass, no debug code, docs updated. Show the commits and ask: merge, pull request (`gh pr create`), or leave the branch?

Only with the user's explicit yes: push, force anything, `reset --hard`, `clean`, delete branches, rewrite pushed commits.
