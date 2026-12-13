import sys

from cart.pricing import line_total, total
from cart.store import load


def show(items):
    width = max(len(item["name"]) for item in items)
    lines = [f"{item['name']:<{width}} {line_total(item):.2f}" for item in items]
    return "\n".join(lines + [f"total {total(items):.2f}"])


if __name__ == "__main__":
    print(show(load(sys.argv[1])))
