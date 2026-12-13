"""Cell storage, dependencies and recalculation."""
from .parser import expand, parse, references

CYCLE = "#CYCLE!"
DIV0 = "#DIV/0!"
VALUE = "#VALUE!"
ERRORS = (CYCLE, DIV0, VALUE)

FUNCTIONS = {
    "SUM": sum,
    "MIN": lambda xs: min(xs, default=0.0),
    "MAX": lambda xs: max(xs, default=0.0),
    "COUNT": lambda xs: float(len(xs)),
}


class CellError(Exception):
    pass


class Sheet:
    def __init__(self):
        self.content = {}     # name -> number, text or formula tree
        self.values = {}      # name -> value shown
        self.dependents = {}  # name -> cells whose formula reads it
        self.recalculated = 0

    def get(self, name):
        return self.values.get(name.upper())

    def set(self, name, text):
        name = name.upper()
        self.recalculated = 0
        if text.startswith("="):
            tree = parse(text[1:])
            self.content[name] = tree
            for ref in references(tree):
                self.dependents.setdefault(ref, set()).add(name)
            if self._reaches(name, name):
                self._mark_cycle(name)
                return
        elif text == "":
            self.content.pop(name, None)
        else:
            try:
                self.content[name] = float(text)
            except ValueError:
                self.content[name] = text
        self._recalculate(name)

    def _reaches(self, start, target):
        """Does a change of start end up in target?"""
        todo, seen = list(self.dependents.get(start, ())), set()
        while todo:
            cell = todo.pop()
            if cell == target:
                return True
            if cell not in seen:
                seen.add(cell)
                todo.extend(self.dependents.get(cell, ()))
        return False

    def _mark_cycle(self, name):
        todo = [name]
        while todo:
            cell = todo.pop()
            if self.values.get(cell) != CYCLE:
                self.values[cell] = CYCLE
                todo.extend(self.dependents.get(cell, ()))

    def _recalculate(self, name):
        todo, seen = [name], set()
        while todo:
            cell = todo.pop(0)
            if cell in seen:
                continue
            seen.add(cell)
            if cell != name and self.values.get(cell) == CYCLE:
                continue
            self.values[cell] = self._value(cell)
            todo.extend(sorted(self.dependents.get(cell, ())))

    def _value(self, name):
        content = self.content.get(name)
        if not isinstance(content, tuple):
            return content
        self.recalculated += 1
        try:
            return self._eval(content)
        except CellError as error:
            return str(error)

    def _read(self, name):
        value = self.values.get(name)
        if value in ERRORS:
            raise CellError(value)
        return value

    def _number(self, node):
        value = self._eval(node)
        if value is None:
            return 0.0
        if isinstance(value, str):
            raise CellError(VALUE)
        return value

    def _eval(self, node):
        kind = node[0]
        if kind == "num":
            return node[1]
        if kind == "ref":
            return self._read(node[1])
        if kind == "neg":
            return -self._number(node[1])
        if kind == "op":
            left, right = self._number(node[2]), self._number(node[3])
            if node[1] == "+":
                return left + right
            if node[1] == "-":
                return left - right
            if node[1] == "*":
                return left * right
            if right == 0:
                raise CellError(DIV0)
            return left / right
        if kind == "call":
            if node[1] not in FUNCTIONS:
                raise CellError(VALUE)
            values = []
            for arg in node[2]:
                if arg[0] == "range":
                    values += [self._read(cell) for cell in expand(arg[1], arg[2])]
                else:
                    values.append(self._eval(arg))
            return FUNCTIONS[node[1]]([v for v in values if isinstance(v, float)])
        raise CellError(VALUE)
