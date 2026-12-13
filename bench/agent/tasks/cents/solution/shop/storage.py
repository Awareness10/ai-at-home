import json

from . import money
from .models import Product


def load_products(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f, parse_float=str)  # the digits as written, not the nearest float
    if isinstance(data, list):  # version 1
        data = [{**p, "price_cents": money.parse(str(p["price"]))} for p in data]
    else:
        data = data["products"]
    products = [Product(p["sku"], p["name"], p["price_cents"], p.get("tax_rate", "25")) for p in data]
    return {p.sku: p for p in products}


def save_products(path, products):
    data = [{"sku": p.sku, "name": p.name, "price_cents": p.price_cents, "tax_rate": p.tax_rate}
            for p in products.values()]
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"version": 2, "products": data}, f, indent=2, ensure_ascii=False)


def load_cart(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)
