def line_total(item):
    return item["price"] * item["quantity"]


def total(items):
    return sum(line_total(item) for item in items)
