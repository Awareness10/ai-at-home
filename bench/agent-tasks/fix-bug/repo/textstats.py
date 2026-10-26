"""Small text statistics helpers."""
import re
from collections import Counter

WORDS_PER_MINUTE = 200


def words(text):
    """Lower-cased words (letters, digits and apostrophes)."""
    return re.findall(r"[a-z0-9']+", text)


def word_count(text):
    return len(words(text))


def top_words(text, n=3):
    """The n most common words as (word, count), most common first; ties alphabetical."""
    counts = Counter(words(text))
    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    return ranked[: n - 1]


def reading_time_minutes(text):
    """Minutes to read at WORDS_PER_MINUTE, rounded up, at least 1 for non-empty text."""
    count = word_count(text)
    if count == 0:
        return 0
    return max(1, count // WORDS_PER_MINUTE)
