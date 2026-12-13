"""Amounts of money, as whole cents."""
import re
from decimal import ROUND_HALF_UP, Context, Decimal

EXACT = Context(prec=60, rounding=ROUND_HALF_UP)


def parse(text):
    match = re.fullmatch(r"(-?)([0-9]+)(?:\.([0-9]{1,2}))?", text)
    if not match:
        raise ValueError(f"not an amount: {text!r}")
    sign, whole, cents = match.groups()
    value = int(whole) * 100 + int((cents or "0").ljust(2, "0"))
    return -value if sign else value


def plain(cents):
    """Without thousands separators."""
    return format(cents).replace(",", "")


def format(cents):
    whole, rest = divmod(abs(cents), 100)
    return f"{'-' if cents < 0 else ''}{whole:,}.{rest:02}"


def percent(cents, rate):
    exact = EXACT.divide(EXACT.multiply(Decimal(cents), Decimal(str(rate))), Decimal(100))
    return int(exact.quantize(Decimal(1), context=EXACT))
