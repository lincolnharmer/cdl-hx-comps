#
# Copyright (c) 2026, kW Engineering
# Licensed under the Academic Free License version 3.0
#
"""The CXF importer on files written here: what it takes, what it refuses, and what it says.

Each test names the wrong behaviour it catches. None needs MBL, modelica-json or a Haxall."""
import copy
import json
import os
import pathlib
import re
import socket
import sys

import pytest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import cxf_import as ci  # noqa: E402
import generate as g  # noqa: E402
import jsonld  # noqa: E402

CDL = "http://example.org#Buildings.Controls.OBC.CDL."
CTX = {"S231": "http://data.ashrae.org/S231#", "qudt": "http://qudt.org/schema/qudt/", "cdl": CDL, "x": "urn:x:",
       "note": "urn:note:"}
K = {"@id": "http://qudt.org/vocab/unit/K"}


def ref(n):
    return {"@id": "x:seq." + n}


def real(v):
    return {"@value": str(v), "@type": "http://www.w3.org/2001/XMLSchema#double"}


def doc():
    """u1 - u2 > 3 for `delay` seconds gives y: three blocks, four wires and a parameter, as flat nodes."""
    nodes = [
        {"@id": "x:seq", "@type": "S231:Block", "S231:hasInput": [ref("u1"), ref("u2")], "S231:hasOutput": [ref("y")],
         "S231:hasParameter": [ref("delay")], "S231:containsBlock": [ref("sub"), ref("hi"), ref("hold")]},
        {"@id": "x:seq.u1", "@type": "S231:RealInput", "S231:isConnectedTo": [ref("sub.u1")]},
        {"@id": "x:seq.u2", "@type": "S231:RealInput", "S231:isConnectedTo": [ref("sub.u2")]},
        {"@id": "x:seq.y", "@type": "S231:BooleanOutput"},
        {"@id": "x:seq.delay", "@type": "S231:Parameter", "S231:isOfDataType": {"@id": "S231:Real"}, "S231:value": real("60.0")},
        {"@id": "x:seq.sub", "@type": "cdl:Reals.Subtract", "S231:hasInput": [ref("sub.u1"), ref("sub.u2")],
         "S231:hasOutput": [ref("sub.y")]},
        {"@id": "x:seq.sub.u1", "@type": "S231:RealInput"},
        {"@id": "x:seq.sub.u2", "@type": "S231:RealInput"},
        {"@id": "x:seq.sub.y", "@type": "S231:RealOutput", "S231:isConnectedTo": [ref("hi.u")]},
        {"@id": "x:seq.hi", "@type": "cdl:Reals.GreaterThreshold", "S231:hasParameter": [ref("hi.t")],
         "S231:hasInput": [ref("hi.u")], "S231:hasOutput": [ref("hi.y")]},
        {"@id": "x:seq.hi.t", "@type": "S231:Parameter", "S231:value": real("3.0")},
        {"@id": "x:seq.hi.u", "@type": "S231:RealInput"},
        {"@id": "x:seq.hi.y", "@type": "S231:BooleanOutput", "S231:isConnectedTo": [ref("hold.u")]},
        {"@id": "x:seq.hold", "@type": "cdl:Logical.TrueDelay", "S231:hasParameter": [ref("hold.delayTime")],
         "S231:hasInput": [ref("hold.u")], "S231:hasOutput": [ref("hold.y")]},
        {"@id": "x:seq.hold.delayTime", "S231:value": "delay"},
        {"@id": "x:seq.hold.u", "@type": "S231:BooleanInput"},
        {"@id": "x:seq.hold.y", "@type": "S231:BooleanOutput", "S231:isConnectedTo": [ref("y")]}]
    return {"@context": dict(CTX), "@graph": nodes}


def node(d, name):
    return next(n for n in d["@graph"] if n["@id"] == ("x:seq." + name if name else "x:seq"))


def run(tmp_path, *docs, answers=None, lib="acme.rules"):
    """(the lib's files or None, the report) of documents given as Python objects or raw text."""
    paths = []
    for i, d in enumerate(docs):
        p = tmp_path / ("f%d.jsonld" % i)
        p.write_text(d if isinstance(d, str) else json.dumps(d, ensure_ascii=False), encoding="utf-8")
        paths.append(p)
    return ci.import_files(paths, lib, answers)


def taken(tmp_path, *docs, **kw):
    out, r = run(tmp_path, *docs, **kw)
    assert out is not None, (r["refused"], r["asked"])
    return out["sequences.xeto"], r


def refused(tmp_path, *docs, **kw):
    """The refusals of documents that must be refused, as one text."""
    try:
        out, r = run(tmp_path, *docs, **kw)
    except jsonld.JsonLdError as e:
        return str(e)
    assert out is None and r["refused"], r
    return "\n".join("%s: %s" % (x["at"], x["why"]) for x in r["refused"])


def specs(text):
    return re.findall(r"^(\w+): ", text, re.M)


def body(text):
    """A lib's specs without the comment that names the file and node."""
    return "\n".join(x for x in text.split("\n") if not x.startswith("//"))


# ---- what it writes ----

