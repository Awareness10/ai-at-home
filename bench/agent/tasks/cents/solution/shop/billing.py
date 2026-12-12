"""Turns a cart into an invoice."""
from . import discounts, money
from .models import Invoice, Line

SHIPPING_CENTS = 495
FREE_SHIPPING_FROM_CENTS = 5000


def shipping(goods_cents):
    """goods_cents: what the customer pays for the lines, with tax."""
    if goods_cents <= 0 or goods_cents >= FREE_SHIPPING_FROM_CENTS:
        return 0
    return SHIPPING_CENTS


def make_invoice(cart, products):
    """cart: {"items": [{"sku", "quantity"}], "voucher": code or None}. The voucher counts for the first line."""
    lines = []
    for item in cart["items"]:
        product = products[item["sku"]]
        line = Line(product, item["quantity"])
        line.net_cents = product.price_cents * line.quantity
        code = None if lines else cart.get("voucher")
        line.discount_cents = discounts.best(line.net_cents, line.quantity, code)
        line.tax_cents = money.percent(line.net_cents - line.discount_cents, product.tax_rate)
        lines.append(line)
    invoice = Invoice(lines)
    invoice.shipping_cents = shipping(invoice.gross_cents)
    return invoice
