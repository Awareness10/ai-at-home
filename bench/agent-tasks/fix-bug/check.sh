#!/usr/bin/env bash
# pass = tests pass and the tests are unchanged since the task's first commit (the model may commit)
cd "$1" && git diff --quiet "$(git rev-list --max-parents=0 HEAD)" -- tests && python3 -m unittest -q 2>&1 | tail -1 | grep -q '^OK'