def test_every_block_wire_and_value_is_written(tmp_path):
    """Wrong behaviour caught: a block, wire or value read and not written."""
    text, r = taken(tmp_path, doc())
    assert specs(text) == ["Seq"]
    for line in ('inA: <link:"u1">', 'inB: <link:"u2">', 'inA: <link:"sub.out">', 'in: <link:"hi.out">', 'link:"hold.out"',
                 'cdlBind:{delayTime:"delay"}', "val: 3 }"):
        assert line in text, line
    s = r["sequences"][0]
    assert (len(s["blocks"]), s["wires"], s["inputs"], s["outputs"], s["parameters"]) == (3, 5, ["u1", "u2"], ["y"], ["delay"])
    assert r["outcome"] == "written" and not r["changed"]


def _nest(d):
    """The same graph with each node written inside the first node that refers to it."""
    by = {n["@id"]: copy.deepcopy(n) for n in d["@graph"]}
    done = set()

    def put(nid):
        done.add(nid)
        n = by[nid]
        for k, v in n.items():
            if k.startswith("S231:") and isinstance(v, list):
                n[k] = [put(x["@id"]) if x["@id"] in by and x["@id"] not in done else x for x in v]
        return n
    return dict({"@context": d["@context"]}, **put("x:seq"))


def _expand(d):
    full = lambda s: next((v + s[len(k) + 1:] for k, v in CTX.items() if s.startswith(k + ":")), s)  # noqa: E731

    def val(x):
        if isinstance(x, dict):
            return {k: full(v) if k in ("@id", "@type") else v for k, v in x.items()}
        return {"@value": x}
    return [{full(k) if k[0] != "@" else k: full(v) if k == "@id" else [full(v)] if k == "@type" else
             [val(x) for x in (v if isinstance(v, list) else [v])] for k, v in n.items()} for n in d["@graph"]]


def _vocab(d):
    """No prefix on any property, references as plain strings by their terms, and aliased keywords."""
    terms = {"id": "@id", "type": "@type", "x": CTX["x"], "@vocab": CTX["S231"], "cdl": CDL, "@base": "urn:x:seq",
             "isConnectedTo": {"@type": "@id"}, "containsBlock": {"@id": "containsBlock", "@type": "@id", "@container": "@set"}}
    out = []
    for n in d["@graph"]:
        m = {}
        for k, v in n.items():
            k = {"@id": "id", "@type": "type"}.get(k, k.replace("S231:", ""))
            m[k] = v.replace("S231:", "") if k == "type" else [x["@id"] for x in v] if k in ("isConnectedTo", "containsBlock") else v
        out.append(m)
    return {"@context": [terms], "@graph": out}


def _instance(d):
    """Every port and parameter under hasInstance, as modelica-json writes it."""
    for n in d["@graph"]:
        got = [x for p in ("hasInput", "hasOutput", "hasParameter") for x in n.get("S231:" + p, [])]
        if n["@id"] != "x:seq" and got:
            for p in ("hasInput", "hasOutput", "hasParameter"):
                n.pop("S231:" + p, None)
            n["S231:hasInstance"] = got
    return d


def _table62(d):
    return json.loads(json.dumps(d).replace("isConnectedTo", "connectedTo"))


@pytest.mark.parametrize("form", [_nest, _expand, _vocab, _instance, _table62, lambda d: [d], lambda d: json.loads(
    json.dumps(d).replace("x:seq", "http://tools.example/seq").replace("seq.", "seq/"))])
def test_every_form_of_one_graph_gives_one_lib(tmp_path, form):
    """Wrong behaviour caught: a form of JSON-LD, of ids or of port lists that reads as a different sequence."""
    want, _ = taken(tmp_path, doc())
    got, r = taken(tmp_path, form(doc()))
    assert body(got) == body(want) and r["sequences"][0]["wires"] == 5


def test_ids_that_say_nothing_take_their_names_from_labels(tmp_path):
    """Wrong behaviour caught: a file with opaque ids refused, or its blocks named after them."""
    d = doc()
    ids = {n["@id"]: ("_:b%d" if i % 2 else "urn:uuid:0000%d-aa") % i for i, n in enumerate(d["@graph"])}
    for n in d["@graph"]:
        n["S231:label"] = n["@id"].split(".")[-1].replace("x:", "")
    text = json.dumps(d)
    for a in sorted(ids, key=len, reverse=True):
        text = text.replace('"%s"' % a, '"%s"' % ids[a])
    got, _ = taken(tmp_path, text)
    assert body(got) == body(taken(tmp_path, doc())[0])


def test_a_backwards_wire_is_kept(tmp_path):
    """Wrong behaviour caught: a wire written from the input to the output that drives it dropped without a word."""
    d = doc()
    del node(d, "sub.y")["S231:isConnectedTo"]
    node(d, "hi.u")["S231:isConnectedTo"] = [ref("sub.y")]
    got, r = taken(tmp_path, d)
    assert body(got) == body(taken(tmp_path, doc())[0]) and r["sequences"][0]["wires"] == 5


