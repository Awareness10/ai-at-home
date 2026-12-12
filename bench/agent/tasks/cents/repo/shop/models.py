from dataclasses import dataclass


@dataclass(frozen=True)
class Product:
    sku: str
    name: str
    price: float
    tax_rate: str = "25"


@dataclass
class Line:
    product: Product
    quantity: int
    net: float = 0.0
    discount: float = 0.0
    tax: float = 0.0

    @property
    def gross(self):
        return self.net - self.discount + self.tax


@dataclass
class Invoice:
    lines: list
    shipping: float = 0.0

    @property
    def net(self):
        return sum(line.net for line in self.lines)

    @property
    def discount(self):
        return sum(line.discount for line in self.lines)

    @property
    def tax(self):
        return sum(line.tax for line in self.lines)

    @property
    def gross(self):
        return sum(line.gross for line in self.lines) + self.shipping
