#!/usr/bin/env python3
"""Speed benchmark for llama-server configs, launched through the real run-bolt.sh.

    bench/speed.py                   # every config in bench/configs.txt
    bench/speed.py current cache88   # only these configs
    bench/speed.py --quick current   # 1 repetition, shorter prompt (~1 min per config)
    bench/speed.py --report          # table of the latest result for each config
    bench/speed.py --model qwen ...  # run-qwen.sh with bench/configs-qwen.txt, results-qwen.jsonl

Each config starts `run-bolt.sh` on port 8091 (no SearXNG, no MCP tools) with the
config's env knobs and extra flags, so what gets measured is exactly what you run.
The normal server must be stopped first, because both need the GPU.

Measured per config:
  prefill    ~16K-token prompt with a random first line, so the prompt cache never hits
             (similar to jcode's first request with its 18K-token system prompt)
  followup   the same prompt plus ~1.5K new tokens: only the new part is processed, like
             a tool result arriving in an agent loop
  code/prose 500 generated tokens each, thinking off, fixed seed; with the drafter on,
             code is drafted well and prose poorly, so both are shown
  VRAM peak  sampled every 0.5 s during the whole run (not just after load), so a
             config that only fits until the first long prompt shows up as OOM

Results are appended to bench/results.jsonl together with the llama.cpp commit.
"""
import argparse, datetime, json, os, random, shlex, signal, statistics, subprocess, sys, threading, time
import urllib.error, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.join(ROOT, "bench")
PORT = 8091
URL = f"http://127.0.0.1:{PORT}"
CORPUS = os.path.join(ROOT, "llama.cpp", "tools", "server", "README.md")


# --model picks the launcher, its config list and its results file
MODELS = {
    "bolt": ("run-bolt.sh", "configs.txt", "results.jsonl"),
    "qwen": ("run-qwen.sh", "configs-qwen.txt", "results-qwen.jsonl"),
}
LAUNCHER, CONFIGS, RESULTS = MODELS["bolt"]


def load_configs():
    """configs.txt lines: `name  KEY=value ... --flag value ...` (# comments allowed)."""
    configs = {}
    with open(os.path.join(HERE, CONFIGS)) as f:
        for line in f:
            line = line.split("#", 1)[0].strip()
            if not line:
                continue
            name, *rest = shlex.split(line)
            env = dict(t.split("=", 1) for t in rest if "=" in t and t.split("=", 1)[0].isupper())
            args = [t for t in rest if not ("=" in t and t.split("=", 1)[0].isupper())]
            configs[name] = (env, args)
    return configs


def post(path, body, timeout=900):
    req = urllib.request.Request(URL + path, json.dumps(body).encode(), {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=timeout))


def chat(content, max_tokens, seed=7):
    body = {"messages": [{"role": "user", "content": content}], "max_tokens": max_tokens, "seed": seed,
            "chat_template_kwargs": {"enable_thinking": False}}
    return post("/v1/chat/completions", body)["timings"]