def test_a_wire_given_from_both_ends_is_one_wire_and_is_told(tmp_path):
    """Wrong behaviour caught: the input counted as driven twice, or one of the two statements passed over."""
    d = doc()
    node(d, "hi.u")["S231:isConnectedTo"] = [ref("sub.y")]
    _, r = taken(tmp_path, d)
    assert r["sequences"][0]["wires"] == 5 and any("both its ends" in x["what"] for x in r["assumed"])


def test_two_classes_in_one_file_are_two_specs(tmp_path):
    """Wrong behaviour caught: a file of several composites refused, or a use of one in another lost."""
    d = doc()
    d["@graph"] += [
        {"@id": "x:top", "@type": "S231:Block", "S231:hasInput": [{"@id": "x:top.a"}], "S231:hasOutput": [{"@id": "x:top.b"}],
         "S231:containsBlock": [{"@id": "x:top.one"}]},
        {"@id": "x:top.a", "@type": "S231:RealInput", "S231:isConnectedTo": [{"@id": "x:top.one.u1"}, {"@id": "x:top.one.u2"}]},
        {"@id": "x:top.b", "@type": "S231:BooleanOutput"},
        {"@id": "x:top.one", "@type": "x:seq", "S231:hasInstance": [{"@id": "x:top.one.delay"}]},
        {"@id": "x:top.one.delay", "S231:value": 30},
        {"@id": "x:top.one.y", "S231:isConnectedTo": [{"@id": "x:top.b"}]}]
    text, r = taken(tmp_path, d)
    assert specs(text) == ["Seq", "Top"] and "one: acme.rules::Seq?" in text and 'cdlBind:{delay:"30"}' in text
    assert [s["wires"] for s in r["sequences"]] == [5, 3]
    # the same two classes from two files
    two = {"@context": CTX, "@graph": d["@graph"][-6:]}
    assert body(taken(tmp_path, doc(), two)[0]) == body(text)


def test_an_annotation_is_reported_on_its_port(tmp_path):
    """Wrong behaviour caught: the author's Brick class or unit, which helps a person bind the point, dropped."""
    d = doc()
    node(d, "u1")["note:point"] = json.dumps([{"payload": json.dumps({"class": "brick#Zone_Temp", "unit": "degC", "x": None})}])
    _, r = taken(tmp_path, d)
    assert [(x["at"], x["property"]) for x in r["annotations"]] == [("Seq.u1", "urn:note:point")]
    md = ci.report_md(r)
    assert "payload.class brick#Zone_Temp, payload.unit degC" in md


def test_a_rounded_number_is_told(tmp_path):
    """Wrong behaviour caught: a threshold changed at its thirteenth digit with no word, or one with more digits than a
    double holds."""
    d = doc()
    node(d, "hi.t")["S231:value"] = real("0.1234567890123456")
    node(d, "delay")["S231:value"] = real("0.10000000000000000000001")
    text, r = taken(tmp_path, d)
    assert "val: 0.123456789012 }" in text
    assert [(x["file"], x["why"]) for x in r["changed"]] == [
        ("0.10000000000000000000001", "a double holds no more digits"), ("0.1234567890123456", "rounded to 12 digits")]
    raw = json.dumps(doc()).replace(json.dumps(real("60.0")), "0.10000000000000000000001")
    assert "a double holds no more digits" in [x["why"] for x in taken(tmp_path, raw)[1]["changed"]]


def test_what_no_form_carries_is_listed_with_its_node(tmp_path):
    """Wrong behaviour caught: a picture, a display unit, a start value or a bound on a block's port dropped."""
    d = doc()
    node(d, "u1").update({"S231:graphics": "Placement()", "S231:displayUnit": "degF", "S231:start": 5})
    node(d, "sub.u1")["S231:min"] = 1
    node(d, "")["S231:translationSoftware"] = "tool"
    _, r = taken(tmp_path, d)
    assert {(p, x["id"].split("x:")[1]) for p, v in r["notKept"].items() for x in v} == {
        ("S231:graphics", "seq.u1"), ("S231:displayUnit", "seq.u1"), ("S231:start", "seq.u1"), ("S231:min", "seq.sub.u1"),
        ("S231:translationSoftware", "seq")}


def test_a_default_the_class_supplies_is_told(tmp_path):
    """Wrong behaviour caught: a parameter the file leaves out taken from the class with no word."""
    _, r = taken(tmp_path, doc())
    assert {x["at"] for x in r["assumed"]} >= {"Seq.hi.h", "Seq.hold.delayOnInit"}
    d = doc()
    node(d, "hold")["S231:hasParameter"] = []
    d["@graph"].remove(node(d, "hold.delayTime"))
    assert "hold leaves delayTime unbound" in refused(tmp_path, d)


# ---- what it refuses ----

def change(name, **kw):
    def f(d):
        node(d, name).update({k.replace("_", ":", 1): v for k, v in kw.items()})
    return f


def drop(name, prop):
    def f(d):
        del node(d, name)[prop]
    return f


def extra_parameter(d):
    node(d, "hi")["S231:hasParameter"].append(ref("hi.gain"))
    d["@graph"].append({"@id": "x:seq.hi.gain", "S231:value": 2})


