# The repo before the model gets it: main and feature/tax changed the same lines, and main renamed a function
# that feature/tax uses in a new file.
set -e
git switch -qc feature/tax
python3 - <<'P'
from pathlib import Path
p = Path("cart/pricing.py"); p.write_text(p.read_text().replace(
    '    return item["price"] * item["quantity"]', '    net = item["price"] * item["quantity"]\n    return net * (1 + item.get("tax", 0) / 100)'))
p = Path("README.md"); p.write_text(p.read_text() + "- `tax` (percent, optional) is added to what the customer pays for the line.\n")
p = Path("tests/test_cart.py"); p.write_text(p.read_text() + '''
    def test_tax(self):
        self.assertAlmostEqual(total([PENS | {"tax": 25}]), 3.75)
''')
P
git commit -qam "Add tax per item"
cat > cart/taxes.py <<'P'
"""`python -m cart.taxes FILE` prints how much of the total is tax."""
import sys

from cart.pricing import line_total
from cart.store import load


def tax_part(items):
    return sum(line_total(item) - line_total(item | {"tax": 0}) for item in items)


if __name__ == "__main__":
    print(f"{tax_part(load(sys.argv[1])):.2f}")
P
echo '
`python -m cart.taxes FILE` prints how much of the total is tax.' >> README.md
git add -A && git commit -qm "Add a tax report"
git switch -q main
python3 - <<'P'
from pathlib import Path
p = Path("cart/pricing.py"); p.write_text(p.read_text().replace(
    '    return item["price"] * item["quantity"]', '    full = item["price"] * item["quantity"]\n    return full * 0.9 if item["quantity"] >= 10 else full'))
p = Path("README.md"); p.write_text(p.read_text() + "- 10 or more of an item: 10% off that line.\n")
p = Path("tests/test_cart.py"); p.write_text(p.read_text() + '''
    def test_discount(self):
        self.assertAlmostEqual(total([PENS | {"quantity": 10}]), 13.5)
''')
P
git commit -qam "Give 10% off for 10 or more"
sed -i 's/\bload\b(/read_cart(/; s/import load$/import read_cart/' cart/store.py cart/__main__.py
sed -i 's/json.read_cart(/json.load(/' cart/store.py
git commit -qam "Rename load to read_cart"
echo "- call the printer people" > todo.txt
