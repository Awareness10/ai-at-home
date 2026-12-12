#!/usr/bin/env python3
"""Show how the hidden test score changed during a run: when was the work done, and did later edits break it?

    bench/agent/timeline.py [PART OF A RUN NAME ...]     # all runs without arguments

Uses the snapshots opencode takes at every step, so it works afterwards and costs no model time. A snapshot has
no .git: tests about commits count as failed here, also when the run passed them.
"""
import json, subprocess, sys, tempfile
from pathlib import Path

from run import CACHE, RESULTS, score

REPOS = [p for p in (CACHE / "home/data/opencode/snapshot").glob("*/*") if (p / "objects").exists()]


def snapshots(log):
    """(seconds, tree) for every change of the files."""
    start, last = None, None
    for line in log.read_text().splitlines():
        event = json.loads(line)
        start = start or event["timestamp"]
        tree = (event.get("part") or {}).get("snapshot")
        if tree and tree != last:
            last = tree
            yield round((event["timestamp"] - start) / 1000), tree


def extract(tree, folder):
    for repo in REPOS:
        if subprocess.run(["git", f"--git-dir={repo}", "cat-file", "-e", tree], capture_output=True).returncode == 0:
            data = subprocess.run(["git", f"--git-dir={repo}", "archive", tree], capture_output=True, check=True).stdout
            subprocess.run(["tar", "x", "-C", folder], input=data, check=True)
            return True


for row in map(json.loads, RESULTS.read_text().splitlines()):
    log = CACHE / "runs" / row["run"] / "log.jsonl"
    if not log.exists() or (sys.argv[1:] and not any(part in row["run"] for part in sys.argv[1:])):
        continue
    steps, last = [], None
    for seconds, tree in snapshots(log):
        with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
            if extract(tree, tmp):
                passed = score(row["task"], Path(tmp))[0]
                if passed != last:
                    steps.append(f"{passed}@{seconds}s")
                    last = passed
    print(f"{row['run']:<36} end {row['passed']}/{row['total']} at {row['seconds']}s: {' '.join(steps)}", flush=True)
