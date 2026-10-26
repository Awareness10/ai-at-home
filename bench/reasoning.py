#!/usr/bin/env python3
"""Does thinking pay off? Asks problems with known answers in each reasoning mode.

Runs against an already running server (default: the normal one on :8080).

    bench/reasoning.py                    # all modes: on, medium, off
    bench/reasoning.py off medium -r 3    # chosen modes, 3 seeds each
    bench/reasoning.py --url http://127.0.0.1:8091

Each problem ends with "ANSWER: <number>", so grading is exact. The set mixes easy
arithmetic, counting, code tracing and a few trap questions (letter counting, mutable
default args) where skipping the thinking step tends to fail.
"""
import argparse, json, re, time, urllib.request

# (question, answer). Answers were checked with Python.
PROBLEMS = [
    ("What is the sum of all positive divisors of 360?", 1170),
    ("How many trailing zeros does 125! have?", 31),
    ("In how many ways can a 2x10 board be tiled with 1x2 dominoes?", 89),
    ("How many integers from 1 to 1000 are divisible by none of 2, 3 and 5?", 266),
    ("How many 4-digit numbers have digits that sum to 9?", 165),
    ("What is the remainder when 2^100 is divided by 7?", 2),
    ("How many times does the letter r appear in the phrase 'strawberry raspberry'?", 6),
    ("Python: def f(a, l=[]):\n    l.append(a)\n    return l\nf(1); f(2)\nWhat does print(len(f(3))) output?", 3),
    ("How many squares of any size are there on an 8x8 chessboard?", 204),
    ("How many positive integers less than 10000 have a digit sum of exactly 10?", 282),
    ("What is the smallest positive integer n such that n! ends in at least 1000 zeros?", 4005),
    ("How many integers from 1 to 1,000,000 are perfect squares or perfect cubes (or both)?", 1090),
]

# Chat-template switches of Nemotron 3.5 Bolt (see templates/nemotron-bolt.jinja).
MODES = {
    "on": {"enable_thinking": True},
    "medium": {"enable_thinking": True, "medium_effort": True},
    "off": {"enable_thinking": False},
}


def ask(url, question, kwargs, seed):
    body = {
        "messages": [{"role": "user", "content": question + "\n\nEnd your reply with a line 'ANSWER: <number>'."}],
        "max_tokens": 12000, "seed": seed, "chat_template_kwargs": kwargs,
    }
    req = urllib.request.Request(url + "/v1/chat/completions", json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    r = json.load(urllib.request.urlopen(req, timeout=900))
    text = r["choices"][0]["message"].get("content") or ""
    found = re.findall(r"ANSWER:\s*\**\s*(-?[\d,]+)", text)
    return (int(found[-1].replace(",", "")) if found else None), r["usage"]["completion_tokens"]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("modes", nargs="*", default=list(MODES), choices=list(MODES))
    ap.add_argument("--url", default="http://127.0.0.1:8080")
    ap.add_argument("-r", "--repeat", type=int, default=1, help="seeds per problem (default 1)")
    a = ap.parse_args()

    rows = []
    for mode in a.modes:
        ok = tokens = 0
        t0 = time.time()
        for seed in range(1, a.repeat + 1):
            for q, want in PROBLEMS:
                got, n = ask(a.url, q, MODES[mode], seed)
                ok += got == want
                tokens += n
                mark = "ok " if got == want else "BAD"
                print(f"  {mode:6} {mark} want={want:<5} got={got!s:<5} {n:5} tok  {q.splitlines()[0][:60]}", flush=True)
        total = len(PROBLEMS) * a.repeat
        rows.append((mode, ok, total, tokens, time.time() - t0))

    print("\n| Mode | Correct | Output tokens | Time |\n|---|---|---|---|")
    for mode, ok, total, tokens, secs in rows:
        print(f"| {mode} | {ok}/{total} | {tokens:,} | {secs:.0f} s |")


if __name__ == "__main__":
    main()
