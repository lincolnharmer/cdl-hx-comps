#
# Copyright (c) 2026, kW Engineering
# Licensed under the Academic Free License version 3.0
#
"""The type of a CDL expression, whatever values its parameters have.

cxf.evaluate works an expression out at one set of values, so it sees one branch of an if, and a whole number where
Modelica sees a Real. type_of reads the same grammar over types. A type is (kind, dimensions): the kind is Real, Integer,
Boolean or the name of an enumeration, and "" for the elements of an empty array. An Integer may stand for a Real, never
the other way round, and a division is a Real, as in Modelica.
"""
import cxf

NUMBERS = ("Real", "Integer")


def a_kind(t):
    kind = ("an " if t[0][:1] in "IE" else "a ") + t[0] if "." not in t[0] else "an item of " + t[0]
    return kind if not t[1] else "an array of " + t[0]


class _Typer(cxf._Parser):
    """The parser with a type wherever it has a value."""

    def boolean(self, v):
        if v != ("Boolean", 0):
            self.fail("%s where a Boolean is needed" % a_kind(v))
        return v

    def number(self, v):
        if v[1] or v[0] not in NUMBERS:
            self.fail("%s where a number is needed" % a_kind(v))
        return v

    def whole(self, v):
        """A count, or the end of a range: an Integer, since a Real is whole at some values only."""
        if self.number(v)[0] != "Integer":
            self.fail("a Real where a whole number is needed")
        return v

    def join(self, a, b):
        """The one type of two values that stand side by side."""
        if a[1] == b[1] and (a[0] == b[0] or not b[0]):
            return a
        if a[1] == b[1] and (not a[0] or a[0] in NUMBERS and b[0] in NUMBERS):
            return b if not a[0] else ("Real", a[1])
        self.fail("%s beside %s" % (a_kind(a), a_kind(b)))

    def expr(self):
        if not self.at("name", "if"):
            return self.or_()
        self.take()
        self.boolean(self.expr())
        self.word("then")
        a = self.expr()
        self.word("else")
        return self.join(a, self.expr())

    def word(self, w):
        if not self.at("name", w):
            self.fail("if without " + w)
        self.take()

    def row(self, below, *words):
        v = below()
        while self.at("name", *words):
            self.take()
            self.boolean(v)
            v = self.boolean(below())
        return v

    def or_(self):
        return self.row(self.and_, "or")

    def and_(self):
        return self.row(self.not_, "and")

    def not_(self):
        if self.at("name", "not"):
            self.take()
            return self.boolean(self.not_())
        return self.cmp()

    def cmp(self):
        v = self.range_()
        if not self.at("op", "<", "<=", ">", ">=", "==", "<>"):
            return v
        op, r = self.take()[1], self.range_()
        if op not in ("==", "<>"):
            self.number(v), self.number(r)
        elif v[1] or r[1] or v[0] != r[0] and not (v[0] in NUMBERS and r[0] in NUMBERS):
            self.fail("compares %s with %s" % (a_kind(v), a_kind(r)))
        return "Boolean", 0

    def range_(self):
        v = self.add()
        if not self.at("op", ":"):
            return v
        self.take()
        self.whole(v), self.whole(self.add())
        if self.at("op", ":"):
            self.fail("range with a step")
        return "Integer", 1

    def add(self):
        return self.sums(self.mul, "+", "-")

    def mul(self):
        return self.sums(self.unary, "*", "/")

    def sums(self, below, *ops):
        v = below()
        while self.at("op", *ops):
            op = self.take()[1]
            v = self.join(self.number(v), self.number(below()))
            if op == "/":
                v = "Real", 0
        return v

    def unary(self):
        if self.at("op", "-", "+"):
            self.take()
            return self.number(self.unary())
        if self.peek()[0] == "num":
            return ("Integer" if self.take()[1].is_integer() else "Real"), 0
        return self.atom()

    def atom(self):
        if self.at("name", "true", "false"):
            self.take()
            return "Boolean", 0
        return super().atom()

    def brace(self):
        at = self.for_at()
        if at is not None:
            return self.rows(self.comprehension(at))
        if self.at("op", "}"):
            self.take()
            return "", 1
        v = self.expr()
        while self.at("op", ","):
            self.take()
            v = self.join(v, self.expr())
        if not self.at("op", "}"):
            self.fail("missing }")
        self.take()
        return self.rows((v[0], v[1] + 1))

    def rows(self, v):
        if v[1] > 2:
            self.fail("array literal nested past two dimensions")
        return v

    def elements(self, name, v):
        """An iterator runs over a vector. One of no elements has no value to take, so any will do: a whole number."""
        if v[1] != 1:
            self.fail("the iterator %s runs over %s" % (name, a_kind(v) if not v[1] else "a matrix"))
        return [(v[0] or "Integer", 0)]

    def built(self, out, n):
        """The type of a comprehension over `n` iterators from that of its element, which sits inside one list for each."""
        for _ in range(n):
            out, = out
        return out[0], out[1] + n

    def subscript(self, name):
        kind, dims = self.env[name]
        subs = self.subscripts(name)
        if len(subs) > dims:
            self.fail("a subscript of %s past its dimensions" % name)
        for s in subs:
            if s is not None and (s[0] not in ("", "Integer") or s[1] > 1):
                self.fail("%s as a subscript of %s, where a whole number is needed" % (a_kind(s), name))
            dims -= s is not None and not s[1]
        return kind, dims

    def reduce(self, name):
        a = self.args()
        if len(a) == 1 and a[0][1]:
            if not a[0][0] and name != "sum":
                self.fail("%s of no elements" % name)
            return self.number((a[0][0] or "Integer", 0))
        if len(a) != 2 or name == "sum":
            self.fail("%s takes an array%s" % (name, "" if name == "sum" else ", or two numbers"))
        return self.join(self.number(a[0]), self.number(a[1]))

    def matrix(self):
        v = self.expr()
        while self.at("op", ",", ";"):
            self.take()
            v = self.join(v, self.expr())
        if not self.at("op", "]"):
            self.fail("missing ]")
        self.take()
        if v[1]:
            self.fail("matrix literal element that is a list")
        return v[0], 2

    def fill(self):
        v, *ns = self.args()
        if len(ns) not in (1, 2):
            self.fail("fill takes two or three arguments")
        if v[1]:
            self.fail("fill of something other than a number, a Boolean or an enumeration item")
        for n in ns:
            self.whole(n)
        return v[0], len(ns)

    def size(self):
        self.take()
        k, name = self.take()
        if k != "name" or name not in self.env:
            self.fail("size takes the name of an array and 1 or 2")
        if not self.at("op", ","):
            self.fail("size takes two arguments, the second 1 or 2")
        self.take()
        d = self.peek()[1] if self.toks[self.i + 1:self.i + 2] == [("op", ")")] and self.peek()[0] == "num" else None
        self.whole(self.expr())
        if not self.at("op", ")"):
            self.fail("size takes two arguments, the second 1 or 2")
        self.take()
        if d is not None and d not in (1.0, 2.0) or self.env[name][1] < (d or 1):
            self.fail("size of %s in dimension %d, which has %d" % (name, d or 1, self.env[name][1]))
        return "Integer", 0


def type_of(src, types, item):
    """The type of an expression; CxfError when it has none. `types` maps a parameter to its type, and `item` a dotted
    name to its own."""
    return _Typer(src, types, item).parse()
