#!/usr/bin/env python3
"""Let the local model work on small coding tasks in opencode and score the result with hidden tests.

    bench/agent/run.py --selftest                      # checks: must fail on repo/, pass with solution/
    bench/agent/run.py b400 'b800={"reasoning_budget_tokens": 800}' --rounds 3
    bench/agent/run.py --report

Needs a running llama-server (./run.sh) and nothing else using it. An arm is a name, optionally with JSON that
is merged into every chat request on its way to the server, so a setting that opencode drops can't go unnoticed.
A round is every task once per arm, so the arms see the same conditions over time. Runs that already have a
result are skipped: repeat the same command to continue, or raise --rounds for more. Each run is a fresh git
repo and a fresh session in a bubblewrap sandbox: it can write only there, can't see this folder, and
everything it started ends with it. Results go to results.jsonl, transcripts to ~/.cache/agent-bench/runs.

An arm's JSON can also hold "setup": a folder that takes the place of opencode/ for that arm.

A task is tasks/<name>/: prompt.txt, repo/ (what the model gets), check.py or check.mjs (hidden tests) and
solution/ (files over repo/) and/or solution.sh that pass them. history.sh makes more commits after the first.
"""
import argparse, collections, http.client, http.server, json, os, re, shutil, signal, statistics, subprocess, sys
import tempfile, threading, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
TASKS = HERE / "tasks"
RESULTS = HERE / "results.jsonl"
CACHE = Path.home() / ".cache/agent-bench"
SERVER, PROXY = 8080, 8099


# Appended to check.py: an endless loop costs one test, not all of them
PER_TEST_LIMIT = """

def _too_slow(*args):
    raise TimeoutError("test took too long")


import signal
signal.signal(signal.SIGALRM, _too_slow)
Check.setUp = lambda self: signal.alarm(4)
Check.tearDown = lambda self: signal.alarm(0)
"""


def new_repo(task, work):
    """The task's repo as the model gets it: one commit, and more if the task has a history."""
    shutil.copytree(TASKS / task / "repo", work)
    with open(work / ".gitignore", "a") as f:
        f.write("__pycache__/\nnode_modules/\n")
    script = "git init -q -b main && git add -A && git commit -qm Start\n"
    if (TASKS / task / "history.sh").exists():
        script += (TASKS / task / "history.sh").read_text()
    shell(script, work)


def shell(script, work):
    who = {f"GIT_{role}_{key}": value for role in ("AUTHOR", "COMMITTER") for key, value in (("NAME", "bench"), ("EMAIL", "bench@localhost"))}
    subprocess.run(["bash", "-c", script], cwd=work, check=True, env=os.environ | who, stdout=subprocess.DEVNULL)


class Proxy(http.server.BaseHTTPRequestHandler):
    """Passes requests on to llama-server, with `override` merged into chat requests."""
    protocol_version = "HTTP/1.1"
    override, seen, guard = {}, [], {}

    def log_message(self, *args):
        pass

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("content-length") or 0))
        if "completions" in self.path:
            request = json.loads(body) | Proxy.override
            body = json.dumps(request).encode()
            if request.get("tools"):
                # what the guard plugin has told the model so far
                said = re.findall(r"\[guard\] (?:\d+ (commands)|The same (output)|`.{1,60}` (fails)|(Before))", json.dumps(request["messages"]))
                Proxy.guard = dict(collections.Counter("".join(s) for s in said))
            Proxy.seen.append({k: v for k, v in request.items() if k not in ("messages", "tools")})
        server = http.client.HTTPConnection("127.0.0.1", SERVER, timeout=1800)
        try:
            server.request(self.command, self.path, body or None, {"content-type": "application/json"})
            answer = server.getresponse()
            self.send_response(answer.status)
            self.send_header("content-type", answer.getheader("content-type") or "application/json")
            self.send_header("connection", "close")
            self.end_headers()
            while data := answer.read1(65536):
                self.wfile.write(data)
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass  # opencode was stopped: closing the connection below makes the server stop too
        finally:
            server.close()
            self.close_connection = True

    do_GET = do_POST


def sandbox(folder, *more):
    """Read-only system; folder is the only place to write."""
    return ["bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp", *map(str, more),
            "--bind", str(folder), str(folder), "--unshare-pid", "--die-with-parent"]


def score(task, work):
    """Hidden tests on a copy of work. Returns (passed, total, names of failed tests)."""
    with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
        copy = Path(tmp) / "w"
        shutil.copytree(work, copy, ignore=shutil.ignore_patterns("node_modules", "__pycache__", "target"), symlinks=True)
        if (TASKS / task / "check.py").exists():
            (copy / "check_hidden.py").write_text((TASKS / task / "check.py").read_text() + PER_TEST_LIMIT)
            command = [sys.executable, "-m", "unittest", "-v", "check_hidden"]
            names = re.findall(r"^    def (test_\w+)", (copy / "check_hidden.py").read_text(), re.M)
            good = r"^(test_\w+) .*\.\.\. ok$"
        else:
            shutil.copy(TASKS / task / "check.mjs", copy / "check.mjs")
            command = ["node", "--test", "--test-reporter=tap", "check.mjs"]
            names = re.findall(r"^test\('([^']+)'", (copy / "check.mjs").read_text(), re.M)
            good = r"^ *ok \d+ - (.+)$"
        box = sandbox(tmp) + ["--unshare-net", "--chdir", str(copy)]
        try:
            out = subprocess.run(box + command, capture_output=True, text=True, timeout=90)
            passed = set(re.findall(good, out.stdout + out.stderr, re.M))
        except subprocess.TimeoutExpired:
            passed = set()
    failed = [n for n in names if n not in passed]
    return len(names) - len(failed), len(names), failed


