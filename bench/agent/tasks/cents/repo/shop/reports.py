import csv
import io

from . import money


def as_text(invoice):
    rows = [f"{line.quantity:>4} x {line.product.name:<20}{money.format(line.product.price):>10}"
            f"{money.format(line.gross):>12}" for line in invoice.lines]
    rows.append("-" * 49)
    for label, amount in [("Net", invoice.net), ("Discount", -invoice.discount), ("Tax", invoice.tax),
                          ("Shipping", invoice.shipping), ("Total", invoice.gross)]:
        if amount or label in ("Net", "Total"):
            rows.append(f"{label:<37}{money.format(amount):>12}")
    return "\n".join(rows)


def as_csv(invoice):
    """Amounts without thousands separators, for spreadsheets."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["sku", "quantity", "net", "discount", "tax", "gross"])
    for line in invoice.lines:
        amounts = [f"{a:.2f}" for a in (line.net, line.discount, line.tax, line.gross)]
        writer.writerow([line.product.sku, line.quantity, *amounts])
    return out.getvalue()


def price_list(products):
    """Prices with tax, cheapest first."""
    rows = []
    for p in sorted(products.values(), key=lambda p: (p.price, p.sku)):
        rows.append(f"{p.sku}: {money.format(p.price + money.percent(p.price, p.tax_rate))}")
    return rows
