"""Quantity discounts and voucher codes. The best one counts, they don't add up."""
from . import money

QUANTITY = [(100, "12.5"), (50, "7.5"), (10, "5")]
VOUCHERS = {"WELCOME": ("percent", "10"), "FIVER": ("amount", 500)}


def quantity_discount(net_cents, quantity):
    for minimum, rate in QUANTITY:
        if quantity >= minimum:
            return money.percent(net_cents, rate)
    return 0


def voucher_discount(net_cents, code):
    """A fixed amount never makes a line cheaper than free."""
    if not code:
        return 0
    kind, value = VOUCHERS[code]
    if kind == "percent":
        return money.percent(net_cents, value)
    return min(value, net_cents)


def best(net_cents, quantity, code=None):
    return max(quantity_discount(net_cents, quantity), voucher_discount(net_cents, code))
