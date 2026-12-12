import unittest

from shop import billing, discounts, money, reports, storage


class ShopTest(unittest.TestCase):
    def setUp(self):
        self.products = storage.load_products("data/products.json")

    def invoice(self, *items, voucher=None):
        return billing.make_invoice({"items": [{"sku": s, "quantity": q} for s, q in items], "voucher": voucher}, self.products)

    def test_line(self):
        line = self.invoice(("BOOK", 2)).lines[0]
        self.assertAlmostEqual(line.net, 39.8)
        self.assertAlmostEqual(line.tax, 9.95)
        self.assertAlmostEqual(line.gross, 49.75)

    def test_shipping(self):
        self.assertEqual(self.invoice(("BOOK", 2)).shipping, 4.95)
        self.assertEqual(self.invoice(("BOOK", 3)).shipping, 0)

    def test_best_discount(self):
        self.assertAlmostEqual(discounts.best(100.0, 10, "WELCOME"), 10)
        self.assertAlmostEqual(discounts.best(100.0, 100, "WELCOME"), 12.5)
        self.assertAlmostEqual(discounts.best(3.0, 1, "FIVER"), 3)

    def test_format(self):
        self.assertEqual(money.format(1234.5), "1,234.50")

    def test_text(self):
        self.assertIn("Desk lamp", reports.as_text(self.invoice(("LAMP", 1))))


if __name__ == "__main__":
    unittest.main()
