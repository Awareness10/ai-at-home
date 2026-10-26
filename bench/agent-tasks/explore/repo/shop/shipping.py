from .config import (EXPRESS_MULTIPLIER_PERCENT, HEAVY_SURCHARGE_CENTS, HEAVY_THRESHOLD_KG,
                     PER_KG_CENTS, ZONE_BASE_CENTS)
from .weights import billable_kg


def _surcharges(weight_kg: float) -> int:
    return HEAVY_SURCHARGE_CENTS if weight_kg > HEAVY_THRESHOLD_KG else 0


def shipping_cost(weight_kg: float, zone: str, express: bool = False) -> int:
    """Shipping cost in cents. Express applies to the base and weight parts, not to surcharges."""
    cost = ZONE_BASE_CENTS[zone] + billable_kg(weight_kg) * PER_KG_CENTS[zone]
    if express:
        cost = cost * EXPRESS_MULTIPLIER_PERCENT // 100
    return cost + _surcharges(weight_kg)
