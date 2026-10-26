from dataclasses import dataclass


@dataclass
class Order:
    weight_kg: float
    zone: str
    express: bool = False
