import csv
import io

from . import money


def as_text(invoice):
    rows = [f"{line.quantity:>4} x {line.product.name:<20}{money.format(line.product.price_cents):>10}"
            f"{money.format(line.gross_cents):>12}" for line in invoice.lines]
    rows.append("-" * 49)
    for label, amount in [("Net", invoice.net_cents), ("Discount", -invoice.discount_cents), ("Tax", invoice.tax_cents),
                          ("Shipping", invoice.shipping_cents), ("Total", invoice.gross_cents)]:
        if amount or label in ("Net", "Total"):
            rows.append(f"{label:<37}{money.format(amount):>12}")
    return "\n".join(rows)


def as_csv(invoice):
    """Amounts without thousands separators, for spreadsheets."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["sku", "quantity", "net", "discount", "tax", "gross"])
    for line in invoice.lines:
        amounts = [money.plain(a) for a in (line.net_cents, line.discount_cents, line.tax_cents, line.gross_cents)]
        writer.writerow([line.product.sku, line.quantity, *amounts])
    return out.getvalue()


def price_list(products):
    """Prices with tax, cheapest first."""
    rows = []
    for p in sorted(products.values(), key=lambda p: (p.price_cents, p.sku)):
        rows.append(f"{p.sku}: {money.format(p.price_cents + money.percent(p.price_cents, p.tax_rate))}")
    return rows