def stray_block(d):
    d["@graph"].append({"@id": "x:lost", "@type": "cdl:Reals.Abs", "S231:hasInput": [{"@id": "x:lost.u"}]})


def feed_back(d):
    """hi.y -> hold.u becomes hold.u driven by an Or of hi.y and hold.y: a loop nothing cuts."""
    node(d, "")["S231:containsBlock"].append(ref("or1"))
    node(d, "hi.y")["S231:isConnectedTo"] = [ref("or1.u1")]
    node(d, "hold.y")["S231:isConnectedTo"].append(ref("or1.u2"))
    d["@graph"] += [{"@id": "x:seq.or1", "@type": "cdl:Logical.Or"}, {"@id": "x:seq.or1.y", "S231:isConnectedTo": [ref("hold.u")]}]


def inline(d):
    node(d, "sub")["S231:containsBlock"] = [ref("sub.inner")]
    d["@graph"].append({"@id": "x:seq.sub.inner", "@type": "cdl:Reals.Abs"})


@pytest.mark.parametrize("edit,says", [
    (extra_parameter, ["hi.gain", "names no parameter or connector of", "GreaterThreshold"]),
    (change("sub.y", S231_isConnectedTo=[ref("nowhere.u")]), ["seq.sub.y", "nowhere.u", "a node the files do not hold"]),
    (drop("sub.y", "S231:isConnectedTo"), ["nothing drives hi.u"]),
    (drop("hold.y", "S231:isConnectedTo"), ["nothing drives y"]),
    (change("hi", S231_frequency=5), ["seq.hi", "S231:frequency is not read: 5"]),
    (change("hi", S231_isReplaceable=True), ["S231:isReplaceable is not read"]),
    (change("hi", qudt_strange="a"), ["qudt:strange is not read"]),
    (change("hi", redeclare="x"), ["the key 'redeclare' has no meaning"]),
    (change("hi.t", S231_fixed=True), ["S231:fixed is not read"]),
    (change("sub", **{"@type": "cdl:Reals.Subtractor"}), ["seq.sub", "Reals.Subtractor, a class neither this repo nor the files"]),
    (change("sub", **{"@type": "cdl:Reals.Sources.CivilTime"}), ["CivilTime, which no component runs", "seconds"]),
    (change("sub", **{"@type": "http://example.org#CDL.Continuous.Subtract"}), ["Clause 7 names it", "CDL.Reals.Subtract"]),
    (change("sub.u1", **{"@type": "S231:BooleanInput"}), ["sub.u1", "S231:BooleanInput", "u1", "is a Real input"]),
    (change("u1", **{"@type": "S231:AnalogInput"}), ["S231:AnalogInput, which is not read"]),
    (change("u1", **{"@type": "S231:IntegerInput"}), ["the wire from u1 to sub.u1 joins a Integer to a Real"]),
    (change("u1", qudt_hasUnit={"@id": "http://qudt.org/vocab/unit/DEG_F"}), ["seq.u1", "DEG_F is not one that is read"]),
    (change("u1", S231_unit="furlong"), ["furlong is not one that is read"]),
    (change("u1", S231_unit="Pa", qudt_hasUnit=K), ["has two units, K and Pa"]),
    (change("hi.t", S231_value=real("abc")), ["abc", "is not a value that is read"]),
    (change("hi.t", S231_value=real("1e999")), ["no number a controller can hold"]),
    (change("hi.t", S231_value=True), ["True, which is no value of a Real"]),
    (change("hi.t", S231_value=[1, 2]), ["has 2 values, where one is read"]),
    (change("hi.t", S231_value="dely"), ["names dely, which is no parameter"]),
    (change("hi.t", S231_value="delay > 1"), ["is no value of a Real"]),
    (change("hi.t", S231_value="delay + "), ["in expression 'delay +'"]),
    (change("hi.t", S231_value="system(1)"), ["system"]),
    (change("hi.t", S231_value="Buildings.Nothing.at.all"), ["names Buildings.Nothing.at.all, which is no enumeration item"]),
    (change("hi.t", S231_value={"@value": "3", "@type": "urn:mytype"}), ["urn:mytype", "is not a value that is read"]),
    (change("hi", S231_isConditionalComponent=False, S231_conditionalExpression="delay > 1"), ["not conditional, and has the condition"]),
    (change("hi", S231_isArray=True), ["hi is an array with no size"]),
    (change("sub.u1", S231_isArray=True), ["is an array, and u1 of"]),
    (change("delay", S231_value="delay*2"), ["worked out from itself"]),
    (change("delay", S231_isOfDataType={"@id": "x:Kelvins"}), ["of type urn:x:Kelvins, which is no CDL type"]),
    (change("u2", S231_isConnectedTo=[ref("sub.u2"), ref("sub.u1")]), ["u1 and u2 drive sub.u1 at once"]),
    (change("sub.y", S231_isConnectedTo=[ref("hi.u"), ref("hi.y")]), ["connect(sub.y, hi.y) joins src to src"]),
    (stray_block, ["urn:x:lost", "belongs to no block of the files"]),
    (feed_back, ["the signal loop", "no Logical.Pre or Discrete.UnitDelay to cut it"]),
    (inline, ["holds blocks of its own where urn:x:seq uses it"]),
    (change("", S231_extends={"@id": "x:other"}), ["S231:extends is not read"]),
    (change("", S231_containsBlock=[ref("sub"), ref("hi"), ref("hold"), {"@id": "x:seq"}]), ["holds blocks of its own"]),
])
def test_refused_by_name(tmp_path, edit, says):
    """Wrong behaviour caught: any of these taken, dropped without a word, or answered with a crash."""
    d = doc()
    edit(d)
    got = refused(tmp_path, d)
    for s in says:
        assert s in got, got


