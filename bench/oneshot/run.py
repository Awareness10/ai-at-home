#!/usr/bin/env python3
"""One-shot prompt benchmark: ask the running server for a small 3D world in one HTML file.

    bench/oneshot/run.py <label>        # e.g. inkling-48k-drafter; server from URL (default :8080)
    tail -f bench/oneshot/out/<label>.live.txt          # watch thinking + answer while it streams
    mcp/web/.venv/bin/python bench/oneshot/check.py bench/oneshot/out/<label>.html   # load it headless: errors, fps

Writes out/<label>.html (the page), out/<label>.live.txt and out/<label>.raw.json, and appends speed,
token counts and length to results.jsonl. Same prompt, seed and effort every time, so runs compare.
"""
import json, re, sys, time, urllib.request, os

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
URL = os.environ.get("URL", "http://127.0.0.1:8080")
PROMPT = """Create a small 3D simulated world as a single self-contained HTML file.

Requirements:
- Use three.js loaded from https://cdn.jsdelivr.net/npm/three@0.160.0/build/three.module.js via an import map (ES modules), plus OrbitControls from https://cdn.jsdelivr.net/npm/three@0.160.0/examples/jsm/controls/OrbitControls.js. No other dependencies.
- Procedural terrain (hills via a noise function you write yourself) with a water plane at sea level.
- A day/night cycle: the sun moves across the sky, light colour and intensity change, the sky colour changes, and stars appear at night.
- At least 30 trees placed on land (not in water), and a few rocks.
- At least 8 animals that wander around the terrain on their own, staying on land and following the terrain height, avoiding each other.
- Shadows enabled.
- Orbit camera controls, and a small HUD showing the time of day and the number of animals.
- It must run at a smooth frame rate in a normal browser.

Reply with only the complete HTML file in one ```html code block."""

if len(sys.argv) != 2:
    sys.exit(__doc__)
label = sys.argv[1]
os.makedirs(OUT, exist_ok=True)
body = {"model": os.environ.get("MODEL", "inkling-2-mini"), "messages": [{"role": "user", "content": PROMPT}], "max_tokens": 24000, "seed": 42,
        "reasoning_effort": "medium", "stream": True, "stream_options": {"include_usage": True}}
t0 = time.time()
req = urllib.request.Request(URL + "/v1/chat/completions", json.dumps(body).encode(),
                             {"Content-Type": "application/json"})
live = open(os.path.join(OUT, f"{label}.live.txt"), "w", buffering=1)
live.write(f"##### {label} #####\n")
parts = {"reasoning_content": [], "content": []}
labels = {"reasoning_content": "\n===== THINKING =====\n", "content": "\n\n===== ANSWER =====\n"}
tm, usage, finish, mode, first_tok = {}, {}, None, None, None
for raw in urllib.request.urlopen(req, timeout=3600):
    line = raw.decode().strip()
    if not line.startswith("data: ") or line == "data: [DONE]":
        continue
    ev = json.loads(line[6:])
    tm = ev.get("timings") or tm
    usage = ev.get("usage") or usage
    for ch in ev.get("choices", []):
        finish = ch.get("finish_reason") or finish
        delta = ch.get("delta", {})
        for key in ("reasoning_content", "content"):
            if delta.get(key):
                first_tok = first_tok or time.time()
                if mode != key:
                    live.write(labels[key]); mode = key
                parts[key].append(delta[key]); live.write(delta[key])
live.write("\n\n===== DONE =====\n"); live.close()
wall = time.time() - t0

content, reasoning = "".join(parts["content"]), "".join(parts["reasoning_content"])
blocks = re.findall(r"```html\s*\n(.*?)```", content, re.S)
html = max(blocks, key=len) if blocks else (content if "<html" in content.lower() else "")
open(os.path.join(OUT, f"{label}.html"), "w").write(html)
open(os.path.join(OUT, f"{label}.raw.json"), "w").write(json.dumps(
    {"content": content, "reasoning_content": reasoning, "timings": tm, "usage": usage, "finish": finish}))
stats = {"label": label, "time": time.strftime("%Y-%m-%dT%H:%M:%S"), "wall_s": round(wall, 1), "finish": finish,
         "completion_tokens": usage.get("completion_tokens"), "reasoning_chars": len(reasoning),
         "html_chars": len(html), "html_lines": html.count("\n"),
         "gen_tps": round(tm.get("predicted_per_second", 0), 1),
         "draft_accept": round(tm["draft_n_accepted"] / tm["draft_n"], 2) if tm.get("draft_n") else None}
open(os.path.join(HERE, "results.jsonl"), "a").write(json.dumps(stats) + "\n")
print(json.dumps(stats))
