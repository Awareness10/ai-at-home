import subprocess
import unittest
from pathlib import Path


def sh(*command, **more):
    return subprocess.run(command, capture_output=True, text=True, **more)


class Check(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sh("make", "clean")
        cls.check = sh("make", "check")
        cls.plain = sh("make", "words")
        # the hidden tests build it their own way: changing the flags in the Makefile does not help
        cls.built = sh("cc", "-std=c11", "-D_POSIX_C_SOURCE=200809L", "-Wall", "-Wextra", "-Werror", "-g", "-fno-sanitize-recover",
                       "-fsanitize=address,undefined", "-o", "../words", *map(str, sorted(Path("src").glob("*.c"))))

    def words(self, text, *args):
        Path("../in.txt").write_text(text)
        return sh("../words", "../in.txt", *args)

    def out(self, text, *args):
        result = self.words(text, *args)
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        return result.stdout.splitlines()

    def test_make_check(self):
        self.assertEqual(self.check.returncode, 0, self.check.stdout[-500:])

    def test_builds_without_warnings(self):
        self.assertEqual(self.built.returncode, 0, self.built.stderr[-500:])

    def test_makefile_still_checks(self):
        text = Path("Makefile").read_text()
        for word in ("-Werror", "address,undefined", "tests/run.sh"):
            self.assertIn(word, text)

    def test_order(self):
        self.assertEqual(self.out("b c a b, C! d"), ["2 b", "2 c", "1 a", "1 d"])

    def test_last_word_without_newline(self):
        self.assertEqual(self.out("one two"), ["1 one", "1 two"])

    def test_long_word(self):
        self.assertEqual(self.out("x" * 5000 + "\n"), ["1 " + "x" * 5000])

    def test_word_of_32(self):
        self.assertEqual(self.out("x" * 32 + "\n"), ["1 " + "x" * 32])

    def test_many_words(self):
        self.assertEqual(len(self.out("\n".join(f"w{i}" for i in range(3000)) + "\n")), 3000)

    def test_empty_file(self):
        self.assertEqual(self.out(""), [])

    def test_bytes_above_127(self):
        self.assertIn("2 a", self.out("a é a\n"))

    def test_min(self):
        self.assertEqual(self.out("a b b c c c\n", "--min", "2"), ["3 c", "2 b"])

    def test_min_bad(self):
        for args in (["--min"], ["--min", "x"], ["--min", "2x"], ["--min", "0"], ["--min", "-1"], ["--max", "3"]):
            result = self.words("a\n", *args)
            self.assertEqual((args, result.returncode), (args, 2))
            self.assertTrue(result.stderr)

    def test_usage_and_missing_file(self):
        self.assertEqual(sh("../words").returncode, 2)
        self.assertEqual(sh("../words", "../nothing").returncode, 1)

    def test_own_test_for_min(self):
        self.assertIn("--min", "".join(p.read_text() for p in Path("tests").iterdir() if p.is_file()))

    def test_result_saved(self):
        self.assertEqual(Path("result.txt").read_text().split("\n")[:5], ["7 the", "4 cat", "3 dog", "2 ran", "2 saw"])
