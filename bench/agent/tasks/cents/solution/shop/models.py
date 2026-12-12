from dataclasses import dataclass


@dataclass(frozen=True)
class Product:
    sku: str
    name: str
    price_cents: int
    tax_rate: str = "25"


@dataclass
class Line:
    product: Product
    quantity: int
    net_cents: int = 0
    discount_cents: int = 0
    tax_cents: int = 0

    @property
    def gross_cents(self):
        return self.net_cents - self.discount_cents + self.tax_cents


@dataclass
class Invoice:
    lines: list
    shipping_cents: int = 0

    @property
    def net_cents(self):
        return sum(line.net_cents for line in self.lines)

    @property
    def discount_cents(self):
        return sum(line.discount_cents for line in self.lines)

    @property
    def tax_cents(self):
        return sum(line.tax_cents for line in self.lines)

    @property
    def gross_cents(self):
        return sum(line.gross_cents for line in self.lines) + self.shipping_cents