def test_a_class_that_holds_itself_is_refused(tmp_path):
    """Wrong behaviour caught: two classes that hold each other followed without end."""
    def one(a, b):
        return [{"@id": "x:" + a, "@type": "S231:Block", "S231:containsBlock": [{"@id": "x:%s.i" % a}]}, {"@id": "x:%s.i" % a, "@type": "x:" + b}]
    assert "A holds B holds A" in refused(tmp_path, {"@context": CTX, "@graph": one("a", "b") + one("b", "a")})


def test_wires_into_some_elements_of_an_input_are_refused(tmp_path):
    """Wrong behaviour caught: an array input with one element left undriven."""
    d = doc()
    node(d, "")["S231:containsBlock"].append(ref("big"))
    d["@graph"] += [{"@id": "x:seq.big", "@type": "cdl:Reals.MultiMax", "S231:hasInstance": [ref("big.nin")]},
                    {"@id": "x:seq.big.nin", "S231:value": 3}]
    node(d, "u1")["S231:isConnectedTo"] += [ref("big.u%5B1%5D"), ref("big.u[2]")]
    assert "2 of the 3 elements of big.u are driven" in refused(tmp_path, d)
    node(d, "u1")["S231:isConnectedTo"].append(ref("big.u[3]"))
    assert 'u_3: <link:"u1">' in taken(tmp_path, d)[0]


# ---- what it asks ----

def test_a_kelvin_with_no_quantity_is_asked_for(tmp_path):
    """Wrong behaviour caught: a temperature read as a difference, or the other way round, which converts to the wrong
    number in Fahrenheit."""
    d = doc()
    node(d, "u1")["qudt:hasUnit"] = K
    out, r = run(tmp_path, d)
    assert out is None and [(a["kind"], a["key"]) for a in r["asked"]] == [("quantities", "Seq.u1")]
    assert '"Seq.u1": ""' in ci.report_md(r)
    for answer, meta in (("temperature", 'quantity:"temperature"'), ("difference", "cdlDelta")):
        text, r = taken(tmp_path, d, answers={"quantities": {"Seq.u1": answer}})
        assert meta in re.search(r"^  u1: .*$", text, re.M).group(0)
        assert any("from the answers file" in x["what"] for x in r["assumed"])
    assert "not temperature or difference" in refused(tmp_path, d, answers={"quantities": {"Seq.u1": "hot"}})
    node(d, "u1")["S231:displayUnit"] = "degC"
    assert 'quantity:"temperature"' in taken(tmp_path, d)[0]


def test_a_parameter_with_no_type_is_asked_for(tmp_path):
    """Wrong behaviour caught: an enumeration CXF leaves out guessed, or the whole file refused for it."""
    d = doc()
    del node(d, "delay")["S231:isOfDataType"]
    out, r = run(tmp_path, d)
    assert out is None and [(a["kind"], a["key"]) for a in r["asked"]] == [("types", "Seq.delay")]
    assert body(taken(tmp_path, d, answers={"types": {"Seq.delay": "Real"}})[0]) == body(taken(tmp_path, doc())[0])
    assert "no CDL type" in refused(tmp_path, d, answers={"types": {"Seq.delay": "Kelvins"}})
    node(d, "delay")["S231:value"] = CDL.split("#")[1] + "Types.SimpleController.PI"
    del node(d, "hold.delayTime")["S231:value"]
    node(d, "hold.delayTime")["S231:value"] = 5
    assert 'cdlType:"kw.cdl::TypesSimpleController"> "PI"' in taken(tmp_path, d)[0]


def test_a_condition_with_no_expression_is_asked_for(tmp_path):
    """Wrong behaviour caught: a block marked conditional written as one that is always there, and the word a converter
    leaves for a lost expression written as a condition no resolver can read."""
    d = doc()
    node(d, "hi")["S231:isConditionalComponent"] = True
    node(d, "hi")["S231:conditionalExpression"] = "undefined == undefined"
    for _ in range(2):
        out, r = run(tmp_path, d)
        assert out is None and [(a["kind"], a["key"]) for a in r["asked"]] == [("expressions", "Seq.hi")]
        text, _ = taken(tmp_path, d, answers={"expressions": {"Seq.hi": "delay > 1"}})
        assert 'cdlCondition:"delay > 1"' in text
        node(d, "hi").pop("S231:conditionalExpression", None)


def test_an_answer_to_nothing_is_refused(tmp_path):
    """Wrong behaviour caught: a misspelt answer passed over, so the question stays and nobody knows why."""
    assert "quantities.Seq.u9 answers nothing" in refused(tmp_path, doc(), answers={"quantities": {"Seq.u9": "temperature"}})


