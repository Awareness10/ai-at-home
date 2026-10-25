#!/usr/bin/env python3
"""Stdio MCP proxy that only exposes an allowlist of tools from a child MCP server.

Usage: mcp-filter.py --allow tool1,tool2,... [--strip-prefix P] [--describe tool=text]... -- <child command> [args...]

--strip-prefix removes P from exposed tool names (and adds it back on calls), so a server
named "browser" shows browser_navigate instead of browser_browser_navigate.
--describe prepends text to one tool's description (usage guidance for the model).

Tools not on the allowlist are hidden from tools/list and refused in tools/call,
so risky tools (e.g. Playwright's browser_run_code_unsafe) can't be reached even
if the model asks for them by name.
"""
import json
import subprocess
import sys
import threading


def main() -> int:
    argv = sys.argv[1:]
    if "--allow" not in argv or "--" not in argv:
        print(__doc__, file=sys.stderr)
        return 2
    sep = argv.index("--")
    opts, child_cmd = argv[:sep], argv[sep + 1:]
    allow = set(opts[opts.index("--allow") + 1].split(","))
    prefix = opts[opts.index("--strip-prefix") + 1] if "--strip-prefix" in opts else ""
    notes = {}
    for i, o in enumerate(opts):
        if o == "--describe":
            name, _, text = opts[i + 1].partition("=")
            notes[name] = text

    def exposed(name: str) -> str:
        return name[len(prefix):] if prefix and name.startswith(prefix) else name

    child = subprocess.Popen(child_cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             text=True, bufsize=1)
    out_lock = threading.Lock()
    list_ids = set()  # ids of pending tools/list requests

    def emit(msg: dict) -> None:
        with out_lock:
            sys.stdout.write(json.dumps(msg) + "\n")
            sys.stdout.flush()

    def pump_child() -> None:
        for line in child.stdout:
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                continue
            if msg.get("id") in list_ids and "result" in msg:
                list_ids.discard(msg["id"])
                tools = msg["result"].get("tools", [])
                kept = []
                for t in tools:
                    if t.get("name") not in allow:
                        continue
                    if t["name"] in notes:
                        t["description"] = notes[t["name"]] + "\n" + t.get("description", "")
                    t["name"] = exposed(t["name"])
                    kept.append(t)
                msg["result"]["tools"] = kept
            emit(msg)
        # child exited: end our stdout so the client notices
        sys.stdout.close()

    threading.Thread(target=pump_child, daemon=True).start()

    for line in sys.stdin:
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        method = msg.get("method")
        if method == "tools/list" and "id" in msg:
            list_ids.add(msg["id"])
        elif method == "tools/call":
            name = (msg.get("params") or {}).get("name")
            if prefix and name and prefix + name in allow:
                name = prefix + name
                msg["params"]["name"] = name
            if name not in allow:
                if "id" in msg:
                    emit({"jsonrpc": "2.0", "id": msg["id"],
                          "error": {"code": -32601, "message": f"tool '{name}' is not allowed"}})
                continue
        try:
            child.stdin.write(json.dumps(msg) + "\n")
            child.stdin.flush()
        except BrokenPipeError:
            break

    child.terminate()
    return 0


if __name__ == "__main__":
    sys.exit(main())
