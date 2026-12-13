"""Three-way merge of lists of lines. See README.md."""
from difflib import SequenceMatcher


def _changes(base, side):
    ops = SequenceMatcher(None, base, side, autojunk=False).get_opcodes()
    return [(i1, i2, j1, j2) for tag, i1, i2, j1, j2 in ops if tag != "equal"]


def merge3(base, ours, theirs):
    sides = [(0, c) for c in _changes(base, ours)] + [(1, c) for c in _changes(base, theirs)]
    sides.sort(key=lambda s: s[1][:2])
    merged, conflicts, pos, i = [], 0, 0, 0
    shift = [0, 0]  # position in a side minus position in base, after the changes so far
    while i < len(sides):
        start, end = sides[i][1][:2]
        group = []
        while i < len(sides) and (not group or sides[i][1][0] <= end):
            group.append(sides[i])
            end = max(end, sides[i][1][1])
            i += 1
        merged += base[pos:start]
        text = []
        for side, lines in enumerate((ours, theirs)):
            first = start + shift[side]
            shift[side] += sum((c[3] - c[2]) - (c[1] - c[0]) for s, c in group if s == side)
            text.append(lines[first : end + shift[side]])
        touched = {s for s, _ in group}
        if len(touched) == 1:
            merged += text[touched.pop()]
        elif text[0] == text[1]:
            merged += text[0]
        else:
            conflicts += 1
            merged += ["<<<<<<< ours", *text[0], "=======", *text[1], ">>>>>>> theirs"]
        pos = end
    return merged + base[pos:], conflicts
