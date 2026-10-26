#!/usr/bin/env python3
"""Agent benchmark: run small coding tasks through jcode and score them.

    bench/agent.py                          # every variant x every task, once
    bench/agent.py base slim -r 3           # chosen variants, 3 runs each
    bench/agent.py slim --tasks fix-bug     # one task (variants before --tasks)
    bench/agent.py --report                 # summary of everything in agent-results.jsonl

Needs the normal server (./run-bolt.sh) on :8080. Each run gets a fresh copy of the task
repo (a git repo, so checks can see what changed) and its own JCODE_HOME holding a copy of
~/.jcode/config.toml and prompt-overlay.md, so your real jcode setup is never touched.

Tasks live in bench/agent-tasks/<name>/: prompt.txt, repo/, and check.sh <workdir> <reply-file>
(exit 0 = pass). Variants live in bench/agent-variants.txt.

Scored per run: pass/fail, wall time, model steps (assistant messages), tool calls, failed
tool calls, exact repeats of an earlier call, and reasoning length.
"""
import argparse, collections, datetime, json, os, re, shlex, shutil, statistics, subprocess, sys, tempfile, time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.join(ROOT, "bench")
TASKS = os.path.join(HERE, "agent-tasks")
RESULTS = os.path.join(HERE, "agent-results.jsonl")
JCODE_HOME = os.path.expanduser("~/.jcode")
ERROR_RE = re.compile(r"^(error|Error|ERROR)\b|Traceback \(most recent|Exit code: [1-9]|old_string not found")


def load_variants():
    """agent-variants.txt lines: `name  KEY=value ...  --jcode-flag value ...`.

    Keys: EFFORT=<level> sets reasoning_effort for nemotron-bolt; OVERLAY=<file> (relative to
    bench/) replaces ~/.jcode/prompt-overlay.md. Everything else is passed to `jcode run`.
    """
    variants = {}
    for line in open(os.path.join(HERE, "agent-variants.txt")):
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        name, *rest = shlex.split(line)
        env = dict(t.split("=", 1) for t in rest if re.match(r"^[A-Z_]+=", t))
        flags = [t for t in rest if not re.match(r"^[A-Z_]+=", t)]
        variants[name] = (env, flags)
    return variants


def make_home(tmp, env):
    home = os.path.join(tmp, "jhome")
    os.makedirs(os.path.join(home, "runtime"))
    cfg = open(os.path.join(JCODE_HOME, "config.toml")).read()
    if "EFFORT" in env:
        cfg, n = re.subn(r'(?m)^reasoning_effort = ".*"$', f'reasoning_effort = "{env["EFFORT"]}"', cfg)
        if n != 1:
            sys.exit("EFFORT: expected exactly one `reasoning_effort = ...` line in ~/.jcode/config.toml")
    open(os.path.join(home, "config.toml"), "w").write(cfg)
    overlay = os.path.join(HERE, env["OVERLAY"]) if "OVERLAY" in env else os.path.join(JCODE_HOME, "prompt-overlay.md")
    if os.path.exists(overlay):
        shutil.copy(overlay, os.path.join(home, "prompt-overlay.md"))
    return home


def kill_leftovers(home):
    """jcode may start a background daemon for the run; stop the ones using this JCODE_HOME."""
    for pid in subprocess.run(["pgrep", "jcode"], capture_output=True, text=True).stdout.split():
        try:
            if f"JCODE_HOME={home}".encode() in open(f"/proc/{pid}/environ", "rb").read().split(b"\0"):
                os.kill(int(pid), 15)
        except (FileNotFoundError, ProcessLookupError, PermissionError):
            pass


def session_stats(home, session_id):
    path = os.path.join(home, "sessions", f"{session_id}.json")
    if not session_id or not os.path.exists(path):
        return {}
    msgs = json.load(open(path))["messages"]
    results, steps, calls, errors, repeats, reasoning = {}, 0, 0, 0, 0, 0
    seen = set()
    for m in msgs:
        for b in m["content"] if isinstance(m["content"], list) else []:
            if isinstance(b, dict) and b.get("type") == "tool_result":
                results[b["tool_use_id"]] = b
    for m in msgs:
        if m["role"] != "assistant":
            continue
        steps += 1
        for b in m["content"] if isinstance(m["content"], list) else []:
            if not isinstance(b, dict):
                continue
            if b.get("type") == "reasoning":
                reasoning += len(b.get("text", ""))
            if b.get("type") == "tool_use":
                calls += 1
                key = (b["name"], json.dumps({k: v for k, v in b["input"].items() if k != "intent"}, sort_keys=True))
                repeats += key in seen
                seen.add(key)
                r = results.get(b["id"], {})
                text = r.get("content") if isinstance(r.get("content"), str) else json.dumps(r.get("content"))
                errors += bool(r.get("is_error") or ERROR_RE.search(text or ""))
    return {"steps": steps, "tool_calls": calls, "tool_errors": errors, "repeats": repeats, "reasoning_chars": reasoning}


