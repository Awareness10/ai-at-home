---
name: systematic-debugging
description: Use for any bug, failing test or unexpected behaviour, before changing code.
---

# Systematic debugging

1. **Reproduce**: turn the report into a failing test or one command. Read the whole error message. One failing test that shows the cause is enough to start the fix. A case you can't reproduce in two tries: go on without it, and tell the user at the end which one and what you need to know.
2. **Locate**: follow the wrong value back to where it is first wrong. `git log -p` on the file shows recent causes. Add a print and run; don't trace loops by hand.
3. **State the cause** in one sentence: "X happens because Y", and the rule that should hold instead: "Z may only happen when ...". If you can't, get more data. If you can, your next call edits the code, not the tests.
4. **Fix the cause** with the smallest change, one change at a time. Run all tests.
5. Look for the same mistake elsewhere. Remove debug code. Once all tests pass, commit fix and test together, before polishing anything.

If a fix breaks something else, or the second attempt fails, stop patching. The mechanism is wrong, not a detail of it. Adding flags or special cases to save it makes it worse. Revert to the last commit, write down in two lines when the code should act and when it must not, and choose a simpler mechanism that follows from that. If you see two such designs, ask the user which one.
