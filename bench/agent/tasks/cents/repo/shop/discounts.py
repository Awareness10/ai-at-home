"""Quantity discounts and voucher codes. The best one counts, they don't add up."""
from . import money

QUANTITY = [(100, "12.5"), (50, "7.5"), (10, "5")]
VOUCHERS = {"WELCOME": ("percent", "10"), "FIVER": ("amount", 5.0)}


def quantity_discount(net, quantity):
    for minimum, rate in QUANTITY:
        if quantity >= minimum:
            return money.percent(net, rate)
    return 0.0


def voucher_discount(net, code):
    """A fixed amount never makes a line cheaper than free."""
    if not code:
        return 0.0
    kind, value = VOUCHERS[code]
    if kind == "percent":
        return money.percent(net, value)
    return min(value, net)


def best(net, quantity, code=None):
    return max(quantity_discount(net, quantity), voucher_discount(net, code))
