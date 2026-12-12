"""Amounts of money."""


def format(amount):
    return f"{amount:,.2f}"


def percent(amount, rate):
    return amount * float(rate) / 100