def text_of_tokens(text, n):
    """Cut `text` to exactly n tokens of this model, so prompt sizes stay fixed across runs."""
    toks = post("/tokenize", {"content": text})["tokens"]
    if len(toks) < n:
        toks = (toks * (n // len(toks) + 1))
    return post("/detokenize", {"tokens": toks[:n]})["content"]


class VramPeak:
    """Peak GPU memory (MiB) while the config runs, from one streaming nvidia-smi."""
    def __init__(self):
        self.peak = 0
        self.p = subprocess.Popen(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits",
                                   "-lms", "500"], stdout=subprocess.PIPE, text=True)
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for line in self.p.stdout:
            try:
                self.peak = max(self.peak, int(line.split()[0]))
            except (ValueError, IndexError):
                pass

    def stop(self):
        self.p.terminate()
        return self.peak


def gpu_busy():
    out = subprocess.run(["pgrep", "-x", "llama-server"], capture_output=True, text=True).stdout.split()
    return out


def run_config(name, env, args, quick):
    log_path = os.path.join(HERE, "logs", f"{LAUNCHER[4:-3]}-{name}.log")
    os.makedirs(os.path.dirname(log_path), exist_ok=True)
    full_env = {**os.environ, "SEARCH": "0", "BROWSER": "0", "HOST": "127.0.0.1", "PORT": str(PORT), **env}
    vram = VramPeak()
    t0 = time.time()
    with open(log_path, "w") as log:
        p = subprocess.Popen([os.path.join(ROOT, LAUNCHER), "--no-webui", *args], cwd=ROOT, env=full_env,
                             stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    result = {"name": name, "env": env, "args": args, "quick": quick}
    try:
        while True:
            if p.poll() is not None:
                raise RuntimeError("server exited during load")
            try:
                urllib.request.urlopen(URL + "/health", timeout=2)
                break
            except (urllib.error.URLError, ConnectionError, TimeoutError):
                time.sleep(1)
        result["load_s"] = round(time.time() - t0, 1)

        reps = 1 if quick else 2
        n_prefill = 4096 if quick else 16384
        chat("hi", 8)  # warm-up
        base = text_of_tokens(open(CORPUS).read(), n_prefill + 1536)
        head, tail = base[: len(base) * n_prefill // (n_prefill + 1536)], base

        pf, fu = [], []
        for _ in range(reps):
            nonce = f"[run {random.random()}]\n"
            t = chat(nonce + head + "\n\nSummarize in one line.", 4)
            pf.append(t["prompt_per_second"])
            t = chat(nonce + tail + "\n\nSummarize in one line.", 4)  # reuses the cached head
            fu.append(t["prompt_per_second"])
        result["prefill_tps"] = round(statistics.mean(pf))
        result["followup_tps"] = round(statistics.mean(fu))
        result["followup_tokens"] = t["prompt_n"]

        for kind, prompt in [
            ("code", "Write a Python module implementing a thread-safe LRU cache with TTL expiry, "
                     "with type hints, docstrings and pytest tests."),
            ("prose", "Write a 500-word short story about a lighthouse keeper who finds a message in a bottle."),
        ]:
            ts = [chat(prompt, 500) for _ in range(reps)]
            result[f"{kind}_tps"] = round(statistics.mean(t["predicted_per_second"] for t in ts), 1)
            drafted = sum(t.get("draft_n", 0) for t in ts)
            result[f"{kind}_accept"] = round(sum(t.get("draft_n_accepted", 0) for t in ts) / drafted, 2) if drafted else None
        result["status"] = "ok"
    except Exception as e:  # OOM shows up as a 500 or as the server exiting
        log_text = open(log_path, errors="replace").read()
        result["status"] = "OOM" if "out of memory" in log_text else f"error: {e}"
    finally:
        result["vram_peak_mib"] = vram.stop()
        # Stop run-bolt.sh only; its trap forwards one TERM to llama-server (signalling
        # both made the server see a "second interrupt" and sometimes hang holding VRAM).
        p.send_signal(signal.SIGTERM)
        try:
            p.wait(60)
        except subprocess.TimeoutExpired:
            p.kill()
        subprocess.run(["pkill", "-9", "-f", f"llama-server .*--port {PORT}"])  # leftovers only
        time.sleep(2)  # let the driver release VRAM before the next config
    return result


def fmt(v, suffix=""):
    return "–" if v is None else f"{v}{suffix}"


def report(rows):
    print("| Config | Prefill t/s | Follow-up t/s | Code t/s (accept) | Prose t/s (accept) | VRAM peak | Status |")
    print("|---|---|---|---|---|---|---|")
    for r in rows:
        print(f"| {r['name']} | {fmt(r.get('prefill_tps'))} | {fmt(r.get('followup_tps'))} | "
              f"{fmt(r.get('code_tps'))} ({fmt(r.get('code_accept'))}) | "
              f"{fmt(r.get('prose_tps'))} ({fmt(r.get('prose_accept'))}) | "
              f"{fmt(r.get('vram_peak_mib'), ' MiB')} | {r['status']}{' (quick)' if r.get('quick') else ''} |")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("configs", nargs="*", help="config names from bench/configs.txt (default: all)")
    ap.add_argument("--quick", action="store_true", help="1 repetition and a 4K prompt")
    ap.add_argument("--report", action="store_true", help="show the latest saved result per config and exit")
    ap.add_argument("--model", choices=MODELS, default="bolt", help="launcher/configs/results set (default: bolt)")
    a = ap.parse_args()
    global LAUNCHER, CONFIGS, RESULTS
    LAUNCHER, CONFIGS, RESULTS = MODELS[a.model]
    results_path = os.path.join(HERE, RESULTS)

    if a.report:
        latest = {}
        if os.path.exists(results_path):
            for line in open(results_path):
                r = json.loads(line)
                latest[r["name"]] = r
        report([latest[n] for n in (a.configs or latest)])
        return

    configs = load_configs()
    unknown = [n for n in a.configs if n not in configs]
    if unknown:
        sys.exit(f"unknown config(s): {', '.join(unknown)}; see bench/{CONFIGS}")
    if gpu_busy():
        sys.exit("llama-server is already running (it needs the GPU). Stop it first: pkill -x llama-server")

    commit = subprocess.run(["git", "-C", os.path.join(ROOT, "llama.cpp"), "rev-parse", "--short", "HEAD"],
                            capture_output=True, text=True).stdout.strip()
    rows = []
    for name in a.configs or configs:
        env, args = configs[name]
        print(f"== {name}: {' '.join(f'{k}={v}' for k, v in env.items())} {' '.join(args)}", flush=True)
        r = run_config(name, env, args, a.quick)
        r.update(time=datetime.datetime.now().isoformat(timespec="seconds"), llama_cpp=commit)
        with open(results_path, "a") as f:
            f.write(json.dumps(r) + "\n")
        report([r])
        rows.append(r)
    print()
    report(rows)


if __name__ == "__main__":
    main()
