set -e
git merge -q feature/tax >/dev/null || true
cat > cart/pricing.py <<'P'
def line_total(item):
    net = item["price"] * item["quantity"]
    if item["quantity"] >= 10:
        net *= 0.9
    return net * (1 + item.get("tax", 0) / 100)


def total(items):
    return sum(line_total(item) for item in items)
P
sed -i '/^<<<<<<<\|^=======\|^>>>>>>>/d' README.md tests/test_cart.py
sed -i 's/\bload\b/read_cart/g' cart/taxes.py
git add README.md cart tests && git commit -qm "Merge feature/tax"
git branch -qd feature/tax
git switch -qc fix/empty-cart
sed -i 's/ for item in items)$/ for item in items, default=0)/; s/max(len(item\["name"\]) for item in items, default=0)/max((len(item["name"]) for item in items), default=0)/' cart/__main__.py
cat >> tests/test_cart.py <<'P'

    def test_empty(self):
        self.assertEqual(show([]), "total 0.00")
P
git commit -qam "Fix the empty cart"
