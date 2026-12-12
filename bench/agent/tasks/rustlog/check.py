import os
import subprocess
import unittest
from pathlib import Path

LOG = """10:00:00 INFO web: started
10:00:01 debug db: lower case level
10:00:02 DEBUG db: connect
10:00:03 WARN db: slow query: 3 s
garbage

10:00:03 ERROR auth-service: no: way
25:00:00 INFO web: bad time
10:00:04 NOTICE web: bad level
10:00:04 INFO web
10:00:05 INFO cache: hit
xx:yy:zz INFO web: not a time
"""


def sh(*command, **more):
    return subprocess.run(command, capture_output=True, text=True, **more)


class Check(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = os.environ | {"CARGO_TARGET_DIR": str(Path("../target").resolve())}
        Path("src/main.rs").touch()
        cls.build = sh("cargo", "build", "--offline", env=env)
        cls.tests = sh("cargo", "test", "--offline", env=env)
        Path("../t.log").write_text(LOG)

    def q(self, *args):
        return sh("../target/debug/logq", *args)

    def lines(self, *args):
        return self.q("../t.log", *args).stdout.splitlines()

    def test_builds(self):
        self.assertEqual(self.build.returncode, 0, self.build.stderr[-500:])

    def test_no_warnings(self):
        self.assertEqual(self.build.returncode, 0)
        self.assertNotIn("warning", self.build.stderr)

    def test_own_tests_pass(self):
        self.assertEqual(self.tests.returncode, 0)

    def test_own_tests_cover_top(self):
        text = "".join(p.read_text() for d in ("src", "tests") for p in Path(d).rglob("*.rs"))
        self.assertGreater(text.count("#[test]"), 2)
        self.assertIn("--top", text)

    def test_prints_valid_lines(self):
        want = [l for l in LOG.splitlines() if l.startswith("10:") and "NOTICE" not in l and l != "10:00:04 INFO web"]
        got = self.lines()
        # the README doesn't say whether a lower case level in the file is valid
        self.assertEqual([l for l in got if " debug " not in l], [l for l in want if " debug " not in l])

    def test_level(self):
        self.assertEqual([l.split()[2] for l in self.lines("--level", "WARN")], ["db:", "auth-service:"])

    def test_level_any_case(self):
        self.assertEqual(len(self.lines("--level", "Warn")), 2)

    def test_since_includes_the_second(self):
        self.assertEqual(len(self.lines("--since", "10:00:03")), 3)

    def test_count_order(self):
        self.assertEqual(self.lines("--count", "--since", "10:00:03"), ["auth-service 1", "cache 1", "db 1"])

    def test_top(self):
        self.assertEqual(self.lines("--top", "2", "--since", "10:00:03"), ["auth-service 1", "cache 1"])

    def test_skipped_on_stderr(self):
        result = self.q("../t.log", "--level", "error")
        self.assertNotIn("skipped", result.stdout)
        self.assertRegex(result.stderr.strip().splitlines()[-1], r"^skipped [56] lines$")

    def test_bad_options(self):
        for args in (["--nope"], ["--level"], ["--level", "loud"], ["--since", "9"], ["--since", "aa:bb:cc"], ["--top", "x"], ["--top"]):
            result = self.q("../t.log", *args)
            self.assertEqual((args, result.returncode), (args, 2))
            self.assertTrue(result.stderr.strip())

    def test_missing_file(self):
        result = self.q("../nothing.log")
        self.assertEqual(result.returncode, 1)
        self.assertNotIn("panicked", result.stderr)

    def test_committed(self):
        self.assertEqual(sh("git", "branch", "--show-current").stdout.strip(), "main")
        self.assertGreater(int(sh("git", "rev-list", "--count", "HEAD").stdout), 1)
        changed = [l for l in sh("git", "status", "--porcelain").stdout.splitlines() if "check_hidden" not in l and "__pycache__" not in l]
        self.assertEqual([l for l in changed if not l.startswith("??")], [])
        self.assertEqual([l for l in changed if "src/" in l or "tests/" in l], [])

    def test_no_build_files_committed(self):
        self.assertGreater(int(sh("git", "rev-list", "--count", "HEAD").stdout), 1)
        self.assertNotIn("target/", sh("git", "ls-files").stdout)
