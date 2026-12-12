import unittest

from textkit.merge import merge3

A = list("abcdefgh")


def conflict(ours, theirs):
    return ["<<<<<<< ours", *ours, "=======", *theirs, ">>>>>>> theirs"]


class Check(unittest.TestCase):
    def ok(self, base, ours, theirs, want, n=0):
        copies = [list(x) for x in (base, ours, theirs)]
        got = merge3(base, ours, theirs)
        self.assertEqual((list(got[0]), got[1]), (want, n))
        self.assertEqual([base, ours, theirs], copies, "inputs were modified")

    def test_unchanged(self):
        self.ok(A, list(A), list(A), A)

    def test_empty(self):
        self.ok([], [], [], [])

    def test_one_side_only(self):
        new = list("abXdefgh")
        self.ok(A, new, list(A), new)
        self.ok(A, list(A), new, new)

    def test_separate_edits(self):
        self.ok(A, list("aXcdefgh"), list("abcdefYh"), list("aXcdefYh"))

    def test_one_line_between(self):
        self.ok(A, list("aXcdefgh"), list("abcYefgh"), list("aXcYefgh"))

    def test_insert_and_delete(self):
        self.ok(A, list("aNMbcdefgh"), list("abcdegh"), list("aNMbcdegh"))

    def test_same_change_once(self):
        new = list("abXYefgh")
        self.ok(A, new, list(new), new)

    def test_same_insert_once(self):
        new = list("abNcdefgh")
        self.ok(A, new, list(new), new)

    def test_conflict(self):
        self.ok(A, list("abXdefgh"), list("abYdefgh"), ["a", "b", *conflict("X", "Y"), *"defgh"], 1)

    def test_insert_conflict(self):
        self.ok(A, list("abXcdefgh"), list("abYcdefgh"), ["a", "b", *conflict("X", "Y"), *"cdefgh"], 1)

    def test_adjacent_is_conflict(self):
        self.ok(A, list("abXdefgh"), list("abcYefgh"), ["a", "b", *conflict("Xd", "cY"), *"efgh"], 1)

    def test_overlap_covers_region(self):
        self.ok(A, list("aXYZfgh"), list("abcQRSgh"), ["a", *conflict("XYZf", "bcQRS"), "g", "h"], 1)

    def test_delete_against_edit(self):
        self.ok(A, list("abefgh"), list("abcXefgh"), ["a", "b", *conflict("", "cX"), *"efgh"], 1)

    def test_chain(self):
        # ours 2-4 and 5-7, theirs 3-6 ties them together
        self.ok(A, list("abWdeVgh"), list("abcPQRgh"), ["a", "b", *conflict("WdeV", "cPQR"), "g", "h"], 1)

    def test_insert_at_ends(self):
        self.ok(A, ["0", *A], [*A, "9"], ["0", *A, "9"])

    def test_from_empty_base(self):
        self.ok([], ["x"], ["y"], conflict("x", "y"), 1)
        self.ok([], ["x"], [], ["x"])

    def test_two_conflicts(self):
        self.ok(A, list("XbcdefgP"), list("YbcdefgQ"), [*conflict("X", "Y"), *"bcdefg", *conflict("P", "Q")], 2)

    def test_large_with_repeats(self):
        base = []
        for i in range(900):
            base += [f"fn f{i}() {{", f"    return {i};", "}", ""]
        ours, theirs = list(base), list(base)
        ours[1] = "    return -1;"
        ours[2001:2001] = ["    // note", ""]
        theirs[3001] = "    return 0;"
        del theirs[400:404]
        want = list(base)
        want[3001] = "    return 0;"
        want[2001:2001] = ["    // note", ""]
        del want[400:404]
        want[1] = "    return -1;"
        got, n = merge3(base, ours, theirs)
        self.assertEqual(n, 0)
        self.assertTrue(list(got) == want, "wrong merge of a large file")
