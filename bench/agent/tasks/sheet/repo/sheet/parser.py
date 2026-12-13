"""Formula text to a tree of tuples:
("num", 1.5) ("ref", "A1") ("range", "A1", "B3") ("op", "+", left, right) ("neg", x) ("call", "SUM", [args])"""
import re

TOKEN = re.compile(r"\s*(?:(\d+(?:\.\d+)?)|([A-Za-z]+\d+)|([A-Za-z]+)|(.))")


class FormulaError(ValueError):
    pass


def tokenize(text):
    tokens = []
    for number, ref, word, char in TOKEN.findall(text.strip()):
        if number:
            tokens.append(("num", float(number)))
        elif ref:
            tokens.append(("ref", ref.upper()))
        elif word:
            tokens.append(("word", word.upper()))
        else:
            tokens.append((char, char))
    return tokens + [("end", None)]


class Parser:
    def __init__(self, text):
        self.tokens = tokenize(text)
        self.pos = 0

    def peek(self):
        return self.tokens[self.pos][0]

    def take(self, kind=None):
        token = self.tokens[self.pos]
        if kind and token[0] != kind:
            raise FormulaError(f"expected {kind}, got {token[0]}")
        self.pos += 1
        return token[1]

    def parse(self):
        node = self.sum()
        self.take("end")
        return node

    def sum(self):
        node = self.product()
        while self.peek() in ("+", "-"):
            node = ("op", self.take(), node, self.product())
        return node

    def product(self):
        node = self.unary()
        while self.peek() in ("*", "/"):
            node = ("op", self.take(), node, self.unary())
        return node

    def unary(self):
        if self.peek() == "-":
            self.take()
            return ("neg", self.unary())
        return self.atom()

    def atom(self):
        kind = self.peek()
        if kind == "num":
            return ("num", self.take())
        if kind == "ref":
            ref = self.take()
            if self.peek() == ":":
                self.take()
                return ("range", ref, self.take("ref"))
            return ("ref", ref)
        if kind == "word":
            name = self.take()
            self.take("(")
            args = [self.sum()]
            while self.peek() == ",":
                self.take()
                args.append(self.sum())
            self.take(")")
            return ("call", name, args)
        if kind == "(":
            self.take()
            node = self.sum()
            self.take(")")
            return node
        raise FormulaError(f"unexpected {kind}")


def parse(text):
    return Parser(text).parse()


def split_ref(ref):
    letters = ref.rstrip("0123456789")
    column = 0
    for letter in letters:
        column = column * 26 + ord(letter) - 64
    return column, int(ref[len(letters):])


def column_name(column):
    name = ""
    while column:
        column, rest = divmod(column - 1, 26)
        name = chr(65 + rest) + name
    return name


def expand(first, last):
    """All cell names in a range, row by row. The corners may be given in any order."""
    (c1, r1), (c2, r2) = split_ref(first), split_ref(last)
    return [column_name(c) + str(r)
            for r in range(min(r1, r2), max(r1, r2) + 1)
            for c in range(min(c1, c2), max(c1, c2) + 1)]


def references(node):
    """The names of all cells a formula reads."""
    kind = node[0]
    if kind == "ref":
        return {node[1]}
    if kind == "range":
        return set(expand(node[1], node[2]))
    if kind == "op":
        return references(node[2]) | references(node[3])
    if kind == "neg":
        return references(node[1])
    if kind == "call":
        return set().union(*map(references, node[2]))
    return set()
