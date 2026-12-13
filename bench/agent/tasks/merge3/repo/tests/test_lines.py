import unittest

from textkit import join_lines, split_lines


class LinesTest(unittest.TestCase):
    def test_round_trip(self):
        for text in ["", "a", "a\nb", "a\n\nb\n"]:
            self.assertEqual(join_lines(split_lines(text)), text)


if __name__ == "__main__":
    unittest.main()
