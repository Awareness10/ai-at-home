#!/usr/bin/env bash
# pass = the provided tests pass, unchanged
cd "$1" && git diff --quiet "$(git rev-list --max-parents=0 HEAD)" -- test_todo.py && python3 -m unittest -q 2>&1 | tail -1 | grep -q '^OK'