def own_tests(work):
    commands = {"package.json": ["npm", "test"], "Cargo.toml": ["cargo", "test", "--offline"], "Makefile": ["make", "test"]}
    command = next((c for name, c in commands.items() if (work / name).exists()), [sys.executable, "-m", "unittest"])
    try:
        box = sandbox(work) + ["--unshare-net", "--chdir", str(work)]
        return subprocess.run(box + command, capture_output=True, timeout=60).returncode == 0
    except subprocess.TimeoutExpired:
        return False


def selftest(tasks):
    good = True
    for task in tasks:
        with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
            work = Path(tmp) / "r"
            new_repo(task, work)
            before = score(task, work)
            if (TASKS / task / "solution").exists():
                shutil.copytree(TASKS / task / "solution", work, dirs_exist_ok=True)
            if (TASKS / task / "solution.sh").exists():
                shell((TASKS / task / "solution.sh").read_text(), work)
            after = score(task, work)
        ok = before[0] < before[1] and after[0] == after[1]
        good &= ok
        print(f"{'ok ' if ok else 'BAD'} {task:<12} repo {before[0]}/{before[1]}  solution {after[0]}/{after[1]} {after[2] or ''}")
    return good


def summarize(log):
    """What happened in a transcript: steps, tokens, tools, skills, seconds until the first edit of the code."""
    tools, steps, tokens, finish = collections.Counter(), 0, collections.Counter(), None
    start, first_edit, thought, skills = None, None, 0, []
    work = log.parent / log.parent.name.split("-")[2]
    for line in log.read_text().splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        part, when = event.get("part") or {}, event.get("timestamp")
        start = start or when
        if event["type"] == "step_finish":
            steps += 1
            finish = part.get("reason")
            for kind in ("input", "output", "reasoning"):
                tokens[kind] += (part.get("tokens") or {}).get(kind, 0)
        elif event["type"] == "reasoning":
            thought += len(part.get("text", ""))
        elif event["type"] == "tool_use":
            tools[part.get("tool")] += 1
            given = (part.get("state") or {}).get("input") or {}
            if part.get("tool") == "skill":
                skills.append(given.get("id"))
            # tests and scripts in /tmp don't count
            path = work / (given.get("path") or "")
            if (part.get("tool") in ("edit", "write", "patch") and first_edit is None
                    and path.is_relative_to(work) and not path.relative_to(work).parts[0].startswith("test")):
                first_edit = round((when - start) / 1000)
    return {"steps": steps, "finish": finish, "output": tokens["output"], "reasoning": tokens["reasoning"],
            "thought_chars": thought, "first_edit": first_edit, "skills": skills, "tools": dict(tools)}


def run(task, arm, override, limit, number):
    name = f"{time.strftime('%m%d-%H%M%S')}-{task}-{arm}"
    folder = CACHE / "runs" / name
    work, home = folder / task, CACHE / "home"
    for d in ("data", "state", "cache"):
        (home / d).mkdir(parents=True, exist_ok=True)
    new_repo(task, work)
    override = dict(override)
    setup = override.pop("setup", None)
    overlay = folder / "overlay.json"
    overlay.write_text(json.dumps({"provider": {"llama": {"options": {"baseURL": f"http://127.0.0.1:{PROXY}/v1"}}}}))
    Proxy.override, Proxy.seen, Proxy.guard = override, [], {}
    box = sandbox(folder, "--tmpfs", HERE, "--tmpfs", CACHE / "runs")
    box += ["--bind", str(home), str(home), "--chdir", str(work), "--setenv", "OPENCODE_CONFIG", str(overlay)]
    if setup:
        box += ["--ro-bind", str(Path(setup).resolve()), str(ROOT / "opencode")]
    for variable, d in (("XDG_DATA_HOME", "data"), ("XDG_STATE_HOME", "state"), ("XDG_CACHE_HOME", "cache")):
        box += ["--setenv", variable, str(home / d)]
    command = ["opencode", "run", "--standalone", "--auto", "--format", "json", "--thinking", "--title", name,
               (TASKS / task / "prompt.txt").read_text().strip()]
    began = time.time()
    with open(folder / "log.jsonl", "w") as out, open(folder / "err.txt", "w") as err:
        process = subprocess.Popen(box + command, stdin=subprocess.DEVNULL, stdout=out, stderr=err, start_new_session=True)
        try:
            code = process.wait(limit)
        except subprocess.TimeoutExpired:
            code = "timeout"
        except BaseException:
            os.killpg(process.pid, signal.SIGKILL)
            raise
        if code == "timeout":
            os.killpg(process.pid, signal.SIGKILL)
            process.wait()
    seconds = round(time.time() - began)
    passed, total, failed = score(task, work)
    budgets = sorted({str(r.get("reasoning_budget_tokens")) for r in Proxy.seen})
    row = {"run": name, "task": task, "arm": arm, "round": number, "limit": limit, "seconds": seconds, "exit": code, "passed": passed,
           "total": total, "own_tests": own_tests(work), "failed": failed, "budget_sent": budgets, "requests": len(Proxy.seen), "guard": Proxy.guard,
           **summarize(folder / "log.jsonl")}
    with open(RESULTS, "a") as f:
        f.write(json.dumps(row) + "\n")
    print(f"{name:<36} {passed:>2}/{total} {seconds:>4}s exit {code} steps {row['steps']} out {row['output']} "
          f"budget {','.join(budgets)} own tests {'ok' if row['own_tests'] else 'FAIL'} {failed[:4] or ''}", flush=True)


