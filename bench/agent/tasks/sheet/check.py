import random
import unittest

from sheet import Sheet


def build(cells):
    s = Sheet()
    for name, text in cells:
        s.set(name, text)
    return s


class Check(unittest.TestCase):
    def test_diamond(self):
        s = build([("A1", "1"), ("B1", "=A1"), ("C1", "=A1"), ("C2", "=C1"), ("C3", "=C2"), ("D1", "=B1+C3")])
        s.set("A1", "5")
        self.assertEqual(s.get("D1"), 10)

    def test_each_once(self):
        s = build([("A1", "1"), ("B1", "=A1"), ("C1", "=A1"), ("C2", "=C1"), ("D1", "=B1+C2"), ("E1", "=D1"), ("Z1", "=Z2")])
        s.set("A1", "5")
        self.assertEqual((s.get("E1"), s.recalculated), (10, 5))

    def test_unrelated_not_evaluated(self):
        s = build([("A1", "1"), ("B1", "=A1"), ("B2", "=A1"), ("C1", "=B1")])
        s.set("B1", "=A1+1")
        self.assertLessEqual(s.recalculated, 2)
        self.assertEqual(s.get("C1"), 2)

    def test_old_reference_forgotten(self):
        s = build([("B1", "3"), ("A1", "=B1"), ("A1", "5"), ("B1", "=A1")])
        self.assertEqual((s.get("A1"), s.get("B1")), (5, 5))

    def test_old_reference_replaced(self):
        s = build([("B1", "3"), ("C1", "4"), ("A1", "=B1"), ("A1", "=C1"), ("B1", "=A1")])
        self.assertEqual(s.get("B1"), 4)
        s.set("C1", "6")
        self.assertEqual((s.get("A1"), s.get("B1")), (6, 6))

    def test_emptied_cell(self):
        s = build([("B1", "3"), ("A1", "=B1"), ("A1", ""), ("B1", "=A1+1")])
        self.assertEqual((s.get("A1"), s.get("B1")), (None, 1))

    def test_cycle_broken_by_number(self):
        s = build([("A1", "=B1"), ("B1", "=C1"), ("C1", "=A1"), ("D1", "=B1+1")])
        self.assertEqual([s.get(c) for c in ("A1", "B1", "C1", "D1")], ["#CYCLE!"] * 4)
        s.set("C1", "7")
        self.assertEqual([s.get(c) for c in ("A1", "B1", "C1", "D1")], [7, 7, 7, 8])

    def test_cycle_broken_by_formula(self):
        s = build([("A1", "=B1"), ("B1", "=A1"), ("E1", "2"), ("B1", "=E1*2")])
        self.assertEqual((s.get("A1"), s.get("B1")), (4, 4))

    def test_self_reference(self):
        s = build([("A1", "=A1+1"), ("B1", "=A1")])
        self.assertEqual((s.get("A1"), s.get("B1")), ("#CYCLE!", "#CYCLE!"))
        s.set("A1", "1")
        self.assertEqual((s.get("A1"), s.get("B1")), (1, 1))

    def test_depends_on_cycle_later(self):
        s = build([("A1", "=B1"), ("B1", "=A1"), ("C1", "=SUM(A1:A3)")])
        self.assertEqual(s.get("C1"), "#CYCLE!")

    def test_one_of_two_cycles_broken(self):
        s = build([("A1", "=B1+C1"), ("B1", "=A1"), ("C1", "=A1"), ("B1", "1")])
        self.assertEqual((s.get("A1"), s.get("C1"), s.get("B1")), ("#CYCLE!", "#CYCLE!", 1))
        s.set("C1", "2")
        self.assertEqual(s.get("A1"), 3)

    def test_cycle_through_range(self):
        s = build([("A1", "1"), ("A2", "=SUM(A1:A3)")])
        self.assertEqual(s.get("A2"), "#CYCLE!")
        s.set("A2", "=SUM(A1:A1)")
        self.assertEqual(s.get("A2"), 1)

    def test_bad_formula_changes_nothing(self):
        s = build([("A1", "1"), ("B1", "=A1")])
        with self.assertRaises(ValueError):
            s.set("B1", "=A1+")
        s.set("A1", "2")
        self.assertEqual(s.get("B1"), 2)

    def test_any_order_equals_fresh(self):
        rng = random.Random(7)
        names = [c + str(r) for c in "ABC" for r in range(1, 4)]
        for round_ in range(150):
            s, cells = Sheet(), {}
            for _ in range(25):
                name = rng.choice(names)
                text = rng.choice(["", "3", "4", "0", "x", f"={rng.choice(names)}", f"={rng.choice(names)}+{rng.choice(names)}",
                                   f"=6/{rng.choice(names)}", f"=SUM({rng.choice(names)}:{rng.choice(names)})"])
                s.set(name, text)
                cells.pop(name, None)
                cells[name] = text
            cyclic = lambda sheet: {n for n in names if sheet.get(n) == "#CYCLE!"}
            fresh = build(cells.items())
            self.assertEqual(cyclic(s), cyclic(fresh), cells)
            # two different errors in one formula may show either one: compare only the rest
            for n in names:
                if not str(s.get(n)).startswith("#") or not str(fresh.get(n)).startswith("#"):
                    self.assertEqual(s.get(n), fresh.get(n), (n, cells))