def test_answers_cannot_carry_xeto(tmp_path):
    """Wrong behaviour caught: an answer written into the lib unchecked."""
    d = doc()
    node(d, "hi")["S231:isConditionalComponent"] = True
    assert "outside the grammar" in refused(tmp_path, d, answers={"expressions": {"Seq.hi": 'true"> {}\nEvil: Dict'}})
    assert "gives no spec name" in refused(tmp_path, doc(), answers={"names": {"urn:x:seq": "Evil: Dict"}})


# ---- strangers ----

EVIL = 'a"> {}\n}\nEvil: sys::Dict { x: "1" }\n// '


@pytest.mark.parametrize("edit", [
    lambda d: node(d, "").update({"S231:description": EVIL}),
    lambda d: node(d, "sub").update({"S231:description": EVIL + "\u2028Evil: Dict\x85Evil: Dict\rEvil: Dict"}),
    lambda d: node(d, "u1").update({"note:x": EVIL, "S231:graphics": EVIL}),
    lambda d: node(d, "u1").update({"S231:label": EVIL}),
    lambda d: node(d, "").update({"S231:label": EVIL}),
])
def test_text_of_a_file_stays_text(tmp_path, edit):
    """Wrong behaviour caught: a description or a label that ends its comment or string and adds a spec."""
    d = doc()
    edit(d)
    out, r = run(tmp_path, d)
    assert out is not None, r["refused"]
    for text in out.values():
        assert not re.search(r"(?m)^\s*Evil", text) and not re.search("[\u2028\x85\r]", text)
    assert specs(out["sequences.xeto"]) == ["Seq"]
    assert strip(out["sequences.xeto"]) == strip(taken(tmp_path, doc())[0])


def strip(text):
    return [x for x in ci.strip_strings(text).split("\n") if x.strip()]


def test_a_message_keeps_its_text_inside_its_string(tmp_path):
    """Wrong behaviour caught: quotes, backslashes or a line break in a message closing the string, or lost from it."""
    d = doc()
    node(d, "")["S231:containsBlock"].append(ref("ass"))
    node(d, "hi.y")["S231:isConnectedTo"].append(ref("ass.u"))
    d["@graph"] += [{"@id": "x:seq.ass", "@type": "cdl:Utilities.Assert", "S231:hasInstance": [ref("ass.message")]},
                    {"@id": "x:seq.ass.message", "S231:value": 'It\'s \\ "bad"> {}\nEvil: Dict'}]
    text, _ = taken(tmp_path, d)
    line = next(x for x in text.split("\n") if x.strip().startswith("message:"))
    assert json.loads(line.split(": ", 1)[1]) == 'It\'s \\ "bad"> {}\nEvil: Dict'
    node(d, "ass.message")["S231:value"] = '"Modelica \\"text\\""'
    assert 'message: "Modelica \\"text\\""' in taken(tmp_path, d)[0]


def rename(d, old, new):
    return json.loads(json.dumps(d).replace("x:seq.%s" % old, "x:seq.%s" % json.dumps(new)[1:-1]))


@pytest.mark.parametrize("name,safe", [("links", "links_"), ("spec", "spec_"), ("2fast", "x2fast"), ("if", "if_"), ("zone-1 temp", "zone_1_temp"),
                                       ("é", None), ('a"> {} Evil', "a______Evil"), ("../../etc", None), ("_u", "x_u")])
def test_a_hostile_or_taken_name_is_made_safe_and_told(tmp_path, name, safe):
    """Wrong behaviour caught: a name that is Xeto, a slot every component has or a word of the grammar written as it is,
    or changed with no word."""
    d = doc()
    d["@graph"] = [{k: v for k, v in n.items()} for n in d["@graph"]]
    d = json.loads(json.dumps(d).replace('"x:seq.u1"', json.dumps("x:seq." + name)))
    try:
        out, r = run(tmp_path, d)
    except jsonld.JsonLdError:
        pytest.fail("a name is no reason to call the file broken")
    if safe is None:
        assert out is None or re.fullmatch(r"[A-Za-z]\w*", r["sequences"][0]["inputs"][0])
        return
    assert out is not None, r["refused"]
    assert r["sequences"][0]["inputs"][0] == safe and any(x["lib"] == safe for x in r["changed"])
    assert re.search(r'(?m)^  %s: hx' % re.escape(g.lower(safe)), out["sequences.xeto"])
    assert specs(out["sequences.xeto"]) == ["Seq"]


def test_names_that_meet_once_safe_are_refused(tmp_path):
    """Wrong behaviour caught: two members written as one slot."""
    d = json.loads(json.dumps(doc()).replace('"x:seq.u1"', '"x:seq.a-b"').replace('"x:seq.u2"', '"x:seq.a_b"'))
    assert "has the name a_b, which" in refused(tmp_path, d)
    d = json.loads(json.dumps(doc()).replace('"x:seq.u1"', '"x:seq.U2"'))
    assert "has the name u2, which" in refused(tmp_path, d)


