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
        content = None
        if text.startswith("="):
            content = parse(text[1:])
        elif text:
            try:
                content = float(text)
            except ValueError:
                content = text
        for ref in self._references(name):
            self.dependents[ref].discard(name)
        if content is None:
            self.content.pop(name, None)
        else:
            self.content[name] = content
        for ref in self._references(name):
            self.dependents.setdefault(ref, set()).add(name)
        self._recalculate(name)

    def _references(self, name):
        content = self.content.get(name)
        return references(content) if isinstance(content, tuple) else set()

    def _recalculate(self, name):
        """Evaluate name and everything that depends on it, each cell after the cells it reads."""
        affected, todo = {name}, [name]
        while todo:
            for cell in self.dependents.get(todo.pop(), ()):
                if cell not in affected:
                    affected.add(cell)
                    todo.append(cell)
        waiting = {cell: len(self._references(cell) & affected) for cell in affected}
        ready = [cell for cell, count in waiting.items() if not count]
        while ready:
            cell = ready.pop()
            del waiting[cell]
            self.values[cell] = self._value(cell)
            for dependent in self.dependents.get(cell, ()):
                waiting[dependent] -= 1
                if not waiting[dependent]:
                    ready.append(dependent)
        for cell in waiting:  # never ready: in a circle or behind one
            self.values[cell] = CYCLE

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
