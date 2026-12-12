import unittest

from cart.__main__ import show
from cart.pricing import total

PENS = {"name": "pen", "price": 1.5, "quantity": 2}


class CartTest(unittest.TestCase):
    def test_total(self):
        self.assertEqual(total([PENS, PENS]), 6)

    def test_show(self):
        self.assertEqual(show([PENS]), "pen 3.00\ntotal 3.00")
