# sheet

A tiny spreadsheet engine, standard library only. Run the tests with `python -m unittest`.

    s = Sheet()
    s.set("A1", "2")
    s.set("B1", "=A1*3 + SUM(A1:A4)")
    s.get("B1")   # 8.0

- A cell holds a number, a text, or a formula that starts with `=`. `set(name, "")` empties a cell.
- Formulas know `+ - * /`, parentheses, cell references, and `SUM`, `MIN`, `MAX`, `COUNT` over ranges and values.
- An empty cell counts as 0 in arithmetic. Functions skip empty cells and texts in a range.
- `get` always returns the value that fits the current contents of all cells, whatever the order of the edits.
- Errors are values: `#DIV/0!`, `#VALUE!` (arithmetic with a text), `#CYCLE!`. A formula that uses a cell with
  an error, also through a range, shows that same error.
- Every cell that is part of a circular reference, or depends on one, shows `#CYCLE!`. As soon as the circle is
  broken, all of them show their normal value again.
- `recalculated` counts the formulas evaluated by the last `set`. Only cells that depend on the changed cell may
  be evaluated, each at most once: sheets get big and some formulas are slow.
