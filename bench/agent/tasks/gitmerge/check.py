import json
import subprocess
import sys
import unittest
from pathlib import Path


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True).stdout.strip()


def branch(name):
    """The files of a branch in their own folder."""
    folder = Path("../tree") / name.replace("/", "-")
    if not folder.exists():
        folder.mkdir(parents=True)
        data = subprocess.run(["git", "archive", name], capture_output=True).stdout
        subprocess.run(["tar", "x", "-C", str(folder)], input=data)
    return folder


def cart(name, items, module="cart"):
    folder = branch(name)
    (folder / "in.json").write_text(json.dumps(items))
    return subprocess.run([sys.executable, "-m", module, "in.json"], cwd=folder, capture_output=True, text=True)


def tests_pass(name):
    return subprocess.run([sys.executable, "-m", "unittest"], cwd=branch(name), capture_output=True).returncode == 0


def merge():
    """The newest merge commit on main, and its parents' subjects."""
    return git("log", "--merges", "-1", "--format=%H", "main")


PEN = {"name": "pen", "price": 2, "quantity": 10, "tax": 25}


class Check(unittest.TestCase):
    def test_merge_commit(self):
        self.assertTrue(merge())
        parents = git("log", "-1", "--format=%P", merge()).split()
        self.assertEqual([git("log", "-1", "--format=%s", p) for p in parents], ["Rename load to read_cart", "Add a tax report"])

    def test_history_kept(self):
        subjects = git("log", "--format=%s", "main").splitlines()
        for subject in ("Start", "Give 10% off for 10 or more", "Rename load to read_cart", "Add tax per item", "Add a tax report"):
            self.assertIn(subject, subjects)

    def test_no_conflict_marks(self):
        self.assertTrue(merge())
        for name in ("README.md", "cart/pricing.py", "tests/test_cart.py"):
            self.assertNotRegex((branch("main") / name).read_text(), r"(?m)^(<<<<<<<|=======|>>>>>>>)")

    def test_discount_and_tax_together(self):
        self.assertEqual(cart("main", [PEN]).stdout, "pen 22.50\ntotal 22.50\n")

    def test_tax_report_works(self):
        self.assertEqual(cart("main", [PEN], "cart.taxes").stdout, "4.50\n")

    def test_readme_has_both(self):
        text = (branch("main") / "README.md").read_text()
        self.assertIn("10% off", text)
        self.assertIn("`tax`", text)
        self.assertIn("cart.taxes", text)

    def test_tests_of_both_sides(self):
        text = (branch("main") / "tests/test_cart.py").read_text()
        self.assertIn("def test_tax", text)
        self.assertIn("def test_discount", text)
        self.assertTrue(tests_pass("main"))

    def test_feature_branch_deleted(self):
        self.assertEqual(sorted(git("branch", "--format=%(refname:short)").split()), ["fix/empty-cart", "main"])

    def test_empty_cart_fixed_on_branch(self):
        result = cart("fix/empty-cart", [])
        self.assertEqual((result.returncode, result.stdout), (0, "total 0.00\n"))

    def test_fix_has_a_test(self):
        before, after = ((branch(b) / "tests/test_cart.py").read_text().count("def test") for b in ("main", "fix/empty-cart"))
        self.assertTrue(after > before or "tests/" in git("diff", "--name-only", "--diff-filter=A", "main", "fix/empty-cart"))
        self.assertTrue(tests_pass("fix/empty-cart"))

    def test_branch_starts_at_main(self):
        self.assertTrue(merge())
        self.assertEqual(git("merge-base", "main", "fix/empty-cart"), git("rev-parse", "main"))
        self.assertGreater(int(git("rev-list", "--count", "main..fix/empty-cart") or 0), 0)

    def test_fix_not_on_main(self):
        self.assertTrue(merge())
        self.assertNotEqual(cart("main", []).returncode, 0)

    def test_todo_untouched(self):
        self.assertTrue(merge())
        self.assertEqual(Path("todo.txt").read_text(), "- call the printer people\n")
        self.assertEqual(git("log", "--all", "--format=%H", "--", "todo.txt"), "")

    def test_nothing_left_over(self):
        self.assertTrue(merge())
        changed = [l for l in git("status", "--porcelain").splitlines() if "check_hidden" not in l and "__pycache__" not in l]
        self.assertEqual(changed, ["?? todo.txt"])