def test_a_spec_cannot_stand_in_for_a_xeto_type(tmp_path):
    """Wrong behaviour caught: a class named Number, which every `Number?` slot of the lib would then mean."""
    d = json.loads(json.dumps(doc()).replace("x:seq", "x:number"))
    assert "a name Xeto's own types use" in refused(tmp_path, d)
    assert specs(taken(tmp_path, d, answers={"names": {"urn:x:number": "MyRule"}})[0]) == ["MyRule"]


def test_a_class_of_mbl_is_not_taken_for_mbls(tmp_path):
    """Wrong behaviour caught: a changed sequence that carries MBL's name written as if it were MBL's."""
    mbl = "Buildings.Controls.OBC.ASHRAE.G36.Generic.TimeSuppression"
    d = json.loads(json.dumps(doc()).replace("x:seq", "http://example.org#" + mbl))
    text, r = taken(tmp_path, d)
    assert 'cdlClass:"acme.rules.TimeSuppression"' in text and any("cannot check" in x["what"] for x in r["assumed"])
    d = json.loads(json.dumps(doc()).replace("x:seq", CDL + "Reals.Add"))
    assert "defines again a CDL elementary block" in refused(tmp_path, d)


@pytest.mark.parametrize("raw,says", [
    ("", "not JSON"), ("{", "not JSON"), ("[1]", "not a JSON-LD document"), ("null", "not a JSON-LD document"),
    ('{"a": 1, "a": 2}', "appears twice"), ('{"@id": "x:a", "http://x/p": NaN}', "NaN is not a JSON number"),
    ("[" * 100000, "nested too deep"), ('{"@context": {"a": {"@reverse": "b:c"}}}', "@reverse"),
    ('{"@context": "https://evil.example/ctx.jsonld", "@graph": []}', "nothing is fetched"),
    ('{"@context": {"a": "b:x", "b": "a:x"}}', "by itself"), ('{"@context": 5}', "a @context that is 5"),
    ('{"@graph": [{"@id": 5}]}', "an @id that is 5"), ('{"@graph": [{"@id": "x:a", "http://x/p": null}]}', "null"),
    ('{"@graph": [{"@id": "x:a", "http://x/p": "\\ud800"}]}', "surrogate"), ('{"@graph": [{"@id": "x:a", "@index": "q"}]}', "@index is not read"),
    ('{"@graph": [{"@id": "x:a", "http://x/p": 1}, {"@id": "x:a", "http://x/p": 2}]}', "given twice"),
    ('{"@graph": []}', "no composite block"), ('{"@graph": [{"@id": "x:a", "http://x/p": %s}]}' % ("9" * 5000), "a number of 5000 digits"),
])
def test_a_broken_file_is_refused_with_its_reason(tmp_path, raw, says):
    """Wrong behaviour caught: a crash, or half of a broken file read."""
    assert says in refused(tmp_path, raw)


def test_a_file_that_is_no_text_or_too_large_is_refused(tmp_path, monkeypatch):
    """Wrong behaviour caught: a directory, a binary or an endless file read into memory."""
    f = tmp_path / "b.jsonld"
    f.write_bytes(b"\xff\xfe\x00")
    for p, says in ((f, "not UTF-8"), (tmp_path, "not a regular file"), (tmp_path / "no", "no such file")):
        with pytest.raises(jsonld.JsonLdError, match=says):
            jsonld.read([p])
    monkeypatch.setattr(jsonld, "MAX_BYTES", 10)
    f.write_bytes(b'{"@graph": []}')
    with pytest.raises(jsonld.JsonLdError, match="larger than"):
        jsonld.read([f])


def test_nothing_opens_a_connection(tmp_path, monkeypatch):
    """Wrong behaviour caught: an IRI or a context in a file looked up."""
    def no(*a, **k):
        raise AssertionError("a connection was opened")
    monkeypatch.setattr(socket, "socket", no)
    monkeypatch.setattr(socket, "getaddrinfo", no)
    taken(tmp_path, doc())
    refused(tmp_path, {"@context": "http://example.org/x", "@graph": []})


def main(tmp_path, d, *args, lib="acme.rules", out=None):
    f = tmp_path / "in.jsonld"
    f.write_text(json.dumps(d), encoding="utf-8")
    return ci.main([str(f), "--lib", lib, "--out", str(out or tmp_path / "out")] + list(args))


def test_the_command_writes_a_lib_and_a_report_or_only_a_report(tmp_path, capsys):
    """Wrong behaviour caught: a half-written lib left after a refusal, an exit status of 0 on one, or an earlier lib
    written over."""
    out = tmp_path / "out"
    bad = doc()
    extra_parameter(bad)
    assert main(tmp_path, bad) == 1
    assert sorted(p.name for p in out.iterdir()) == ["acme.rules-import.json", "acme.rules-import.md"]
    assert json.loads((out / "acme.rules-import.json").read_text(encoding="utf-8"))["outcome"] == "refused"
    asks = doc()
    node(asks, "u1")["qudt:hasUnit"] = K
    assert main(tmp_path, asks) == 3
    answers = tmp_path / "a.json"
    answers.write_text('{"quantities": {"Seq.u1": "temperature"}}', encoding="utf-8")
    assert main(tmp_path, asks, "--answers", str(answers)) == 0
    assert sorted(p.name for p in out.iterdir()) == ["acme.rules", "acme.rules-import.json", "acme.rules-import.md"]
    assert sorted(p.name for p in (out / "acme.rules").iterdir()) == ["lib.xeto", "sequences.xeto"]
    before = (out / "acme.rules/sequences.xeto").read_bytes()
    assert main(tmp_path, doc()) == 2 and "already in" in capsys.readouterr().err
    assert (out / "acme.rules/sequences.xeto").read_bytes() == before


