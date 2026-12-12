import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from shop import billing, discounts, money, reports, storage
from shop.models import Product


def invoice(products, *items, voucher=None):
    return billing.make_invoice({"items": [{"sku": s, "quantity": q} for s, q in items], "voucher": voucher}, products)


def shop(*products):
    return {p.sku: p for p in products}


def cli(*args):
    return subprocess.run([sys.executable, "-m", "shop", "data/products.json", "data/cart.json", *args], capture_output=True, text=True, check=True).stdout


class Check(unittest.TestCase):
    def load(self, data):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "p.json"
            path.write_text(data if isinstance(data, str) else json.dumps(data))
            return storage.load_products(str(path))

    def test_parse(self):
        for text, cents in {"12.5": 1250, "12.50": 1250, "12": 1200, "-3.05": -305, "0.07": 7, "-0.05": -5, "90071992547409.93": 9007199254740993}.items():
            self.assertEqual(money.parse(text), cents)
            self.assertIs(type(money.parse(text)), int)

    def test_parse_rejects(self):
        for text in ["", "abc", "1.234", "1e3", "nan", "1,50", "--1", ".", "inf"]:
            with self.assertRaises(ValueError, msg=text):
                money.parse(text)

    def test_format(self):
        for cents, text in {123450: "1,234.50", -5: "-0.05", 0: "0.00", 7: "0.07", -123456789: "-1,234,567.89", 9007199254740993: "90,071,992,547,409.93"}.items():
            self.assertEqual(money.format(cents), text)

    def test_percent(self):
        for cents, rate, want in [(10, "25", 3), (-10, "25", -3), (100, 25, 25), (20, "12.5", 3), (115, "10", 12), (30, "15", 5), (1, "49.9", 0), (9007199254740993, "100", 9007199254740993)]:
            self.assertEqual(money.percent(cents, rate), want, (cents, rate))
            self.assertIs(type(money.percent(cents, rate)), int)

    def test_old_file(self):
        products = self.load('[{"sku": "A", "name": "a", "price": 19.9}, {"sku": "B", "name": "b", "price": 0.29, "tax_rate": "15"},'
                             '{"sku": "C", "name": "c", "price": 1249}, {"sku": "D", "name": "d", "price": 4.35}, {"sku": "E", "name": "e", "price": 1.15}]')
        self.assertEqual([p.price_cents for p in products.values()], [1990, 29, 124900, 435, 115])
        self.assertTrue(all(type(p.price_cents) is int for p in products.values()))
        self.assertEqual([p.tax_rate for p in products.values()], ["25", "15", "25", "25", "25"])

    def test_new_file(self):
        with tempfile.TemporaryDirectory() as d:
            path = str(Path(d) / "p.json")
            products = storage.load_products("data/products.json")
            storage.save_products(path, products)
            data = json.loads(Path(path).read_text())
            self.assertEqual(data["version"], 2)
            self.assertEqual(data["products"][1], {"sku": "BOOK", "name": "Notebook", "price_cents": 1990, "tax_rate": "25"})
            self.assertEqual(storage.load_products(path), products)

    def test_rounding_per_line(self):
        p = shop(Product("A", "a", 10, "25"), Product("B", "b", 30, "15"))
        i = invoice(p, ("A", 1), ("A", 1), ("B", 1))
        self.assertEqual([line.tax_cents for line in i.lines], [3, 3, 5])
        self.assertEqual((i.net_cents, i.tax_cents, i.shipping_cents, i.gross_cents), (50, 11, 495, 556))

    def test_discount_rounded_before_tax(self):
        i = invoice(shop(Product("A", "a", 33, "25")), ("A", 10))
        line = i.lines[0]
        self.assertEqual((line.net_cents, line.discount_cents, line.tax_cents, line.gross_cents), (330, 17, 78, 391))

    def test_vouchers(self):
        p = shop(Product("A", "a", 300, "25"), Product("B", "b", 2000, "25"))
        self.assertEqual(invoice(p, ("A", 1), voucher="FIVER").lines[0].discount_cents, 300)
        self.assertEqual(invoice(p, ("A", 1), voucher="FIVER").shipping_cents, 0)
        self.assertEqual(invoice(p, ("B", 1), voucher="FIVER").lines[0].discount_cents, 500)
        self.assertEqual([line.discount_cents for line in invoice(p, ("B", 1), ("B", 1), voucher="WELCOME").lines], [200, 0])
        self.assertEqual(discounts.best(10000, 100, "WELCOME"), 1250)

    def test_free_shipping_limit(self):
        self.assertEqual(invoice(shop(Product("A", "a", 4000, "25")), ("A", 1)).shipping_cents, 0)
        self.assertEqual(invoice(shop(Product("A", "a", 3999, "25")), ("A", 1)).shipping_cents, 495)

    def test_all_ints(self):
        i = invoice(storage.load_products("data/products.json"), ("PEN", 60), ("TEA", 3), ("LAMP", 1), voucher="WELCOME")
        for thing in [i, *i.lines]:
            for name in ["net_cents", "discount_cents", "tax_cents", "gross_cents"]:
                self.assertIs(type(getattr(thing, name)), int, name)
        self.assertIs(type(i.shipping_cents), int)
        self.assertIs(type(invoice({}).gross_cents), int)

    def test_old_names_gone(self):
        i = invoice(storage.load_products("data/products.json"), ("PEN", 1))
        for thing, names in [(i, ["net", "discount", "tax", "gross", "shipping"]), (i.lines[0], ["net", "discount", "tax", "gross"]), (i.lines[0].product, ["price"])]:
            for name in names:
                self.assertFalse(hasattr(thing, name), name)

    def test_cli_text(self):
        self.assertEqual(cli(), """\
  10 x Pen                       1.15       12.94
   3 x Green tea                 4.35       15.01
   1 x Notebook                 19.90       24.88
-------------------------------------------------
Net                                         44.45
Discount                                    -1.15
Tax                                          9.53
Total                                       52.83
""")

    def test_cli_csv(self):
        self.assertEqual(cli("--csv"), """\
sku,quantity,net,discount,tax,gross
PEN,10,11.50,1.15,2.59,12.94
TEA,3,13.05,0.00,1.96,15.01
BOOK,1,19.90,0.00,4.98,24.88
""")

    def test_csv_without_separator(self):
        i = invoice(storage.load_products("data/products.json"), ("LAMP", 2))
        self.assertIn("LAMP,2,2498.00,0.00,624.50,3122.50", reports.as_csv(i))

    def test_price_list(self):
        p = shop(Product("B", "b", 30, "15"), Product("A", "a", 10, "25"), Product("C", "c", 100000, "25"))
        self.assertEqual(reports.price_list(p), ["A: 0.13", "B: 0.35", "C: 1,250.00"])
