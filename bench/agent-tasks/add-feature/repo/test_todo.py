import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))


def run(*args, db):
    env = {**os.environ, "TODO_DB": db}
    return subprocess.run([sys.executable, os.path.join(HERE, "todo.py"), *args],
                          capture_output=True, text=True, env=env)


class TodoTest(unittest.TestCase):
    def setUp(self):
        self.db = os.path.join(tempfile.mkdtemp(), "todo.json")
        run("add", "buy milk", db=self.db)
        run("add", "write report", db=self.db)

    def test_list(self):
        r = run("list", db=self.db)
        self.assertEqual(r.stdout, "[ ] 1: buy milk\n[ ] 2: write report\n")

    def test_done(self):
        r = run("done", "2", db=self.db)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(run("list", db=self.db).stdout, "[ ] 1: buy milk\n[x] 2: write report\n")

    def test_done_unknown_id(self):
        r = run("done", "7", db=self.db)
        self.assertEqual(r.returncode, 1)
        self.assertIn("no such item: 7", r.stderr)

    def test_list_pending(self):
        run("done", "1", db=self.db)
        r = run("list", "--pending", db=self.db)
        self.assertEqual(r.stdout, "[ ] 2: write report\n")


if __name__ == "__main__":
    unittest.main()