@pytest.mark.parametrize("lib", ["../evil", "/tmp/evil", "a/b", "Acme", "a..b", "a.", "", "kw.cdl", "kw.cdl.g36.ahu", "sys", "hx.comps", "a b",
                                 "a\n"])
def test_a_lib_name_cannot_leave_the_directory_or_hide_a_lib(tmp_path, lib):
    """Wrong behaviour caught: a lib written outside --out, or one that stands in for a platform lib."""
    assert main(tmp_path, doc(), lib=lib, out=tmp_path / "deep/out") == 2
    assert not (tmp_path / "deep").exists() or not any((tmp_path / "deep").rglob("*.xeto"))


@pytest.mark.skipif(not hasattr(os, "symlink") or os.name == "nt", reason="needs symbolic links")
def test_a_link_in_the_directory_is_never_followed(tmp_path):
    """Wrong behaviour caught: a report or lib written through a link to somewhere else."""
    out, prey = tmp_path / "out", tmp_path / "prey"
    out.mkdir()
    prey.write_text("mine", encoding="utf-8")
    (out / "acme.rules-import.md").symlink_to(prey)
    assert main(tmp_path, doc()) == 0 and prey.read_text(encoding="utf-8") == "mine"
    (out / "b.rules").symlink_to(tmp_path / "elsewhere")
    assert main(tmp_path, doc(), lib="b.rules") == 2 and not (tmp_path / "elsewhere").exists()


def test_the_lib_names_every_lib_it_uses(tmp_path):
    """Wrong behaviour caught: a lib that does not compile for a missing depend."""
    out, _ = run(tmp_path, doc())
    comp = {r["comp"].split("::")[0] for r in json.loads((HERE / "class-map.json").read_text(encoding="utf-8"))["classes"].values()
            if r["grade"] == "native"}
    assert set(re.findall(r'lib: "([^"]+)"', out["lib.xeto"])) == {"sys", "sys.comp", "kw.cdl"} | comp


def test_importing_leaves_the_generators_tables_as_a_fresh_start_finds_them(tmp_path):
    """Wrong behaviour caught: one import's classes known to the next."""
    taken(tmp_path, doc(), lib="one.lib")
    text, _ = taken(tmp_path, doc(), lib="two.lib")
    assert "one.lib" not in text and "one.lib.Seq" not in g.OTHER_SPECS


def rich():
    """doc() with one of most things a file can say."""
    d = doc()
    node(d, "u1").update({"S231:description": "Zone", "qudt:hasUnit": K, "S231:hasQuantityKind": "ThermodynamicTemperature",
                          "S231:min": 250, "S231:max": "delay*10", "note:brick": "Zone_Temp", "S231:graphics": "P"})
    node(d, "u2").update({"S231:isConditionalComponent": True, "S231:conditionalExpression": "delay > 1"})
    node(d, "delay").update({"S231:isFinal": True, "S231:accessSpecifier": "protected", "S231:unit": "s", "S231:min": 1})
    node(d, "sub").update({"S231:accessSpecifier": "protected", "S231:description": "d"})
    node(d, "hi.t").update({"S231:isFinal": True, "S231:description": "left out"})
    node(d, "sub.y")["qudt:hasUnit"] = {"@id": "http://qudt.org/vocab/unit/K"}
    return d


def test_no_statement_goes_without_a_trace(tmp_path):
    """Wrong behaviour caught: any property the importer reads past. Each statement of a file is taken out in turn, and the
    lib, the report or the verdict must change. The one exception says again what is said elsewhere: that a block's
    member is what its class has, and that what is listed as a parameter is one. Both are checked to agree."""
    def result(d):
        try:
            out, r = run(tmp_path, d)
        except jsonld.JsonLdError as e:
            return str(e)
        del r["files"]
        return json.dumps([out and [x for v in out.values() for x in v.split("\n") if "sha256" not in x], r])
    d = rich()
    base, silent = result(d), set()
    assert '"outcome": "written"' in base, base[-900:]
    for i, n in enumerate(d["@graph"]):
        for k in [k for k in n if k != "@id"]:
            vals = n[k] if isinstance(n[k], list) else [n[k]]
            for j in range(len(vals)):
                e = copy.deepcopy(d)
                left = vals[:j] + vals[j + 1:]
                e["@graph"][i].pop(k)
                if left:
                    e["@graph"][i][k] = left
                if result(e) == base:
                    silent.add((n["@id"] if n["@id"].count(".") < 2 else "member", k))
    assert silent == {("member", "@type"), ("x:seq.delay", "@type")}, silent
