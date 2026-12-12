import unittest

from sheet import Sheet


def build(**cells):
    s = Sheet()
    for name, text in cells.items():
        s.set(name, text)
    return s


class SheetTest(unittest.TestCase):
    def test_arithmetic(self):
        s = build(A1="2", B1="=A1*3 + SUM(A1:A4)", C1="=-(B1-1)/2")
        self.assertEqual(s.get("B1"), 8)
        self.assertEqual(s.get("C1"), -3.5)

    def test_update(self):
        s = build(A1="2", B1="=A1+1", C1="=B1+1")
        s.set("A1", "10")
        self.assertEqual(s.get("C1"), 12)

    def test_errors(self):
        s = build(A1="0", A2="=1/A1", A3="=A2+1", B1="hello", B2="=B1+1")
        self.assertEqual(s.get("A3"), "#DIV/0!")
        self.assertEqual(s.get("B2"), "#VALUE!")

    def test_cycle(self):
        s = build(A1="=B1", B1="=A1")
        self.assertEqual(s.get("A1"), "#CYCLE!")
        self.assertEqual(s.get("B1"), "#CYCLE!")


if __name__ == "__main__":
    unittest.main()
