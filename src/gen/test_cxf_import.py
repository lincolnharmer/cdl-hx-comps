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
    (change("u2", S231_isConnectedTo=[ref("sub.u2"), ref("sub.u1")]), ["u1 and u2 both drive sub.u1"]),
    (change("sub.y", S231_isConnectedTo=[ref("hi.u"), ref("hi.y")]), ["connect(sub.y, hi.y) joins src to src"]),
    (stray_block, ["urn:x:lost", "belongs to no block of the files"]),
    (feed_back, ["the signal loop", "no Logical.Pre or Discrete.UnitDelay to cut it, and no comparison of Reals"]),
    (inline, ["holds blocks of its own", "an elementary block"]),
    (change("", S231_extends={"@id": "x:other"}), ["S231:extends is not read"]),
    (change("", S231_containsBlock=[ref("sub"), ref("hi"), ref("hold"), {"@id": "x:seq"}]), ["holds itself"]),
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


@pytest.mark.parametrize("lib", ["../evil", "/tmp/evil", "a/b", "Acme", "a..b", "a.", "", "kw.cdl", "kw.cdl.g36.ahu", "sys", "hx.comps", "a b", "con", "aux.rules",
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


def readme_libs():
    """The libs the readme tells a person to enable."""
    text = (HERE.parents[1] / "readme.md").read_text(encoding="utf-8")
    return set(re.findall(r'"([a-z.]+)"', re.search(r"libAdd\(\[(.*?)\]\)", text, re.S).group(1)))


def test_the_lib_names_every_lib_it_uses(tmp_path):
    """Wrong behaviour caught: a lib that does not compile for a missing depend, or one that depends on a lib a person who
    followed the readme does not have."""
    out, _ = run(tmp_path, doc())
    depends = re.findall(r'lib: "([^"]+)"', out["lib.xeto"])
    assert depends == ["sys", "sys.comp", "hx.comps", "kw.cdl.comps", "kw.cdl"]
    used = set(re.findall(r"([a-z][a-z0-9_.]*)::", ci.strip_strings(out["sequences.xeto"])))
    assert used - {"acme.rules"} == {"hx.comps", "kw.cdl.comps", "kw.cdl"}
    assert set(depends) - {"sys", "sys.comp"} <= readme_libs()


def test_the_page_shows_what_the_tool_prints(tmp_path, capsys):
    """Wrong behaviour caught: the page's example left behind when the comps or the report change."""
    page = (HERE.parents[1] / "src/xeto/kw.cdl.doc/Import.md").read_text(encoding="utf-8")
    at = HERE.parents[1] / "validation/cxf-import"
    args = [str(at / "example.jsonld"), "--lib", "try.example", "--out", str(tmp_path)]
    blocks = re.findall(r"^```\n(.*?)^```", page, re.M | re.S)

    def shown(out):
        return "".join(out).replace(str(tmp_path) + os.sep, "imported/")
    for more, code in (([], 3), (["--answers", str(at / "example-answers.json")], 0)):
        assert ci.main(args + more) == code
        said = capsys.readouterr()
        got = shown((said.err, said.out))
        assert any(b.startswith("$ ") and b.split("\n", 1)[1] == got for b in blocks), got
    assert any(b.strip() == (at / "example-answers.json").read_text(encoding="utf-8").strip() for b in blocks)
    spec = (tmp_path / "try.example/sequences.xeto").read_text(encoding="utf-8").split("\n")
    part = next(b for b in blocks if b.startswith("Supply_air_high: ")).rstrip("\n").split("\n")
    left = iter(spec)
    assert all(line in left for line in part), [x for x in part if x not in spec]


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


# ---- what a review found: each was taken without a word, or ended in a crash, before it was mended ----

ENUM = "Buildings.Controls.OBC.ASHRAE.G36.Types."


def param(d, name, typ, value=None, **kw):
    node(d, "")["S231:hasParameter"].append(ref(name))
    n = {"@id": "x:seq." + name, "@type": "S231:Parameter", "S231:isOfDataType": {"@id": typ if ":" in typ else "S231:" + typ}}
    if value is not None:
        n["S231:value"] = value
    n.update({k.replace("_", ":", 1): v for k, v in kw.items()})
    d["@graph"].append(n)
    return n


def block(d, name, cls, binds=None, **kw):
    node(d, "")["S231:containsBlock"].append(ref(name))
    d["@graph"].append(dict({"@id": "x:seq." + name, "@type": cls if cls[:2] == "x:" else "cdl:" + cls,
                             "S231:hasInstance": [ref("%s.%s" % (name, k)) for k in binds or {}]},
                            **{k.replace("_", ":", 1): v for k, v in kw.items()}))
    for k, v in (binds or {}).items():
        d["@graph"].append({"@id": "x:seq.%s.%s" % (name, k), "S231:value": v})


def vector(d, name, size, **kw):
    node(d, "")["S231:hasInput"].append(ref(name))
    d["@graph"].append(dict({"@id": "x:seq." + name, "@type": "S231:RealInput", "S231:isArray": True, "S231:sizeOfDimensions": size},
                            **{k.replace("_", ":", 1): v for k, v in kw.items()}))


def outer(d, binds, wires=("u1", "u2"), **kw):
    """A class that uses doc()'s class once, with values for its parameters."""
    d["@graph"] += [{"@id": "x:top", "@type": "S231:Block", "S231:hasInput": [{"@id": "x:top.a"}], "S231:containsBlock": [{"@id": "x:top.one"}]},
                    {"@id": "x:top.a", "@type": "S231:RealInput", "S231:isConnectedTo": [{"@id": "x:top.one." + w} for w in wires]},
                    {"@id": "x:top.one", "@type": "x:seq", "S231:hasInstance": [{"@id": "x:top.one." + k} for k in binds]}]
    d["@graph"] += [dict({"@id": "x:top.one." + k, "S231:value": v}, **kw) for k, v in binds.items()]


@pytest.mark.parametrize("value,text", [(2e15, "2000000000000000"), (-1e15, "-1000000000000000"), (1e20, "1e20"), (1.5e-9, "1.5e-09")])
def test_a_large_number_is_one_xeto_reads(tmp_path, value, text):
    """Wrong behaviour caught: `1e+20`, which the xeto compiler does not read as a number."""
    d = doc()
    node(d, "hi.t")["S231:value"] = value
    assert "val: %s }" % text in taken(tmp_path, d)[0]
    d = doc()
    param(d, "n", "Integer", 10 ** 15)
    assert 'cdlType:"Integer"> "1000000000000000"' in taken(tmp_path, d)[0]
    d = doc()
    param(d, "n", "Integer", 10 ** 18)
    assert "more digits" in refused(tmp_path, d)


def chain(n):
    """n classes, each using the next, the outermost listed first."""
    out = []
    for i in range(n):
        out.append({"@id": "x:c%d" % i, "@type": "S231:Block", "S231:containsBlock": [{"@id": "x:c%d.i" % i}]})
        out.append({"@id": "x:c%d.i" % i, "@type": "x:c%d" % (i + 1) if i < n - 1 else "cdl:Reals.Sources.Constant",
                    "S231:hasInstance": [] if i < n - 1 else [{"@id": "x:c%d.i.k" % i}]})
    return {"@context": CTX, "@graph": out + [{"@id": "x:c%d.i.k" % (n - 1), "S231:value": 1}]}


def setv(name, v):
    return lambda d: node(d, name).update({"S231:value": v})


@pytest.mark.parametrize("edit,says", [
    (setv("hi.t", "(" * 300 + "1" + ")" * 300), "nested too deep"), (setv("hi.t", "-" * 5000 + "1"), "nested too deep"),
    (setv("hi.t", "fill(1, 1e999)"), "1e999"), (setv("hi.t", "1:1e999"), "1e999"),
    (lambda d: param(d, "v", "Real", "fill(1, 1000000000000)", S231_isArray=True, S231_sizeOfDimensions="(3)"), "more than"),
    (lambda d: param(d, "v", "Real", "1:1000000000000", S231_isArray=True, S231_sizeOfDimensions="(3)"), "more than"),
    (lambda d: d["@context"].update({"@base": "http://["}) or d["@graph"].append({"@id": "rel"}), "no IRI"),
    (lambda d: (block(d, "b", "Reals.Abs", S231_isArray=True, S231_sizeOfDimensions="(300000000)"),
                node(d, "u1")["S231:isConnectedTo"].append(ref("b[1].u"))), "300000000"),
])
def test_a_small_file_cannot_crash_or_fill_the_memory(tmp_path, edit, says):
    """Wrong behaviour caught: an exception of Python's own, or a process the system has to stop."""
    d = doc()
    edit(d)
    assert says in refused(tmp_path, d)


def test_more_small_files_that_ended_in_a_crash(tmp_path):
    """Wrong behaviour caught: a tiny exponent, a deep annotation, a tab in a message or a long chain of classes that ends in
    a traceback."""
    assert "1e-9999999999999999999" in refused(tmp_path, json.dumps(doc()).replace(json.dumps(real("60.0")), "1e-9999999999999999999"))
    d = doc()
    node(d, "u1")["note:x"] = "[" * 3000 + "]" * 3000
    ci.report_md(taken(tmp_path, d)[1])
    d = doc()
    block(d, "ass", "Utilities.Assert", {"message": "a\tb"})
    node(d, "hi.y")["S231:isConnectedTo"].append(ref("ass.u"))
    assert 'message: "a\\tb"' in taken(tmp_path, d)[0]
    assert "deep" in refused(tmp_path, chain(1500))
    assert len(taken(tmp_path, chain(20))[1]["sequences"]) == 20


def test_work_does_not_explode_with_the_size_of_a_file(tmp_path):
    """Wrong behaviour caught: a guard that triples at each level of nesting, and defaults that name each other in a row
    tried again for each."""
    import time
    n, out = 14, []
    for i in range(n):
        c = "x:c%d" % i
        out += [{"@id": c, "@type": "S231:Block", "S231:hasParameter": [{"@id": c + ".f"}, {"@id": c + ".h"}], "S231:hasInput": [{"@id": c + ".u"}],
                 "S231:containsBlock": [{"@id": c + ".i"}]},
                {"@id": c + ".f", "@type": "S231:Parameter", "S231:isOfDataType": {"@id": "S231:Boolean"}, "S231:value": True},
                {"@id": c + ".h", "@type": "S231:Parameter", "S231:isOfDataType": {"@id": "S231:Real"}, "S231:value": 1},
                {"@id": c + ".u", "@type": "S231:RealInput", "S231:isConnectedTo": [{"@id": c + ".i.u"}]}]
        last = i == n - 1
        out += [dict({"@id": c + ".i", "@type": "cdl:Reals.GreaterThreshold" if last else "x:c%d" % (i + 1)},
                     **({"S231:isConditionalComponent": True, "S231:conditionalExpression": "f"} if last else {})),
                {"@id": c + ".i.h", "S231:value": "h"}]
        out[-2]["S231:hasInstance"] = [{"@id": c + ".i.h"}] + ([] if last else [{"@id": c + ".i.f"}])
        out += [] if last else [{"@id": c + ".i.f", "S231:value": "f or f or f"}]
    t = time.monotonic()
    text, _ = taken(tmp_path, {"@context": CTX, "@graph": out})
    assert len(text) < 1_000_000
    d = doc()
    for i in range(1500):
        param(d, "p%d" % i, "Real", "p%d + 1" % (i + 1) if i < 1499 else 1)
    taken(tmp_path, d)
    assert time.monotonic() - t < 30


def multimax(d, nin, wires, src="v"):
    block(d, "big", "Reals.MultiMax", {"nin": nin})
    node(d, src)["S231:isConnectedTo"] = [ref("big.u" + w) for w in wires] if src != "u1" else node(d, src)["S231:isConnectedTo"] + [
        ref("big.u" + w) for w in wires]


def _v3(d):
    vector(d, "v", "(3)")
    multimax(d, 2, [""])


def _vn(d):
    param(d, "n", "Integer", 3)
    vector(d, "v", "(n)")
    multimax(d, "n+1", [""])


def _mixed(d):
    vector(d, "v", "(2)")
    multimax(d, 2, [""])
    node(d, "u1")["S231:isConnectedTo"].append(ref("big.u[1]"))


def _past(d):
    vector(d, "v", "(2)")
    multimax(d, 3, [""], src="u1") if False else block(d, "a", "Reals.Abs")
    d["@graph"].append({"@id": "x:seq.v[9]", "S231:isConnectedTo": [ref("a.u")]})


def _each(d):
    block(d, "a", "Reals.GreaterThreshold", {"t": "{1,2,3}"}, S231_isArray=True, S231_sizeOfDimensions="(2)")
    vector(d, "v", "(2)", S231_isConnectedTo=[ref("a.u")])


def _sum(d):
    vector(d, "v", "(3)", S231_isConnectedTo=[ref("s.u")])
    block(d, "s", "Reals.MultiSum", {"nin": 3, "k": "{1,2}"})


@pytest.mark.parametrize("edit,says", [
    (_v3, "size"), (_vn, "size"), (_mixed, "whole"), (_past, "v[9]"), (_each, "size"), (_sum, "size"),
    (lambda d: multimax(d, 3, ["[1]", "[2]", "[7]"], src="u1"), "elements of big.u"),
    (lambda d: multimax(d, 2, ["[0]", "[1]"], src="u1"), "elements of big.u"),
    (lambda d: param(d, "k", "Real", "{1,2}", S231_isArray=True, S231_sizeOfDimensions="(3)"), "size"),
    (lambda d: param(d, "k", "Real", "{1,2}", S231_isArray=True, S231_sizeOfDimensions="(3,2)"), "size"),
    (lambda d: vector(d, "v", "(-1)"), "size"), (lambda d: vector(d, "v", "(2.5)"), "size"),
    (lambda d: vector(d, "v", "(3)", S231_numberDimensions="1"), "numberDimensions"),
])
def test_sizes_that_disagree_are_refused(tmp_path, edit, says):
    """Wrong behaviour caught: arrays of two sizes joined, an element past the end or left out, or an array fed both whole and
    by element."""
    d = doc()
    edit(d)
    assert says in refused(tmp_path, d)


def _two_guards(d):
    del node(d, "delay")["S231:value"]
    cond = {"S231_isConditionalComponent": True, "S231_conditionalExpression": "delay > 1"}
    change("hi", **cond)(d)
    block(d, "c", "Logical.Sources.Constant", {"k": True}, **cond)
    d["@graph"].append({"@id": "x:seq.c.y", "S231:isConnectedTo": [ref("hold.u")]})


def _switched_off_inside(d):
    change("u2", S231_isConditionalComponent=True, S231_conditionalExpression="delay > 1")(d)
    outer(d, {"delay": 0})


@pytest.mark.parametrize("edit,says", [
    (lambda d: param(d, "n", "Integer", "2.5"), "whole"), (lambda d: (param(d, "n", "Integer", 3), param(d, "m", "Integer", "n/2")), "whole"),
    (lambda d: (param(d, "n", "Integer", 3), outer(d, {"delay": 5, "n": "5/2"})), "whole"),
    (lambda d: param(d, "k", "Integer", "{1,2.5}", S231_isArray=True, S231_sizeOfDimensions="(2)"), "whole"),
    (lambda d: (param(d, "f", "Boolean", True), setv("hi.t", "if f then 3 else true")(d)), "an Integer beside a Boolean"),
    (setv("hi.t", "if delay > 0 then 3 else false"), "an Integer beside a Boolean"),
    (lambda d: param(d, "k", "Real", "{1,true}", S231_isArray=True, S231_sizeOfDimensions="(2)"), "an Integer beside a Boolean"),
    (lambda d: change("hi", S231_isConditionalComponent=True, S231_conditionalExpression="true == 1")(d), "compares"),
    (lambda d: (param(d, "c", "cdl:Types.SimpleController", CDL.split("#")[1] + "Types.SimpleController.PI"),
                change("hi", S231_isConditionalComponent=True, S231_conditionalExpression="c == 1")(d)), "compares"),
    (lambda d: (param(d, "c", "http://example.org#" + ENUM + "CoolingCoil", ENUM + "CoolingCoil.WaterBased"),
                change("hi", S231_isConditionalComponent=True, S231_conditionalExpression="c == " + ENUM + "HeatingCoil.WaterBased")(d)), "HeatingCoil"),
    (lambda d: param(d, "c", "http://example.org#" + ENUM + "CoolingCoil", ENUM + "HeatingCoil.WaterBased"), "HeatingCoil"),
    (setv("hi.t", {"@id": "http://t/otherclass/delay"}), "reference"), (setv("hi.t", {"@id": "urn:other:3"}), "reference"),
    (setv("hi.t", []), "S231:value is empty"),
    (lambda d: (node(d, "").update({"S231:hasConstant": [ref("cc")]}), setv("hi.t", "cc")(d), d["@graph"].append(
        {"@id": "x:seq.cc", "@type": "S231:Constant", "S231:isOfDataType": {"@id": "S231:Real"}})), "constant with no value"),
    (change("u1", S231_unit="m3/s", S231_isConnectedTo=[ref("sub.u1")]), None),
    (change("u1", S231_unit="Pa", S231_quantity="ThermodynamicTemperature"), "ThermodynamicTemperature"),
    (change("y", S231_unit="Pa"), "a Boolean"),
    (lambda d: (change("u1", S231_unit="Pa")(d), change("sub.u1", S231_unit="m3/s")(d)), "joins Pa to"),
    (lambda d: (change("u1", S231_unit="K", S231_quantity="ThermodynamicTemperature")(d), outer(d, {}, ["u1"]),
                next(n for n in d["@graph"] if n["@id"] == "x:top.a").update({"S231:unit": "K", "S231:quantity": "TemperatureDifference"})),
     "joins a temperature difference to a temperature"),
    (change("delay", S231_min=100, S231_max=50), "min"), (change("delay", S231_min=100), "under its min"),
    (lambda d: node(d, "").update({"S231:hasParameter": [ref("delay")]}) or block(d, "g", "Reals.GreaterThreshold", {"h": -1}) or
     node(d, "u1")["S231:isConnectedTo"].append(ref("g.u")), "under its min"), (lambda d: (change("delay", S231_min=40)(d), outer(d, {"delay": 30})), "under"),
    (change("u1", S231_min=5, S231_max=-5), "min"),
    (_switched_off_inside, "nothing drives sub.u2"), (_two_guards, "both"),
    (lambda d: (change("delay", S231_isFinal=True)(d), outer(d, {"delay": 30})), "final"),
    (lambda d: (change("delay", S231_accessSpecifier="protected")(d), outer(d, {"delay": 30})), "protected"),
    (change("sub.u1", S231_isConnectedTo=[ref("sub.u1")]), "itself"),
    (setv("delay", {"@value": "-5", "@type": "http://www.w3.org/2001/XMLSchema#positiveInteger"}), "positiveInteger"),
    (setv("delay", {"@value": "5000", "@type": "http://www.w3.org/2001/XMLSchema#byte"}), "byte"),
    (change("u1", qudt_hasUnit={"@id": "http://evil.example/my/PA"}), "evil.example"),
    (lambda d: d["@graph"].append({"@id": "x:lost", "@type": "cdl:Types.SimpleController", "S231:value": 5}), "no item"),
    (lambda d: d["@graph"].append({"@id": CDL + "Types.SimpleController.PI", "@type": "cdl:Types.SimpleController", "S231:value": 5}), "S231:value is not read"),
    (lambda d: d["@graph"].append({"@id": CDL + "Types.SimpleController.NOPE", "@type": "cdl:Types.SimpleController"}), "NOPE"),
])
def test_a_sequence_that_cannot_be_right_is_refused(tmp_path, edit, says):
    """Wrong behaviour caught: each of these written as if it made sense."""
    d = doc()
    edit(d)
    if says is None:
        taken(tmp_path, d)
    else:
        assert says in refused(tmp_path, d)


def test_what_cannot_be_judged_is_told(tmp_path):
    """Wrong behaviour caught: two sources whose conditions no default settles, a class under a stranger's address read as
    CDL's, a language tag, an annotation's type or a rounded element, with no word of any."""
    d = doc()
    _two_guards(d)
    node(d, "c")["S231:conditionalExpression"] = "delay < 0"
    assert any("cannot be told" in x["what"] for x in taken(tmp_path, d)[1]["assumed"])
    d = doc()
    node(d, "sub")["@type"] = "http://evil.example/mylib#CDL.Reals.Subtract"
    assert any("evil.example" in x["what"] for x in taken(tmp_path, d)[1]["assumed"])
    d = doc()
    node(d, "u1").update({"S231:description": {"@value": "Zone", "@language": "en"}, "note:x": {"@value": "5", "@type": "urn:unit:degC"}})
    r = taken(tmp_path, d)[1]
    assert any(x["text"] == "en" for x in r["remarks"]) and "urn:unit:degC" in r["annotations"][0]["value"][0]
    d = doc()
    block(d, "a", "Reals.GreaterThreshold", {"t": "{0.1234567890123456,2}"}, S231_isArray=True, S231_sizeOfDimensions="(2)")
    node(d, "u1")["S231:isConnectedTo"] += [ref("a[1].u"), ref("a[2].u")]
    assert [x["file"] for x in taken(tmp_path, d)[1]["changed"]] == ["0.1234567890123456"]


def test_a_blank_node_belongs_to_its_file(tmp_path):
    """Wrong behaviour caught: a name one file chose meeting the name the reader gives another file's node."""
    d = doc()
    d["@graph"].append({"@id": "_:file2.a", "note:x": "1"})
    assert "one the reader gives" in refused(tmp_path, d)


def test_the_report_makes_no_live_link(tmp_path):
    """Wrong behaviour caught: an address from a file that a reader of the report can click, or an empty code span."""
    d = doc()
    node(d, "sub")["@type"] = "https://evil.example/login"
    node(d, "u1")["note:x"] = " "
    md = ci.report_md(run(tmp_path, d)[1])
    assert "`https://evil.example/login`" in md and not re.search(r"(?<!`)https://", md)
    assert "``" not in ci.report_md(taken(tmp_path, {"@context": CTX, "@graph": doc()["@graph"] + [{"@id": "x:z", "note:x": " "}]})[1])


def test_a_report_that_cannot_land_stops_the_run_before_it_writes(tmp_path):
    """Wrong behaviour caught: one report of two written, saying a lib is there that is not."""
    (tmp_path / "out/acme.rules-import.md").mkdir(parents=True)
    assert main(tmp_path, doc()) == 2
    assert [p.name for p in (tmp_path / "out").iterdir()] == ["acme.rules-import.md"]


def test_a_spec_named_pragma_is_refused(tmp_path):
    """Wrong behaviour caught: a name the xeto compiler keeps for itself."""
    assert "Xeto's own" in refused(tmp_path, json.loads(json.dumps(doc()).replace("x:seq", "x:pragma")))


# ---- a composite written in place, inside the block that uses it ----

def nested(typ="S231:Block", delay="wait", wait=30):
    """doc()'s class written in place as the block `one` of a class Top, which sets its delay from a parameter of its own."""
    d = json.loads(json.dumps(doc()).replace("x:seq", "x:top.one"))
    one = next(n for n in d["@graph"] if n["@id"] == "x:top.one")
    one["@type"] = typ
    at(d, "top.one.delay")["S231:value"] = delay
    at(d, "top.one.y")["S231:isConnectedTo"] = [{"@id": "x:top.b"}]
    d["@graph"] += [
        {"@id": "x:top", "@type": "S231:Block", "S231:hasInput": [{"@id": "x:top.a"}], "S231:hasOutput": [{"@id": "x:top.b"}],
         "S231:hasParameter": [{"@id": "x:top.wait"}], "S231:containsBlock": [{"@id": "x:top.one"}]},
        {"@id": "x:top.a", "@type": "S231:RealInput", "S231:isConnectedTo": [{"@id": "x:top.one.u1"}, {"@id": "x:top.one.u2"}]},
        {"@id": "x:top.b", "@type": "S231:BooleanOutput"},
        {"@id": "x:top.wait", "@type": "S231:Parameter", "S231:isOfDataType": {"@id": "S231:Real"}, "S231:value": wait}]
    return d


def at(d, name):
    return next(n for n in d["@graph"] if n["@id"] == "x:" + name)


def apart(has_default=False):
    """The same two classes, each a class of its own."""
    d = nested()
    top = d["@graph"][-4:]
    one = json.loads(json.dumps(doc()).replace("x:seq", "x:Top_one"))
    if not has_default:
        del at(one, "Top_one.delay")["S231:value"]
    top += [{"@id": "x:top.one", "@type": "x:Top_one", "S231:hasInstance": [] if has_default else [{"@id": "x:top.one.delay"}]},
            {"@id": "x:top.one.y", "S231:isConnectedTo": [{"@id": "x:top.b"}]}]
    if not has_default:
        top += [{"@id": "x:top.one.delay", "S231:value": "wait"}]
    return {"@context": CTX, "@graph": top + one["@graph"]}


@pytest.mark.parametrize("typ", ["S231:Block", "x:Vendor.Thing", "http://example.org#Buildings.Controls.OBC.ASHRAE.G36.Generic.TimeSuppression"],
                         ids=["block", "vendor", "mbl"])
def test_a_block_written_in_place_is_a_class_of_its_own(tmp_path, typ):
    """Wrong behaviour caught: a block, wire or value of a nested composite lost, put in the wrong class, or its value read among
    the wrong class's parameters; and a class it says it is taken for it."""
    text, r = taken(tmp_path, nested(typ))
    assert body(text) == body(taken(tmp_path, apart())[0]) and sorted(specs(text)) == ["Top", "Top_one"]
    assert 'cdlBind:{delay:"wait"}' in text
    assert {s["spec"]: (len(s["blocks"]), s["wires"]) for s in r["sequences"]} == {"Top": (1, 3), "Top_one": (3, 5)}
    said = " ".join(x["what"] for x in r["assumed"] if x["at"] == "urn:x:top.one")
    assert "written in place" in said and ("not compared" in said) == (typ != "S231:Block")


def test_a_value_of_a_nested_block_that_names_nothing_outside_is_its_own_default(tmp_path):
    """Wrong behaviour caught: a number, or a value worked out from the nested block's own parameters, looked for outside."""
    assert body(taken(tmp_path, nested(delay=real("60.0")))[0]) == body(taken(tmp_path, apart(True))[0])
    d = nested(delay="2*n")
    at(d, "top.one")["S231:hasParameter"].append({"@id": "x:top.one.n"})
    d["@graph"].append({"@id": "x:top.one.n", "@type": "S231:Parameter", "S231:isOfDataType": {"@id": "S231:Real"}, "S231:value": 4})
    text, _ = taken(tmp_path, d)
    assert 'delay: Number? <cdlParam, cdlName:"delay", cdlType:"Real"' in text and "2*n" in text.replace(" ", "") and "cdlBind:{delay:\"wait" not in text


def test_what_is_said_of_a_nested_block_itself_stays_with_the_block(tmp_path):
    """Wrong behaviour caught: a condition or a size of the block read as its class's, and a final value of one forgotten."""
    d = nested()
    at(d, "top.one").update({"S231:isConditionalComponent": True, "S231:conditionalExpression": "wait > 1"})
    at(d, "top.one.delay")["S231:isFinal"] = True
    text, _ = taken(tmp_path, d)
    assert 'cdlCondition:"wait > 1"' in next(x for x in text.split("\n") if x.startswith("  one: "))
    assert "cdlFinal" in text or "final" in text
    d = nested()
    at(d, "top.one").update({"S231:isArray": True, "S231:sizeOfDimensions": "(2)"})
    assert "joins 0 dimensions to 1" in refused(tmp_path, d)


def test_blocks_nest_two_deep_and_twice(tmp_path):
    """Wrong behaviour caught: a nested block inside a nested one lost, or two of one name taken for each other."""
    d = nested()
    at(d, "top.one")["S231:containsBlock"].append({"@id": "x:top.one.two"})
    at(d, "top.one.u1")["S231:isConnectedTo"].append({"@id": "x:top.one.two.u"})
    d["@graph"] += [{"@id": "x:top.one.two", "@type": "x:V.Two", "S231:hasInput": [{"@id": "x:top.one.two.u"}], "S231:hasConstant": [
                        {"@id": "x:top.one.two.g"}], "S231:containsBlock": [{"@id": "x:top.one.two.m"}]},
                    {"@id": "x:top.one.two.g", "@type": "S231:Constant", "S231:isOfDataType": {"@id": "S231:Real"}, "S231:value": "delay + 1"},
                    {"@id": "x:top.one.two.u", "@type": "S231:RealInput", "S231:isConnectedTo": [{"@id": "x:top.one.two.m.u"}]},
                    {"@id": "x:top.one.two.m", "@type": "cdl:Reals.MultiplyByParameter", "S231:hasParameter": [{"@id": "x:top.one.two.m.k"}]},
                    {"@id": "x:top.one.two.m.k", "S231:value": "g"}]
    text, r = taken(tmp_path, d)
    assert sorted(specs(text)) == ["Top", "Top_one", "Top_one_two"] and 'cdlBind:{g:"delay + 1"}' in text
    assert sum(s["wires"] for s in r["sequences"]) == 3 + 6 + 1
    # a constant whose value comes from outside is a parameter: the resolver gives no value to one that is protected
    g_line = re.search(r"(?m)^  g: .*$", text).group(0)
    assert "cdlProtected" not in g_line, g_line


def test_a_wire_between_two_ports_of_a_nested_block_is_read_by_its_direction(tmp_path):
    """Wrong behaviour caught: an input passed straight to an output inside a block read as its output fed back outside, or the
    other way round."""
    d = nested()
    at(d, "top.one")["S231:hasOutput"].append({"@id": "x:top.one.z"})
    d["@graph"].append({"@id": "x:top.one.z", "@type": "S231:RealOutput"})
    at(d, "top.one.u1")["S231:isConnectedTo"].append({"@id": "x:top.one.z"})
    text, r = taken(tmp_path, d)
    assert re.search(r'(?m)^  z: .*link:"u1"', text) and any("inside the block" in x["what"] for x in r["assumed"])
    # stated from its far end: outside, u1 would have two drivers and z none, so it is the same wire
    at(d, "top.one.u1")["S231:isConnectedTo"].pop()
    at(d, "top.one.z")["S231:isConnectedTo"] = [{"@id": "x:top.one.u1"}]
    assert body(taken(tmp_path, d)[0]) == body(text)


def _both(d):
    at(d, "top.one")["S231:hasParameter"].append({"@id": "x:top.one.wait"})
    d["@graph"].append({"@id": "x:top.one.wait", "@type": "S231:Parameter", "S231:isOfDataType": {"@id": "S231:Real"}, "S231:value": 1})


@pytest.mark.parametrize("edit,says", [
    (_both, "could mean"), (lambda d: at(d, "top.one.delay").update({"S231:value": "nix"}), "names nix, which is no parameter"),
    (lambda d: at(d, "top.one.hi.t").update({"S231:value": "wait"}), "names wait, which is no parameter"),
    (lambda d: at(d, "top.a")["S231:isConnectedTo"].append({"@id": "x:top.one.sub.u1"}), "leaves its class"),
    (lambda d: at(d, "top.one").update({"@type": "cdl:Reals.Abs"}), "an elementary block"),
    (lambda d: at(d, "top.one").update({"@type": "S231:RealInput"}), "S231:RealInput"),
    (lambda d: at(d, "top.one").pop("@type"), "missing"),
    (lambda d: d["@graph"].extend(json.loads(json.dumps(doc()))["@graph"]) or at(d, "top.one").update({"@type": "x:seq"}), "which the files define"),
    (lambda d: at(d, "top")["S231:containsBlock"].append({"@id": "x:top.one.sub"}), "listed by two blocks"),
    (lambda d: at(d, "top.one")["S231:containsBlock"].append({"@id": "x:top"}), "holds itself"),
    (lambda d: at(d, "top.one")["S231:containsBlock"].append({"@id": "x:top.one"}), "listed by two blocks"),
    (lambda d: at(d, "top.a")["S231:isConnectedTo"].pop(), "nothing drives one.u2"),
    (lambda d: at(d, "top.one.sub.y").pop("S231:isConnectedTo"), "nothing drives hi.u"),
    (lambda d: at(d, "top.one.u1").update({"S231:isArray": True, "S231:sizeOfDimensions": "(3)"}), "dimensions"),
    (lambda d: at(d, "top.one.delay").update({"S231:min": 40}), "under its min"),
    (lambda d: at(d, "top.one").update({"S231:isReplaceable": True}), "S231:isReplaceable is not read"),
], ids=["both", "neither", "inner_reads_outer", "through_the_wall", "elementary", "port", "untyped", "defined_twice", "shared", "ring", "itself",
        "undriven_outside", "undriven_inside", "dims", "min", "property"])
def test_a_nested_block_is_held_to_every_check(tmp_path, edit, says):
    """Wrong behaviour caught: each of these taken because the block that holds it is written in place."""
    d = nested()
    edit(d)
    assert says in refused(tmp_path, d)


# ---- what real converters write that is right ----

MODES = {"@id": "http://example.org#" + ENUM + "OperationModes"}


def _mode(d, **kw):
    block(d, "mode", "Integers.Sources.Constant", {"k": ENUM + "OperationModes.warmUp"})
    at(d, "seq.mode.k").update(kw)
    block(d, "conv", "Conversions.IntegerToReal")
    d["@graph"] += [{"@id": "x:seq.mode.y", "S231:isConnectedTo": [ref("conv.u")]}, {"@id": "x:seq.conv.y", "S231:isConnectedTo": [ref("sub.u1")]}]
    node(d, "")["S231:hasInput"].remove(ref("u1"))
    d["@graph"].remove(node(d, "u1"))


def test_a_package_of_whole_number_constants_is_an_integer_type(tmp_path):
    """Wrong behaviour caught: Guideline 36's operation modes, which are named whole numbers, refused as the type of an Integer
    parameter or connector; and the same type taken for a Real."""
    plain_mode, typed = doc(), doc()
    _mode(plain_mode)
    _mode(typed, **{"S231:isOfDataType": MODES})
    assert body(taken(tmp_path, typed)[0]) == body(taken(tmp_path, plain_mode)[0])
    d = doc()
    n = param(d, "m", "Integer", ENUM + "OperationModes.warmUp")
    n["S231:isOfDataType"] = MODES
    assert 'cdlType:"Integer"' in re.search(r"(?m)^  m: .*$", taken(tmp_path, d)[0]).group(0)
    for typ, ok in (("Integer", True), ("Real", False)):
        d = doc()
        node(d, "")["S231:hasInput"].append(ref("uMod"))
        d["@graph"].append({"@id": "x:seq.uMod", "@type": "S231:%sInput" % typ, "S231:isOfDataType": MODES})
        assert (run(tmp_path, d)[0] is not None) == ok
    d = doc()
    node(d, "hi.t")["S231:isOfDataType"] = MODES
    assert "OperationModes, and t of" in refused(tmp_path, d)


@pytest.mark.parametrize("given,read", [("!f", "not f"), ("! f and delay > 1", "(not f) and delay > 1"), ("f or !f", "f or (not f)")],
                         ids=["alone", "first", "last"])
def test_an_exclamation_mark_is_not(tmp_path, given, read):
    """Wrong behaviour caught: a converter's `!have_x` refused, or read so wide that it denies what comes after it."""
    d = doc()
    param(d, "f", "Boolean", False)
    change("hi", S231_isConditionalComponent=True, S231_conditionalExpression=given)(d)
    text, r = taken(tmp_path, d)
    assert 'cdlCondition:"%s"' % read in text and any("is read as" in x["what"] for x in r["assumed"])
    change("hi", S231_conditionalExpression="delay != 1")(d)
    assert "outside the grammar" in refused(tmp_path, d)

# ---- what a second review found ----

TRUE = {"@value": "true", "@type": "http://www.w3.org/2001/XMLSchema#boolean"}


def arr(s):
    return {"S231_isArray": True, "S231_sizeOfDimensions": s}


def cond(c):
    return {"S231_isConditionalComponent": True, "S231_conditionalExpression": c}


def wire(d, a, *bs):
    n = next((n for n in d["@graph"] if n["@id"] == "x:seq." + a), None)
    if n is None:
        n = {"@id": "x:seq." + a}
        d["@graph"].append(n)
    n["S231:isConnectedTo"] = n.get("S231:isConnectedTo", []) + [ref(b) for b in bs]


def output(d, name, t="Real", **kw):
    node(d, "")["S231:hasOutput"].append(ref(name))
    d["@graph"].append(dict({"@id": "x:seq." + name, "@type": "S231:%sOutput" % t}, **{k.replace("_", ":", 1): v for k, v in kw.items()}))


def top_param(d, name, typ, value=None, **kw):
    at(d, "top").setdefault("S231:hasParameter", []).append({"@id": "x:top." + name})
    n = dict({"@id": "x:top." + name, "@type": "S231:Parameter", "S231:isOfDataType": {"@id": "S231:" + typ}}, **kw)
    if value is not None:
        n["S231:value"] = value
    d["@graph"].append(n)


def verdict(tmp_path, edit):
    """(outcome, refusals, what was assumed beyond a class's own defaults)."""
    d = doc()
    edit(d)
    out, r = run(tmp_path, d)
    return r["outcome"], r["refused"], [x for x in r["assumed"] if "class's default is" not in x["what"]]


def right(tmp_path, edit):
    o, why, _ = verdict(tmp_path, edit)
    assert o == "written", why


def wrong(tmp_path, edit, word_is_enough=False):
    o, _, told = verdict(tmp_path, edit)
    assert o == "refused" or word_is_enough and told, "accepted without a word"


def _sub_output(d, f):
    param(d, "f", "Boolean", True)
    change("y", **cond("f"))(d)
    change("hold", **cond("f"))(d)
    outer(d, {"f": f})
    at(d, "top")["S231:hasOutput"] = [{"@id": "x:top.z"}]
    d["@graph"] += [{"@id": "x:top.z", "@type": "S231:BooleanOutput"}, {"@id": "x:top.one.y", "S231:isConnectedTo": [{"@id": "x:top.z"}]}]


def test_two_used_classes_whose_outputs_exclude_each_other(tmp_path):
    def edit(d):
        _sub_output(d, False)
        at(d, "top")["S231:containsBlock"].append({"@id": "x:top.two"})
        d["@graph"] += [{"@id": "x:top.two", "@type": "x:seq", "S231:hasInstance": [{"@id": "x:top.two.f"}]},
                        {"@id": "x:top.two.f", "S231:value": True}, {"@id": "x:top.two.y", "S231:isConnectedTo": [{"@id": "x:top.z"}]}]
        at(d, "top.a")["S231:isConnectedTo"] += [{"@id": "x:top.two.u1"}, {"@id": "x:top.two.u2"}]
    right(tmp_path, edit)


def test_an_output_its_class_switches_off_drives_nothing(tmp_path):
    wrong(tmp_path, lambda d: _sub_output(d, False))


# ---- zero-size arrays ----

def _nin0(d):
    block(d, "s", "Reals.MultiSum", {"nin": 0})
    output(d, "z")
    wire(d, "s.y", "z")


def _nin_default(d):
    block(d, "s", "Logical.MultiAnd")
    output(d, "z", "Boolean")
    wire(d, "s.y", "z")


def _vec0(d):
    param(d, "n", "Integer", 0)
    block(d, "s", "Reals.Abs", **arr("(n)"))


def _nested0(d):
    param(d, "n", "Integer", 2)
    vector(d, "v", "(n)")
    block(d, "s", "Reals.MultiSum", {"nin": "n"})
    wire(d, "v", "s.u")
    outer(d, {"n": 0})


@pytest.mark.parametrize("edit", [_nin0, _nin_default, _vec0, lambda d: output(d, "z", **arr("(0)")), _nested0])
def test_an_array_of_no_elements_needs_no_driver(tmp_path, edit):
    right(tmp_path, edit)


# ---- wires to elements ----

def _elements(first, second):
    def edit(d):
        param(d, "f", "Boolean", True)
        param(d, "g", "Boolean", True)
        block(d, "m", "Reals.MultiMax", {"nin": 2})
        wire(d, "u1", "m.u[2]")
        for n, c in (("c1", first), ("c2", second)):
            if c:
                block(d, n, "Reals.Sources.Constant", {"k": 1}, **cond(c))
                wire(d, n + ".y", "m.u[1]")
    return edit


def test_two_live_drivers_of_one_element(tmp_path):
    wrong(tmp_path, _elements("f", "g"))


def test_two_drivers_of_one_element_under_one_condition(tmp_path):
    wrong(tmp_path, _elements("not f", "not f"))


def test_an_element_whose_only_driver_is_switched_off(tmp_path):
    wrong(tmp_path, _elements("not f", None))


def test_exclusive_drivers_of_one_element_stay_right(tmp_path):
    right(tmp_path, _elements("f", "not f"))        # passes today; guards the fix


@pytest.mark.parametrize("cls,binds,ends", [("Reals.MultiMax", {"nin": 2}, ["[1]", "[01]"]), ("Reals.MultiMax", {"nin": 2}, ["[1]", "[ 1]"]),
                                            ("Reals.MatrixMax", {"nRow": 2, "nCol": 2}, ["[1,1]", "[1,2]", "[2,1]", "[1, 1]"])])
def test_one_element_spelled_two_ways(tmp_path, cls, binds, ends):
    def edit(d):
        block(d, "m", cls, binds)
        wire(d, "u1", *["m.u" + e for e in ends])
    wrong(tmp_path, edit)


# ---- a flag with a data type, as rdflib and PyLD write one ----

def _flag_array(d):
    param(d, "k", "Real", "{1,2}", S231_isArray=TRUE, S231_sizeOfDimensions="(2)")
    param(d, "n", "Integer", "size(k,1)")


def _flag_passed(d):
    param(d, "k", "Real", "{1,2}", S231_isArray=TRUE, S231_sizeOfDimensions="(2)")
    outer(d, {"k": "{3,4}"})


@pytest.mark.parametrize("edit", [_flag_array, _flag_passed])
def test_a_typed_true_marks_an_array(tmp_path, edit):
    right(tmp_path, edit)


@pytest.mark.parametrize("kw", [{"S231_isFinal": TRUE}, {"S231_accessSpecifier": {"@value": "protected", "@type": "http://www.w3.org/2001/XMLSchema#" + "string"}}])
def test_a_typed_flag_keeps_a_parameter_final_or_protected(tmp_path, kw):
    wrong(tmp_path, lambda d: (change("delay", **kw)(d), outer(d, {"delay": 30})))


# ---- types that four samples do not see ----

def _ab(text):
    return lambda d: (param(d, "a", "Boolean", False), param(d, "b", "Boolean", False), setv("hi.t", text)(d))


@pytest.mark.parametrize("edit", [
    _ab("if a and b then true else 3"), setv("hi.t", "if delay > 1000 then true else 3"),
    lambda d: param(d, "k", "Real", "{1, if delay > 500 then true else 2}", **arr("(2)")),
    lambda d: param(d, "n", "Integer", "delay"), lambda d: block(d, "c", "Integers.Sources.Constant", {"k": "delay"}),
    lambda d: (param(d, "n", "Integer", 4), param(d, "m", "Integer", "n/2")),
    lambda d: (param(d, "n", "Integer", 3), param(d, "m", "Integer", "if n > 100 then n/2 else n"))])
def test_a_value_of_the_wrong_type(tmp_path, edit):
    wrong(tmp_path, edit)


def _fill(size, text, n, m=None):
    def edit(d):
        param(d, "n", "Integer", n)
        if m is not None:
            param(d, "m", "Integer", m)
        param(d, "k", "Real", text, **arr(size))
    return edit


@pytest.mark.parametrize("edit", [_fill("(n-m)", "fill(1,n-m)", 5, 2), _fill("(2)", "fill(1,n-10)", 12)])
def test_an_expression_right_at_its_own_values_only(tmp_path, edit):
    right(tmp_path, edit)


# ---- what no default settles must be told ----

def _unsettled_wire(d):
    param(d, "n", "Integer")
    vector(d, "v", "(n)")
    block(d, "m", "Reals.MultiMax", {"nin": "n+1"})
    wire(d, "v", "m.u")


def _unsettled_elements(d):
    param(d, "n", "Integer")
    block(d, "m", "Reals.MultiMax", {"nin": "n"})
    wire(d, "u1", "m.u[1]")


def _unsettled_output(d):
    param(d, "f", "Boolean")
    param(d, "g", "Boolean")
    output(d, "z", "Boolean", **cond("f"))
    block(d, "c", "Logical.Sources.Constant", {"k": True}, **cond("g"))
    wire(d, "c.y", "z")


def _one_bound_unsettled(d):
    param(d, "m", "Real")
    change("delay", S231_min=100, S231_max="m")(d)


def _per_element_inside(d):
    param(d, "hh", "Real", 10)
    node(d, "hi")["S231:hasParameter"].append(ref("hi.h"))
    d["@graph"].append({"@id": "x:seq.hi.h", "S231:value": "hh-5"})
    outer(d, {"hh": "{6,1}"})
    for i in ("top.one", "top.a"):
        at(d, i).update({"S231:isArray": True, "S231:sizeOfDimensions": "(2)"})


@pytest.mark.parametrize("edit", [_unsettled_wire, _unsettled_elements, _unsettled_output, lambda d: (param(d, "n", "Integer"), param(
    d, "k", "Real", "{1,2}", **arr("(n)"))), _per_element_inside])
def test_what_cannot_be_judged_is_told(tmp_path, edit):
    wrong(tmp_path, edit, word_is_enough=True)


def test_a_settled_bound_holds_when_the_other_is_not(tmp_path):
    wrong(tmp_path, _one_bound_unsettled)


# ---- two drivers the defaults keep apart ----

def _second_driver(own, other):
    def edit(d):
        param(d, "f", "Boolean", False)
        param(d, "g", "Boolean", True)
        if own:
            change("hi", **cond(own))(d)
        block(d, "c", "Logical.Sources.Constant", {"k": True}, **cond(other))
        wire(d, "c.y", "hold.u")
    return edit


@pytest.mark.parametrize("own", [None, "g"])
def test_two_drivers_that_other_values_bring_together_are_told(tmp_path, own):
    wrong(tmp_path, _second_driver(own, "f"), word_is_enough=True)


# ---- units ----

def _unit_given_to_class_port(d):
    change("u1", S231_unit="Pa")(d)
    outer(d, {})
    at(d, "top.one")["S231:hasInstance"].append({"@id": "x:top.one.u1"})
    d["@graph"].append({"@id": "x:top.one.u1", "S231:unit": "s"})


def _unit_given_to_class_param(d):
    change("delay", S231_unit="s")(d)
    outer(d, {"delay": 5})
    at(d, "top.one.delay")["S231:unit"] = "Pa"


def _unit_of_a_parameter_passed(d):
    change("delay", S231_unit="s")(d)
    outer(d, {"delay": "p"})
    top_param(d, "p", "Real", 5, **{"S231:unit": "Pa"})


@pytest.mark.parametrize("edit", [_unit_given_to_class_port, _unit_given_to_class_param, _unit_of_a_parameter_passed, change("delay", S231_unit="Pa"),
                                  change("u1", S231_unit="Pa", S231_quantity="Power"), change("y", S231_quantity="ThermodynamicTemperature")])
def test_units_that_contradict(tmp_path, edit):
    wrong(tmp_path, edit, word_is_enough=True)


def test_an_empty_unit_is_no_unit(tmp_path):
    right(tmp_path, change("u1", S231_unit="", S231_quantity=""))


# ---- more right files refused ----

def test_a_bound_for_each_element(tmp_path):
    right(tmp_path, lambda d: param(d, "k", "Real", "{1,2}", **arr("(2)"), S231_min="fill(0,2)"))


def test_an_array_of_open_size(tmp_path):
    right(tmp_path, lambda d: param(d, "k", "Real", "{1,2}", **arr("(:)")))


def test_a_condition_in_brackets(tmp_path):
    right(tmp_path, lambda d: (param(d, "c", "http://example.org#" + ENUM + "CoolingCoil", ENUM + "CoolingCoil.WaterBased"), param(
        d, "h", "http://example.org#" + ENUM + "HeatingCoil", "if (c) == %sCoolingCoil.WaterBased then %sHeatingCoil.WaterBased else %sHeatingCoil.None"
        % (ENUM, ENUM, ENUM))))


def test_a_comparison_in_brackets_still_clashes(tmp_path):
    wrong(tmp_path, lambda d: (param(d, "c", "http://example.org#" + ENUM + "CoolingCoil", ENUM + "CoolingCoil.WaterBased"), change(
        "hi", **cond("(c) == (" + ENUM + "HeatingCoil.WaterBased)"))(d)))


def test_whole_and_by_element_under_conditions_that_exclude(tmp_path):
    def edit(d):
        param(d, "f", "Boolean", True)
        block(d, "m", "Reals.MultiMax", {"nin": 2})
        vector(d, "v", "(2)", **cond("f"))
        wire(d, "v", "m.u")
        block(d, "c", "Reals.Sources.Constant", {"k": 1}, **cond("not f"))
        wire(d, "c.y", "m.u[1]", "m.u[2]")
    right(tmp_path, edit)


def _out_elements(d):
    output(d, "z", **arr("(2)"))
    wire(d, "u1", "z[1]")
    wire(d, "u2", "z[2]")


def _sized_by_parameter(d):
    param(d, "n", "Integer", 2)
    block(d, "a", "Reals.Abs", **arr("(n)"))
    wire(d, "u1", "a[1].u", "a[2].u")


@pytest.mark.parametrize("edit", [_out_elements, _sized_by_parameter])
def test_plain_cdl_that_no_generated_form_carries_is_read_or_named_on_the_page(tmp_path, edit):
    o, why, _ = verdict(tmp_path, edit)
    page = (HERE.parents[1] / "src/xeto/kw.cdl.doc/Import.md").read_text(encoding="utf-8")
    assert o == "written" or re.search(r"element of (an|the) output|size .*whole number written out", page), why


def test_an_unused_block_needs_no_value_its_class_leaves_open(tmp_path):
    def edit(d):
        del node(d, "delay")["S231:value"]
        outer(d, {})
        at(d, "top.one").update({"S231:isConditionalComponent": True, "S231:conditionalExpression": "false"})
    right(tmp_path, edit)


# ---- what its second pass found, on blocks written in place ----

ROWS = {"S231:isArray": True, "S231:numberDimensions": 2, "S231:sizeOfDimensions": "(2,3)"}
TWO = {"S231:isArray": True, "S231:sizeOfDimensions": "(2)"}


def add(d, owner, kind, name, **kw):
    """A parameter or port `name` of the block `owner`."""
    at(d, owner).setdefault("S231:has" + kind, []).append({"@id": "x:%s.%s" % (owner, name)})
    d["@graph"].append(dict({"@id": "x:%s.%s" % (owner, name)}, **{k.replace("_", ":", 1): v for k, v in kw.items()}))


def par(d, owner, name, typ, value):
    add(d, owner, "Parameter", name, S231_isOfDataType={"@id": "S231:" + typ}, S231_value=value)
    at(d, "%s.%s" % (owner, name))["@type"] = "S231:Parameter"


def wired(d, a, *bs):
    n = next((n for n in d["@graph"] if n["@id"] == "x:" + a), None)
    if n is None:
        n = {"@id": "x:" + a}
        d["@graph"].append(n)
    n["S231:isConnectedTo"] = n.get("S231:isConnectedTo", []) + [{"@id": "x:" + b} for b in bs]


def sub(d, owner, name, cls, **binds):
    at(d, owner)["S231:containsBlock"].append({"@id": "x:%s.%s" % (owner, name)})
    d["@graph"].append({"@id": "x:%s.%s" % (owner, name), "@type": "cdl:" + cls, "S231:hasInstance": [
        {"@id": "x:%s.%s.%s" % (owner, name, k)} for k in binds]})
    d["@graph"] += [{"@id": "x:%s.%s.%s" % (owner, name, k), "S231:value": v} for k, v in binds.items()]


def reads(tmp_path, d, answers=None):
    out, r = run(tmp_path, d, answers=answers)
    assert out is not None, (r["refused"], r["asked"])
    return out["sequences.xeto"]


@pytest.mark.parametrize("kw", [{"S231_accessSpecifier": "protected"}, {"S231_isFinal": True}])
def test_a_protected_or_final_array_parameter(tmp_path, kw):
    d = doc()
    param(d, "k", "Real", "{1,2}", **arr("(2)"), **kw)
    reads(tmp_path, d)


def test_a_parameter_passed_under_its_own_name(tmp_path):
    d = nested(delay="delay")
    par(d, "top", "delay", "Real", 7)
    assert 'cdlBind:{delay:"delay"}' in reads(tmp_path, d)


def test_not_written_as_a_bang_in_a_nested_value(tmp_path):
    d = nested()
    par(d, "top", "f", "Boolean", True)
    par(d, "top.one", "g", "Boolean", "!f")
    reads(tmp_path, d)


def test_an_answer_may_name_the_parameters_around_a_nested_block(tmp_path):
    reads(tmp_path, nested(delay="undefined"), {"expressions": {"Top_one.delay": "wait"}})


@pytest.mark.parametrize("value", ["{5,6}", {"@list": [5, 6]}, "fill(5,2)"])
def test_a_value_for_each_element_of_a_nested_block(tmp_path, value):
    d = nested(delay=value)
    for n in ("top.one", "top.a", "top.b"):
        at(d, n).update(TWO)
    reads(tmp_path, d)


def test_an_array_of_open_size_given_whole_to_a_vectorized_block(tmp_path):
    d = doc()
    param(d, "k", "Real", "{1,1}", **arr("(:)"))
    block(d, "s", "Reals.MultiSum", {"nin": 2, "k": "k"})
    wired(d, "seq.u1", "seq.s.u[1]", "seq.s.u[2]")
    outer(d, {"k": "{3,4}"})
    at(d, "top.one").update(TWO)
    at(d, "top.a").update(TWO)
    reads(tmp_path, d)


def test_a_unit_that_clashes_with_the_parameter_around_a_nested_block(tmp_path):
    d = nested()
    at(d, "top.one.delay")["S231:unit"] = "s"
    at(d, "top.wait")["S231:unit"] = "Pa"
    assert run(tmp_path, d)[0] is None


def test_a_unit_that_clashes_with_a_default(tmp_path):
    d = doc()
    change("delay", S231_unit="s", S231_value="q")(d)
    param(d, "q", "Real", 3, S231_unit="Pa")
    assert run(tmp_path, d)[0] is None


def test_a_loop_around_a_nested_block_stated_at_its_input(tmp_path):
    def build(back):
        d = nested()
        add(d, "top.one", "Input", "fb", **{"@type": "S231:RealInput"})
        add(d, "top.one", "Output", "z", **{"@type": "S231:RealOutput"})
        sub(d, "top.one", "ud", "Discrete.UnitDelay", samplePeriod=1)
        sub(d, "top.one", "ab", "Reals.Abs")
        wired(d, "top.one.u1", "top.one.ud.u")
        wired(d, "top.one.ud.y", "top.one.z")
        wired(d, "top.one.fb", "top.one.ab.u")
        wired(d, *(("top.one.fb", "top.one.z") if back else ("top.one.z", "top.one.fb")))
        return d
    lines = lambda t: [x for x in t.split("\n") if x[:2] != "//"]  # noqa: E731
    assert lines(reads(tmp_path, build(True))) == lines(reads(tmp_path, build(False)))


@pytest.mark.parametrize("typ,value,kw", [("cdl:Types.SimpleController", CDL.split("#")[1] + "Types.SimpleController.PI", {}), ("Real", "2*3", {})])
def test_a_protected_value_repeated_as_text(tmp_path, typ, value, kw):
    d = doc()
    param(d, "c", typ, value, S231_accessSpecifier="protected", **kw)
    outer(d, {"c": value})
    reads(tmp_path, d)


def test_two_drivers_other_values_bring_together_through_a_used_class(tmp_path):
    d = doc()
    param(d, "f", "Boolean", True)
    for n in ("y", "hold"):
        change(n, S231_isConditionalComponent=True, S231_conditionalExpression="f")(d)
    outer(d, {"f": "p"})
    par(d, "top", "p", "Boolean", False)
    add(d, "top", "Output", "z", **{"@type": "S231:BooleanOutput"})
    sub(d, "top", "c", "Logical.Sources.Constant", k=True)
    wired(d, "top.one.y", "top.z")
    wired(d, "top.c.y", "top.z")
    out, r = run(tmp_path, d)
    assert out is None or any("both drive z" in x["what"] for x in r["assumed"])


def test_a_bang_before_brackets(tmp_path):
    d = doc()
    param(d, "f", "Boolean", True)
    param(d, "g", "Boolean", "!(f and f)")
    reads(tmp_path, d)


def test_a_wire_between_two_blocks_of_one_condition_is_not_in_doubt(tmp_path):
    d = doc()
    param(d, "f", "Boolean")
    for n in ("a", "b"):
        block(d, n, "Reals.Abs", S231_isConditionalComponent=True, S231_conditionalExpression="f")
    wired(d, "seq.u1", "seq.a.u")
    wired(d, "seq.a.y", "seq.b.u")
    out, r = run(tmp_path, d)
    assert out is not None and not [x for x in r["assumed"] if "cannot be told" in x["what"]], r["assumed"]


def test_an_array_parameter_keeps_its_unit_and_bounds(tmp_path):
    """Wrong behaviour caught: the unit or a bound of an array parameter refused, or left out of the lib."""
    d = doc()
    param(d, "k", "Real", "{1,2}", **arr("(2)"), S231_unit="Pa", S231_min=0, S231_max="fill(5,2)")
    text, r = taken(tmp_path, d)
    line = next(x for x in text.split("\n") if x.startswith("  k: "))
    assert all(x in line for x in ('cdlUnit:"Pa"', 'cdlMinExpr:"0"', 'cdlMaxExpr:"5"')) and not [x for x in r["assumed"] if x["at"] == "Seq.k"]
    node(d, "k")["S231:min"] = 1.5
    assert "under its min" in refused(tmp_path, d)


def test_a_bound_for_each_element(tmp_path):
    """Wrong behaviour caught: a bound that is an array refused, or taken and never held to the values."""
    def d(k, **kw):
        x = doc()
        param(x, "lo", "Real", "{1,5}", **arr("(2)"))
        param(x, "k", "Real", k, **arr("(2)"), **(kw or {"S231_min": "lo"}))
        return x
    assert 'cdlMinExpr:"lo"' in taken(tmp_path, d("{1,6}"))[0]
    assert "the value 4 of k is under its min 5" in refused(tmp_path, d("{9,4}"))
    assert "the min 5 of k is over its max 2" in refused(tmp_path, d(None, S231_min="lo", S231_max="2"))
    x = d("{1,6,7}")
    node(x, "k")["S231:sizeOfDimensions"] = "(3)"
    assert "the min of k has the size 2, and its value the size 3" in refused(tmp_path, x)
    x = doc()
    param(x, "lo", "Real", "{1,5}", **arr("(2)"))
    param(x, "k", "Real", 3, S231_min="lo")
    assert "is no value of a Real" in refused(tmp_path, x)


def test_a_block_of_two_dimensions(tmp_path):
    """Wrong behaviour caught: a block in rows and columns refused, or a composite in rows and columns held to its values as if it
    had one dimension."""
    def d(k):
        x = doc()
        block(x, "con", "Reals.Sources.Constant", {"k": k}, S231_numberDimensions=2, **arr("(2,3)"))
        block(x, "mat", "Reals.MatrixMax", {"nRow": 2, "nCol": 3})
        wired(x, "seq.con.y", "seq.mat.u")
        return x
    assert 'cdlArraySize:"(2,3)"' in reads(tmp_path, d("{{1,2,3},{4,5,6}}"))
    assert "has the size 3,2" in refused(tmp_path, d("{{1,2},{3,4},{5,6}}"))
    for delay, says in (("{{60,90,120},{1,2,3}}", None), ("{{60,90,120},{1,-2,3}}", "top.one[2,2]".replace("top", "Top"))):
        x = doc()
        node(x, "delay")["S231:min"] = 0
        outer(x, {"delay": delay})
        at(x, "top.one").update(ROWS)
        at(x, "top.a").update(ROWS)
        out, r = run(tmp_path, x)
        assert (out is None) == bool(says) and (not says or any(says in y["at"] for y in r["refused"])), r["refused"]


def test_a_loop_through_a_comparison_is_told(tmp_path):
    """Wrong behaviour caught: a loop the resolver cuts at a comparison of Reals, as the chiller plant's, refused, or taken
    with no word that one signal is a cycle late. One inside a class the files define counts too."""
    def d():
        x = doc()
        node(x, "u2").pop("S231:isConnectedTo")
        sub(x, "seq", "sw", "Conversions.BooleanToReal")
        wired(x, "seq.hi.y", "seq.sw.u")
        wired(x, "seq.sw.y", "seq.sub.u2")
        return x
    r = taken(tmp_path, d())[1]
    assert any("one cycle late" in y["what"] and "hi.u -> hi.y" in y["what"] for y in r["assumed"])
    x = doc()
    outer(x, {}, wires=("u1",))
    sub(x, "top", "sw", "Conversions.BooleanToReal")
    wired(x, "top.one.y", "top.sw.u")
    wired(x, "top.sw.y", "top.one.u2")
    out, r = run(tmp_path, x)
    assert out is not None and any("one cycle late" in y["what"] and y["at"] == "Top" for y in r["assumed"]), r["refused"]


def _pair(d, **kw):
    """Two gains as one array block `g`, each element with a node of its own, and both outputs added."""
    block(d, "g", "Reals.MultiplyByParameter", {"k": "{2,3}"}, **arr("(2)"))
    block(d, "a", "Reals.Add")
    at(d, "seq.g")["S231:hasInstance"] += [ref("g[1]"), ref("g[2]")]
    for i in "12":
        d["@graph"] += [dict({"@id": "x:seq.g[%s]" % i, "@type": "cdl:Reals.MultiplyByParameter", "S231:label": "g[%s]" % i,
                              "S231:hasInstance": [ref("g[%s].u" % i), ref("g[%s].y" % i)]}, **kw),
                        {"@id": "x:seq.g[%s].u" % i, "@type": "S231:RealInput"}, {"@id": "x:seq.g[%s].y" % i, "@type": "S231:RealOutput"}]
        wired(d, "seq.u" + i, "seq.g[%s].u" % i)
        wired(d, "seq.g[%s].y" % i, "seq.a.u" + i)
    return d


def test_an_element_with_a_node_of_its_own(tmp_path):
    """Wrong behaviour caught: a later modelica-json's node for one element of an array of blocks refused, or a wrong one taken."""
    assert 'cdlName:"g[2]"' in reads(tmp_path, _pair(doc()))

    def wrong(f):
        d = _pair(doc())
        f(d)
        return refused(tmp_path, d)
    assert "and its array of type" in wrong(lambda d: at(d, "seq.g[1]").update({"@type": "cdl:Reals.Abs"}))
    assert "is no connector of it" in wrong(lambda d: (at(d, "seq.g[1]")["S231:hasInstance"].append(ref("g[1].k")),
                                                       d["@graph"].append({"@id": "x:seq.g[1].k", "S231:value": 7})))
    assert "is none of the elements of g, whose size is 2" in wrong(lambda d: d["@graph"].append(
        {"@id": "x:seq.g[3]", "@type": "cdl:Reals.MultiplyByParameter"}))
    assert "S231:value" in wrong(lambda d: at(d, "seq.g[1].u").update({"S231:value": 3}))
    assert "is of type S231:BooleanInput" in wrong(lambda d: at(d, "seq.g[1].u").update({"@type": "S231:BooleanInput"}))
    d = doc()
    d["@graph"].append({"@id": "x:seq.sub[1]", "@type": "cdl:Reals.Subtract"})
    assert "which is no array" in refused(tmp_path, d)


def test_an_element_of_a_connector_listed_by_its_block(tmp_path):
    """Wrong behaviour caught: u[1] under hasInstance, as a later modelica-json lists it, refused, or one of a scalar taken."""
    d = doc()
    block(d, "s", "Reals.MultiSum", {"nin": 2})
    at(d, "seq.s")["S231:hasInstance"] += [ref("s.u[1]"), ref("s.u[2]")]
    wired(d, "seq.u1", "seq.s.u[1]", "seq.s.u[2]")
    for i in "12":
        d["@graph"].append({"@id": "x:seq.s.u[%s]" % i, "@type": "S231:RealInput"})
    reads(tmp_path, d)
    at(d, "seq.s.u[2]")["@type"] = "S231:BooleanInput"
    assert "is of type S231:BooleanInput" in refused(tmp_path, d)
    d = doc()
    at(d, "seq.sub")["S231:hasInput"].append(ref("sub.u1[1]"))
    d["@graph"].append({"@id": "x:seq.sub.u1[1]"})
    assert "which is no array" in refused(tmp_path, d)


def test_the_bounds_do_not_judge_a_value_switched_off(tmp_path):
    """Wrong behaviour caught: LBNL's Td of 0 for a PI loop refused, or the same Td taken where the loop has a derivative."""
    def d(kind):
        x = doc()
        block(x, "con", CDL.split("#")[1].replace("CDL.", "Utilities.PIDWithEnable"), {
            "controllerType": CDL.split("#")[1] + "Types.SimpleController." + kind, "Td": 0})
        at(x, "seq.con")["@type"] = CDL.replace("CDL.", "Utilities.PIDWithEnable")
        wired(x, "seq.u1", "seq.con.u_s")
        wired(x, "seq.u2", "seq.con.u_m")
        wired(x, "seq.hi.y", "seq.con.uEna")
        return x
    r = taken(tmp_path, d("PI"))[1]
    assert any("is under its min" in y["what"] and y["at"] == "con.Td" for y in r["assumed"])
    assert "the value 0 of con.Td is under its min" in refused(tmp_path, d("PID"))
    x = d("PI")
    param(x, "Td", "Real", 0, S231_unit="s")
    at(x, "seq.con.Td")["S231:value"] = "Td"
    line = next(y for y in taken(tmp_path, x)[0].split("\n") if y.startswith("  td: "))
    assert 'minVal:"1e-13"' in line and 'cdlEnable:"' in line and "SimpleController.PID" in line
    block(x, "abs", "Reals.MultiplyByParameter", {"k": "Td"})
    wired(x, "seq.u1", "seq.abs.u")
    assert "cdlEnable" not in next(y for y in taken(tmp_path, x)[0].split("\n") if y.startswith("  td: "))


def test_an_array_that_says_only_how_many_dimensions(tmp_path):
    """Wrong behaviour caught: the chiller plant's staMat[:,:], a parameter with neither size nor value, refused, or its two
    dimensions lost."""
    d = doc()
    param(d, "k", "Real", S231_isArray=True, S231_numberDimensions=2)
    assert 'cdlArraySize:"(:,:)"' in reads(tmp_path, d)
    del node(d, "k")["S231:numberDimensions"]
    assert "is an array with no size" in refused(tmp_path, d)


@pytest.mark.parametrize("text", ["sum({i + j for i in 1:2000, j in 1:2000})", "sum({sum({j for j in 1:1000}) for i in 1:1000})",
                                  "sum({sum(1:900000) for i in 1:9000})", "sum({sum(fill(1,900000)) for i in 1:9000})"])
def test_a_long_comprehension_is_refused_at_once(tmp_path, text):
    """Wrong behaviour caught: a short file that keeps the importer busy for minutes."""
    d = doc()
    param(d, "p", "Real", text)
    assert re.search("more than [0-9]+ (turns|elements)", refused(tmp_path, d))


def _gains(d, k, n=1):
    """An array of `n` gains, wired by element, and the greatest of them."""
    block(d, "g", "Reals.MultiplyByParameter", {"k": k}, **arr("(%d)" % n))
    block(d, "m", "Reals.MultiMax", {"nin": n})
    for i in range(1, n + 1):
        wired(d, "seq.u1", "seq.g[%d].u" % i)
        wired(d, "seq.g[%d].y" % i, "seq.m.u[%d]" % i)
    return d


@pytest.mark.parametrize("k,n", [("{i*5 for i in 1:1}", 1), ("{i for i in 1:2}", 2)])
def test_a_comprehension_on_an_array_wired_by_element(tmp_path, k, n):
    """Wrong behaviour caught: one element given the inside of a comprehension as its value."""
    assert "is a comprehension" in refused(tmp_path, _gains(doc(), k, n))


@pytest.mark.parametrize("text", ["m[3]", "m[0]", "m[k]", "1/z", "max(e)"])
def test_a_value_that_cannot_be_worked_out(tmp_path, text):
    """Wrong behaviour caught: an element an array lacks, or a division by zero, at the file's own values, written with no word."""
    d = doc()
    param(d, "m", "Real", "{1,2}", **arr("(2)"))
    param(d, "e", "Real", "fill(0,0)", **arr("(0)"))
    param(d, "k", "Integer", 3)
    param(d, "z", "Real", 0)
    e = json.loads(json.dumps(d))
    param(d, "n", "Real", text)
    assert "the value of n cannot be worked out" in refused(tmp_path, d)
    node(e, "hi.t")["S231:value"] = text
    assert "the value of hi.t cannot be worked out" in refused(tmp_path, e)


@pytest.mark.parametrize("extra", ["u[3]", "u[0]", "u[1,2]"])
def test_an_element_of_a_connector_past_its_end(tmp_path, extra):
    """Wrong behaviour caught: a listed element that the connector does not have, left out with no word."""
    d = doc()
    block(d, "s", "Reals.MultiSum", {"nin": 2})
    at(d, "seq.s")["S231:hasInstance"] += [ref("s.u[1]"), ref("s.u[2]"), ref("s." + extra)]
    d["@graph"] += [{"@id": "x:seq.s." + x} for x in ("u[1]", "u[2]", extra)]
    wired(d, "seq.u1", "seq.s.u[1]", "seq.s.u[2]")
    assert "is none of the elements of s.u, whose size is 2" in refused(tmp_path, d)


def test_a_block_too_large_in_two_dimensions(tmp_path):
    """Wrong behaviour caught: a block of 300 by 300, past the limit only when both are counted, looked at element by element."""
    d = doc()
    outer(d, {"delay": "{{60,90},{1,2}}"})
    d["@graph"].append({"@id": "x:top.n", "@type": "S231:Parameter", "S231:isOfDataType": {"@id": "S231:Integer"}, "S231:value": 10000})
    at(d, "top")["S231:hasParameter"] = [{"@id": "x:top.n"}]
    for x in ("top.one", "top.a"):
        at(d, x).update({"S231:isArray": True, "S231:numberDimensions": 2, "S231:sizeOfDimensions": "(n,n)"})
    assert "comes to 10000,10000" in refused(tmp_path, d)


def test_an_iterator_with_the_name_of_a_parameter(tmp_path):
    """Wrong behaviour caught: the parameter of the same name taken for the iterator outside the comprehension."""
    d = doc()
    param(d, "i", "Integer", 7)
    param(d, "links", "Integer", 2)
    param(d, "n", "Integer", "i + links + sum({i*links for i in 1:3})")
    assert "i + links_ + sum({i*links_ for i in 1:3})" in reads(tmp_path, d)


def test_a_bound_of_the_wrong_shape(tmp_path):
    """Wrong behaviour caught: a bound for each column of a matrix, or a fill of another size, taken."""
    def d(value, size, **kw):
        x = doc()
        param(x, "lo", "Real", "{1,2,3}", **arr("(3)"))
        param(x, "k", "Real", value, **dict(arr(size), **kw))
        return x
    assert 'cdlMinExpr:"{1,5}"' in reads(tmp_path, d("{1,6}", "(2)", S231_min="{1,5}"))
    assert "is under its min 5" in refused(tmp_path, d("{1,4}", "(2)", S231_min="{1,5}"))
    assert "the min of k has the size 3" in refused(tmp_path, d("{{1,2,3},{4,5,6}}", "(2,3)", S231_min="lo", S231_numberDimensions=2))
    assert "the min of k has the size 7" in refused(tmp_path, d("{1,2}", "(2)", S231_min="fill(0,7)"))
    x = doc()
    vector(x, "v", "(2)", S231_min="fill(0,7)")
    assert "the min of v has the size 7, and it the size 2" in refused(tmp_path, x)


def test_a_value_with_other_dimensions_than_it_says(tmp_path):
    """Wrong behaviour caught: a parameter that says two dimensions and holds a vector, and the other way round."""
    for n, v in ((2, "{1,2}"), (1, "{{1,2}}")):
        d = doc()
        param(d, "k", "Real", v, S231_isArray=True, S231_numberDimensions=n)
        assert "dimensions, where it has %d" % n in refused(tmp_path, d)
    d = doc()
    param(d, "k", "Real", "{{1,2}}", S231_isArray=True)
    assert 'cdlArraySize:"(:,:)"' in reads(tmp_path, d)


def test_a_unit_said_of_one_element(tmp_path):
    """Wrong behaviour caught: an element's connector in K fed from one in Pa."""
    d = _pair(doc())
    node(d, "u1")["S231:unit"] = "Pa"
    at(d, "seq.g[1].u")["S231:unit"] = "K"
    assert "joins Pa to K" in refused(tmp_path, d)


@pytest.mark.parametrize("text", ["sum(fill(1,1e308*10))", "sum(1:1e308*10)", "{1,2}[1e308*10]"])
def test_an_infinite_count(tmp_path, text):
    """Wrong behaviour caught: Python's own OverflowError."""
    d = doc()
    param(d, "p", "Real", text)
    refused(tmp_path, d)


def test_a_long_sum_is_refused_at_once(tmp_path):
    d = doc()
    param(d, "v", "Real", "fill(1,10000)", **arr("(10000)"))
    param(d, "p", "Real", "sum({sum(v) for i in 1:19000})")
    assert "more than 1000000 elements" in refused(tmp_path, d)
