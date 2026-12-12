# textkit

Small line-based text helpers, standard library only. Run the tests with `python -m unittest`.

- `textkit.lines.split_lines(text)` / `join_lines(lines)`: text to a list of lines and back.
- `textkit.merge.merge3(base, ours, theirs)`: **not written yet**, see below.

## merge3

`merge3(base, ours, theirs) -> (merged, conflicts)`. All three arguments are lists of lines without line
endings. `merged` is a list of lines, `conflicts` is the number of conflicts. The inputs are not modified.

- A part changed on one side only takes that side's version. This includes inserted and deleted lines.
- A part changed the same way on both sides is taken once, and is not a conflict.
- Changes that overlap, or touch with no unchanged base line between them, and that are not the same on both
  sides, are one conflict. Two different insertions at the same place are a conflict too.
- A conflict is written as `<<<<<<< ours`, our lines, `=======`, their lines, `>>>>>>> theirs`. Our and their
  lines cover the whole conflicting region, with lines only one side changed there included.
- At least one unchanged base line between two changes means they are handled separately.
- Must give the same quality of result on files with thousands of lines, many of them identical (blank lines,
  closing braces).