def run_one(task, variant, env, flags, timeout):
    tdir = os.path.join(TASKS, task)
    prompt = open(os.path.join(tdir, "prompt.txt")).read().strip()
    tmp = tempfile.mkdtemp(prefix=f"agent-{task}-{variant}-")
    work = os.path.join(tmp, "work")
    shutil.copytree(os.path.join(tdir, "repo"), work)
    git = ["git", "-c", "user.name=bench", "-c", "user.email=bench@localhost"]
    subprocess.run(["git", "init", "-q"], cwd=work, check=True)
    subprocess.run(["git", "add", "-A"], cwd=work, check=True)
    subprocess.run(git + ["commit", "-qm", "task"], cwd=work, check=True)
    home = make_home(tmp, env)

    t0 = time.time()
    status, reply, session_id = "ok", "", None
    try:
        p = subprocess.run(["jcode", "run", "--json", "--no-update", "-C", work, *flags, prompt],
                           env={**os.environ, "JCODE_HOME": home, "JCODE_RUNTIME_DIR": os.path.join(home, "runtime")},
                           capture_output=True, text=True, timeout=timeout)
        try:
            out = json.loads(p.stdout)
            reply, session_id = out.get("text") or "", out.get("session_id")
        except json.JSONDecodeError:
            status = f"jcode exit {p.returncode}: {(p.stderr or p.stdout).strip()[-200:]}"
    except subprocess.TimeoutExpired:
        status = "timeout"
        sessions = os.path.join(home, "sessions")
        if os.path.isdir(sessions):  # still score the steps it took
            files = sorted(f for f in os.listdir(sessions) if f.endswith(".json"))
            session_id = files[-1][:-5] if files else None
    wall = time.time() - t0
    kill_leftovers(home)

    reply_file = os.path.join(tmp, "reply.txt")
    open(reply_file, "w").write(reply)
    passed = subprocess.run([os.path.join(tdir, "check.sh"), work, reply_file], capture_output=True).returncode == 0
    r = {"task": task, "variant": variant, "env": env, "flags": flags, "pass": passed, "status": status,
         "wall_s": round(wall, 1), **session_stats(home, session_id), "workdir": tmp,
         "time": datetime.datetime.now().isoformat(timespec="seconds")}
    return r


def summary(rows):
    groups = collections.defaultdict(list)
    for r in rows:
        groups[r["variant"]].append(r)
    print("| Variant | Pass | Mean time | Steps | Tool calls | Failed calls | Repeats | Reasoning chars/run |")
    print("|---|---|---|---|---|---|---|---|")
    for v, rs in groups.items():
        mean = lambda k: statistics.mean(r.get(k, 0) for r in rs)
        print(f"| {v} | {sum(r['pass'] for r in rs)}/{len(rs)} | {mean('wall_s'):.0f} s | {mean('steps'):.1f} | "
              f"{mean('tool_calls'):.1f} | {mean('tool_errors'):.1f} | {mean('repeats'):.1f} | {mean('reasoning_chars'):.0f} |")
    tasks = sorted({r["task"] for r in rows})
    print("\n| Variant | " + " | ".join(tasks) + " |\n|---|" + "---|" * len(tasks))
    for v, rs in groups.items():
        cells = []
        for t in tasks:
            tr = [r for r in rs if r["task"] == t]
            cells.append(f"{sum(r['pass'] for r in tr)}/{len(tr)}, {statistics.mean(r['wall_s'] for r in tr):.0f} s" if tr else "–")
        print(f"| {v} | " + " | ".join(cells) + " |")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("variants", nargs="*", help="variant names from bench/agent-variants.txt (default: all)")
    ap.add_argument("--tasks", nargs="+", help="task names (default: all in bench/agent-tasks)")
    ap.add_argument("-r", "--repeat", type=int, default=1)
    ap.add_argument("--timeout", type=int, default=600, help="seconds per run (default 600)")
    ap.add_argument("--report", action="store_true", help="summarize agent-results.jsonl and exit")
    a = ap.parse_args()

    if a.report:
        rows = [json.loads(l) for l in open(RESULTS)] if os.path.exists(RESULTS) else []
        if a.variants:
            rows = [r for r in rows if r["variant"] in a.variants]
        summary(rows)
        return

    try:
        urllib.request.urlopen("http://127.0.0.1:8080/health", timeout=3)
    except OSError:
        sys.exit("llama-server is not running on :8080; start ./run-bolt.sh first")
    variants = load_variants()
    names = a.variants or list(variants)
    unknown = [n for n in names if n not in variants]
    if unknown:
        sys.exit(f"unknown variant(s): {', '.join(unknown)}; see bench/agent-variants.txt")
    tasks = a.tasks or sorted(d for d in os.listdir(TASKS) if os.path.isdir(os.path.join(TASKS, d)))

    rows = []
    # Interleave variants within each repetition so server warm-up and drift hit all of them alike.
    for rep in range(a.repeat):
        for task in tasks:
            for v in names:
                env, flags = variants[v]
                r = run_one(task, v, env, flags, a.timeout)
                r["rep"] = rep
                with open(RESULTS, "a") as f:
                    f.write(json.dumps(r) + "\n")
                rows.append(r)
                print(f"{v:14} {task:12} {'PASS' if r['pass'] else 'FAIL'}  {r['wall_s']:6.0f} s  steps {r.get('steps', '?')}"
                      f"  calls {r.get('tool_calls', '?')}  failed {r.get('tool_errors', '?')}  repeats {r.get('repeats', '?')}"
                      f"  {r['status'] if r['status'] != 'ok' else ''}", flush=True)
    print()
    summary(rows)


if __name__ == "__main__":
    main()
