#!/usr/bin/env python3
"""Long-context check against the running server: prefill time, generation speed deep into the context, and
whether the model still finds a fact buried in it.

    bench/longctx.py                    # 16K, 32K, 64K, 96K, 120K prompt tokens (server from URL, default :8080)
    bench/longctx.py 32768 200000       # these sizes

The prompt is real source code (llama.cpp's src/ and common/, like an agent that has read many files), with one
line planted at 30% depth: a made-up constant the model must report. Each size uses a fresh random nonce, so
nothing comes from the prompt cache. Effort `low`, 400 tokens max. Prints one row per size:
prompt tokens, prefill seconds and t/s, generation t/s, draft acceptance, and whether the answer has the value.
"""
import glob, json, os, random, sys, urllib.error, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
URL = os.environ.get("URL", "http://127.0.0.1:8080")


def post(path, body, timeout=1800):
    req = urllib.request.Request(URL + path, json.dumps(body).encode(), {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=timeout))


def corpus():
    files = sorted(glob.glob(os.path.join(ROOT, "llama.cpp", "src", "*.cpp")) +
                   glob.glob(os.path.join(ROOT, "llama.cpp", "common", "*.cpp")))
    return "".join(f"\n// ===== FILE {os.path.relpath(f, ROOT)} =====\n" + open(f, errors="replace").read() for f in files)


def main():
    sizes = [int(a) for a in sys.argv[1:]] or [16384, 32768, 65536, 98304, 122880]
    toks = post("/tokenize", {"content": corpus()})["tokens"]
    if not toks:
        sys.exit("no corpus: llama.cpp/src and llama.cpp/common not found")
    print(f"corpus: {len(toks)} tokens")
    print("| prompt tokens | prefill s | prefill t/s | gen t/s | accept | found |")
    print("|---|---|---|---|---|---|")
    for n in sizes:
        rng = random.Random(n)
        value = f"{rng.randrange(16**8):08x}"
        needle = f"\n// NOTE: the deploy key constant is KEYSTONE_{value}; never change it.\n"
        body_toks = (toks * (n // len(toks) + 1))[:n]
        cut = int(n * 0.3)
        head = post("/detokenize", {"tokens": body_toks[:cut]})["content"]
        tail = post("/detokenize", {"tokens": body_toks[cut:]})["content"]
        prompt = (f"[session {random.random()}]\nHere is part of a code base.\n" + head + needle + tail +
                  "\n\nQuestion: what is the full name of the deploy key constant mentioned in a NOTE comment? "
                  "Answer with the constant, then summarize in two sentences what the code base does.")
        try:
            d = post("/v1/chat/completions", {"messages": [{"role": "user", "content": prompt}], "max_tokens": 400,
                                              "reasoning_effort": "low", "seed": 1})
        except urllib.error.HTTPError as e:   # e.g. a prompt longer than the server's context
            d = {"error": e.read().decode(errors="replace")[:300]}
        if "error" in d or "timings" not in d:
            print(f"| {n} | error: {d.get('error', d)} |", flush=True)
            continue
        t = d["timings"]
        text = d["choices"][0]["message"].get("content") or ""   # the answer, not the thinking
        acc = f"{t['draft_n_accepted'] / t['draft_n']:.2f}" if t.get("draft_n") else "–"
        print(f"| {t['prompt_n']} | {t['prompt_ms'] / 1000:.1f} | {t['prompt_per_second']:.0f} | "
              f"{t['predicted_per_second']:.1f} | {acc} | {'yes' if value in text else 'NO'} |", flush=True)


if __name__ == "__main__":
    main()
