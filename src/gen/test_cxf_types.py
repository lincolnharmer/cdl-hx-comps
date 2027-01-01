#
# Copyright (c) 2026, kW Engineering
# Licensed under the Academic Free License version 3.0
#
"""The types of CDL expressions, held to the table of grammar cases both evaluators are held to."""
import json
import pathlib
import sys

import pytest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import cxf  # noqa: E402
import cxf_types  # noqa: E402

TABLE = json.loads((HERE.parent / "fan/cdlResolve/test/res/expression-cases.json").read_text(encoding="utf-8"))


def of_value(v):
    if isinstance(v, list):
        kinds = {of_value(x) for x in v}
        kind = next(iter(kinds)) if len(kinds) == 1 else ("Real", max((k[1] for k in kinds), default=0)) if kinds else ("", 0)
        return kind[0], kind[1] + 1
    return ("Boolean" if isinstance(v, bool) else "item" if isinstance(v, str) else "Integer" if float(v).is_integer() else "Real"), 0


def item(name):
    return ("item", 0) if name.startswith(TABLE["enumPrefix"]) else None


def case(src, env):
    return cxf_types.type_of(src, {k: of_value(v) for k, v in env.items()}, item)


@pytest.mark.parametrize("n", range(len(TABLE["accept"])))
def test_an_expression_has_the_type_of_its_value(n):
    """Wrong behaviour caught: a right expression refused, or one given a type its value does not have. A Real may come to a
    whole number, and an array of no elements does not show what its elements are."""
    c = TABLE["accept"][n]
    got, want = case(c["src"], c["env"]), of_value(c["want"])
    assert got[1] == want[1] and (got[0] == want[0] or not want[0] or (got[0], want[0]) == ("Real", "Integer")), (c["src"], got, want)


# What is wrong with these is a value, which a type does not show: a division by zero, a count under 0 or not whole, a
# range or an array too long, a number too large, rows of unequal length, a dimension or an element an array does not have
BY_VALUE = ("zero", "fill count", "range bounds", "more than", "too large", "unequal length", "in dimension 2", "has no element",
            "of no elements")


@pytest.mark.parametrize("n", range(len(TABLE["refuse"])))
def test_what_the_grammar_refuses_has_no_type(n):
    """Wrong behaviour caught: an expression outside the grammar, or one that mixes types, given a type."""
    c = TABLE["refuse"][n]
    with pytest.raises(cxf.CxfError) as e:
        cxf.evaluate(c["src"], c["env"], lambda n: n.rpartition(".")[2] if n.startswith(TABLE["enumPrefix"]) else None)
    try:
        case(c["src"], c["env"])
    except cxf.CxfError:
        return
    assert any(w in str(e.value) for w in BY_VALUE), (c["src"], str(e.value))


@pytest.mark.parametrize("src,want", [
    ("n/2", ("Real", 0)), ("if n > 100 then n/2 else n", ("Real", 0)), ("n + 1", ("Integer", 0)), ("n*x", ("Real", 0)), ("{1, x}", ("Real", 1)),
    ("if b then 1 else x", ("Real", 0)), ("size(v,1) - 1", ("Integer", 0)), ("fill(0, n, 2)", ("Integer", 2)), ("1:n", ("Integer", 1)),
    ("if (c) == T.C.a then 1 else 2", ("Integer", 0)), ("{}", ("", 1)), ("[1, 2; 3, x]", ("Real", 2)),
    ("m[n]", ("Integer", 1)), ("m[:,n]", ("Integer", 1)), ("m[1:n]", ("Integer", 2)), ("m[n,1]/2", ("Real", 0)), ("v[{1, n}]", ("Real", 1)),
    ("{i/2 for i in 1:n}", ("Real", 1)), ("{m[j,i] for i in 1:n, j in 1:n}", ("Integer", 2)), ("{x for x in 1:n}", ("Integer", 1)),
    ("{if i > 5 then v[i] else 0 for i in 1:n}", ("Real", 1)), ("{{i, x} for i in {}}", ("Real", 2)), ("sum({})", ("Integer", 0)),
    ("sum(m)", ("Integer", 0)), ("max(n, x)", ("Real", 0)), ("min(v)", ("Real", 0)), ("fill(c, n)", ("T.C", 1)), ("{size(m,k) for k in 1:2}", ("Integer", 1)), ("size(m,(2))", ("Integer", 0)), ("{c for i in 1:n}", ("T.C", 1))], ids=str)
def test_types_follow_modelica(src, want):
    """Wrong behaviour caught: a division read as an Integer, or a branch nobody takes left out."""
    env = {"n": ("Integer", 0), "x": ("Real", 0), "b": ("Boolean", 0), "v": ("Real", 1), "c": ("T.C", 0), "m": ("Integer", 2)}
    assert cxf_types.type_of(src, env, lambda n: (n.rpartition(".")[0], 0)) == want


@pytest.mark.parametrize("src,says", [
    ("if b and not b then true else 3", "a Boolean beside an Integer"), ("{1, if n > 5 then true else 2}", "a Boolean beside an Integer"),
    ("b == 1", "compares a Boolean with an Integer"), ("(c) == (T.H.a)", "compares an item of T.C with an item of T.H"),
    ("if b then T.C.a else T.H.a", "an item of T.C beside an item of T.H"), ("v + 1", "an array of Real where a number"),
    ("size(n,1)", "has 0"), ("not n", "where a Boolean is needed"),
    ("v[1/2]", "a Real as a subscript of v"), ("1:x", "a Real where a whole"), ("fill(0, n/2)", "a Real where a whole"),
    ("sum({k for k in x:x})", "a Real where a whole"), ("size(m,x)", "a Real where a whole"), ("v[b]", "a Boolean as a subscript"), ("v[{1:2, 1:2}]", "an array of Integer as a subscript"),
    ("v[1,n]", "past its dimensions"), ("n[1]", "past its dimensions"), ("{i for i in n}", "runs over an Integer"),
    ("{i for i in {{1}}}", "runs over a matrix"), ("{if n > 5 then true else i for i in 1:n}", "a Boolean beside an Integer"),
    ("{i for i in 1:n} + i", "where a number is needed"), ("sum({b for i in 1:n})", "a Boolean where a number"), ("sum(n)", "takes an array"),
    ("max(v, n)", "an array of Real where a number"), ("min({})", "no elements"), ("max(c, c)", "an item of T.C where a number"),
    ("{v[i] + b for i in 1:n}", "a Boolean where a number"), ("{{{i}} for i in 1:n}", "past two dimensions")], ids=str)
def test_types_that_do_not_go_together_are_named(src, says):
    """Wrong behaviour caught: a clash taken because it sits in a branch, a bracket or an element."""
    env = {"n": ("Integer", 0), "b": ("Boolean", 0), "v": ("Real", 1), "c": ("T.C", 0), "x": ("Real", 0), "m": ("Integer", 2)}
    with pytest.raises(cxf.CxfError, match=says):
        cxf_types.type_of(src, env, lambda n: (n.rpartition(".")[0], 0))
