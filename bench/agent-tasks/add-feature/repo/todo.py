"""Tiny todo list stored in todo.json next to the current directory."""
import argparse
import json
import os
import sys

DB = os.environ.get("TODO_DB", "todo.json")


def load():
    if not os.path.exists(DB):
        return []
    with open(DB) as f:
        return json.load(f)


def save(items):
    with open(DB, "w") as f:
        json.dump(items, f, indent=2)


def cmd_add(args):
    items = load()
    next_id = max((i["id"] for i in items), default=0) + 1
    items.append({"id": next_id, "text": args.text, "done": False})
    save(items)
    print(f"added {next_id}")


def cmd_list(args):
    for item in load():
        mark = "x" if item["done"] else " "
        print(f"[{mark}] {item['id']}: {item['text']}")


def main(argv=None):
    p = argparse.ArgumentParser(prog="todo")
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add")
    a.add_argument("text")
    a.set_defaults(func=cmd_add)
    l = sub.add_parser("list")
    l.set_defaults(func=cmd_list)
    args = p.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    sys.exit(main())
