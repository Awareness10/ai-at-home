import json

from .models import Product


def load_products(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    products = [Product(p["sku"], p["name"], p["price"], p.get("tax_rate", "25")) for p in data]
    return {p.sku: p for p in products}


def save_products(path, products):
    data = [{"sku": p.sku, "name": p.name, "price": p.price, "tax_rate": p.tax_rate} for p in products.values()]
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def load_cart(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)