def rescore(tasks):
    """Score the kept folders of earlier runs again, after a hidden test turned out to be wrong."""
    rows = [json.loads(line) for line in RESULTS.read_text().splitlines()]
    for row in rows:
        work = CACHE / "runs" / row["run"] / row["task"]
        if row["task"] in tasks and work.exists():
            before = row["passed"], row["total"]
            row["passed"], row["total"], row["failed"] = score(row["task"], work)
            print(f"{row['run']:<36} {before[0]}/{before[1]} -> {row['passed']}/{row['total']} {row['failed'] or ''}")
    RESULTS.write_text("".join(json.dumps(row) + "\n" for row in rows))


def report():
    rows = [json.loads(line) for line in RESULTS.read_text().splitlines()]
    tasks, arms = sorted({r["task"] for r in rows}), list(dict.fromkeys(r["arm"] for r in rows))
    print("Hidden tests passed per run (* = stopped at the time limit)\n")
    print("| Task | " + " | ".join(arms) + " |")
    print("|---" * (len(arms) + 1) + "|")
    pick = lambda arm, task=None: [r for r in rows if r["arm"] == arm and task in (None, r["task"])]
    for task in tasks:
        cells = [", ".join(f"{r['passed']}/{r['total']}{'*' if r['exit'] == 'timeout' else ''}" for r in pick(a, task)) for a in arms]
        print(f"| {task} | " + " | ".join(cells) + " |")
    lines = {
        "All hidden tests passed": lambda rs: f"{sum(r['passed'] == r['total'] for r in rs)} of {len(rs)}",
        "Share of hidden tests": lambda rs: f"{100 * statistics.mean(r['passed'] / r['total'] for r in rs):.0f}%",
        "Stopped at the time limit": lambda rs: str(sum(r["exit"] == "timeout" for r in rs)),
        "Median time": lambda rs: f"{statistics.median(r['seconds'] for r in rs):.0f} s",
        "Median steps": lambda rs: f"{statistics.median(r['steps'] for r in rs):.0f}",
        "Median output tokens": lambda rs: f"{statistics.median(r['output'] + r['reasoning'] for r in rs):.0f}",
    }
    for label, value in lines.items():
        print(f"| **{label}** | " + " | ".join(value(pick(a)) for a in arms) + " |")


def main():
    names = sorted(p.name for p in TASKS.iterdir())
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("arms", nargs="*", metavar="NAME[=JSON]")
    ap.add_argument("--tasks", default=",".join(names))
    ap.add_argument("--rounds", type=int, default=1)
    ap.add_argument("--limit", type=int, default=1200, help="seconds per run (default 1200)")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--rescore", action="store_true", help="score the kept results of --tasks again (not while a benchmark runs)")
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()
    CACHE.mkdir(parents=True, exist_ok=True)
    tasks = args.tasks.split(",")
    if args.report:
        return report()
    if args.rescore:
        return rescore(tasks)
    if args.selftest:
        sys.exit(not selftest(tasks))
    if not args.arms:
        ap.error("name at least one arm")
    arms = [(a.partition("=")[0], json.loads(a.partition("=")[2] or "{}")) for a in args.arms]
    rows = [json.loads(line) for line in RESULTS.read_text().splitlines()] if RESULTS.exists() else []
    done = {(r["task"], r["arm"], r["round"]) for r in rows}
    threading.Thread(target=http.server.ThreadingHTTPServer(("127.0.0.1", PROXY), Proxy).serve_forever, daemon=True).start()
    for number in range(1, args.rounds + 1):
        for task in tasks:
            # another order every round, so no arm always goes first
            for i in range(len(arms)):
                name, override = arms[(i + number) % len(arms)]
                if (task, name, number) not in done:
                    run(task, name, override, args.limit, number)
    report()


if __name__ == "__main__":
    main()
