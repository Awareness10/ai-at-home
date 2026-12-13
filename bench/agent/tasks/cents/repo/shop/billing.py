"""Turns a cart into an invoice."""
from . import discounts, money
from .models import Invoice, Line

SHIPPING = 4.95
FREE_SHIPPING_FROM = 50.0


def shipping(goods):
    """goods: what the customer pays for the lines, with tax."""
    if goods <= 0 or goods >= FREE_SHIPPING_FROM:
        return 0.0
    return SHIPPING


def make_invoice(cart, products):
    """cart: {"items": [{"sku", "quantity"}], "voucher": code or None}. The voucher counts for the first line."""
    lines = []
    for item in cart["items"]:
        product = products[item["sku"]]
        line = Line(product, item["quantity"])
        line.net = product.price * line.quantity
        code = None if lines else cart.get("voucher")
        line.discount = discounts.best(line.net, line.quantity, code)
        line.tax = money.percent(line.net - line.discount, product.tax_rate)
        lines.append(line)
    invoice = Invoice(lines)
    invoice.shipping = shipping(invoice.gross)
    return invoice
