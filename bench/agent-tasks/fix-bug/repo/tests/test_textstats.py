import unittest

from textstats import reading_time_minutes, top_words, word_count


class TextStatsTest(unittest.TestCase):
    def test_word_count_ignores_case_and_punctuation(self):
        self.assertEqual(word_count("Hello, hello WORLD! It's fine."), 5)

    def test_top_words(self):
        text = "b a c b a b d"
        self.assertEqual(top_words(text, 2), [("b", 3), ("a", 2)])
        self.assertEqual(top_words(text), [("b", 3), ("a", 2), ("c", 1)])

    def test_reading_time_rounds_up(self):
        self.assertEqual(reading_time_minutes(""), 0)
        self.assertEqual(reading_time_minutes("word " * 10), 1)
        self.assertEqual(reading_time_minutes("word " * 200), 1)
        self.assertEqual(reading_time_minutes("word " * 201), 2)


if __name__ == "__main__":
    unittest.main()
