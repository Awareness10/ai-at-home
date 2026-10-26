import math

from .config import FREE_KG


def billable_kg(weight_kg: float) -> int:
    """Whole kilograms charged on top of the base price (rounded up)."""
    return max(0, math.ceil(weight_kg) - FREE_KG)
