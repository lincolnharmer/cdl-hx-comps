#!/usr/bin/env python3
#
# Copyright (c) 2026, kW Engineering
# Licensed under the Academic Free License version 3.0
#
"""Import another tool's CXF, the JSON-LD form of ASHRAE Standard 231, as a Xeto lib to review and install.

  python -X utf8 src/gen/cxf_import.py <file.jsonld>... --lib acme.rules --out DIR [--answers answers.json]

It writes DIR/acme.rules/ (lib.xeto and sequences.xeto), and beside it the report, DIR/acme.rules-import.md and
DIR/acme.rules-import.json. Each composite block of the files becomes one spec in the form the Guideline 36 libs use:
the same reader (cxf.py, generate.read_class), the same mapper (hxemit.Mapper).

Two rules hold throughout. Nothing vanishes: every block, wire, parameter and property of the files is in the lib or
named in the report. And nothing is guessed: what the tool does not know, it refuses by name, and where a file says too
little it asks, and reads the reply from the answers file. When anything is refused or asked, no lib is written.

Exit status: 0 the lib is written, 1 something is refused, 2 the command is wrong, 3 something is asked.

How it keeps the first rule: every property a step reads is ticked off (Source.get). What is left at the end is
refused, or listed in the report when it is a remark, a picture or another vocabulary's. Then the finished Xeto is read
back (hxemit.parse_mapped) and compared with the file, value by value and wire by wire.
"""
import argparse
import copy
import decimal
import itertools
import json
import math
import os
import pathlib
import re
import shutil
import sys
import tempfile
import unicodedata
import urllib.parse
from collections import OrderedDict

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import class_facts  # noqa: E402
import cxf  # noqa: E402
import cxf_types  # noqa: E402
import generate as g  # noqa: E402
import hxemit  # noqa: E402
import jsonld  # noqa: E402
import plant  # noqa: E402
from cxf import CxfError  # noqa: E402
from jsonld import JsonLdError, Ref, Typed  # noqa: E402

BASE = "http://example.org#"
XSD = cxf.XSD
# The property namespaces that are read, by the short name the report uses. 231's public review drafts spelled S231P.
SPACES = {cxf.S231: "S231:", "http://data.ashrae.org/S231P#": "S231:", "http://qudt.org/schema/qudt/": "qudt:",
          "http://qudt.org/schema/qudt#": "qudt:", "urn:lbl#": "LBL:"}
CONTAINS, PORTS = "S231:containsBlock", ("S231:hasInput", "S231:hasOutput")
MEMBERS = PORTS + ("S231:hasParameter", "S231:hasConstant", "S231:hasInstance")
WIRES = tuple("S231:" + p for p in cxf.CONNECT)
BLOCK_TYPES = {"S231:Block", "S231:CompositeBlock"}
# What a file says for people or for its own tool, which no Xeto form carries. The report lists each.
NOT_KEPT = {"S231:" + p for p in (
    "graphics", "icon", "diagram", "documentation", "displayUnit", "hasDisplayUnit", "translationSoftware",
    "translationSoftwareVersion", "label", "name", "description", "accessSpecifier", "start", "nominal", "min", "max",
    "cdlLineNumStart", "cdlLineNumEnd", "generatePointlist", "controlledDevice", "quantity", "hasQuantityKind", "unit",
    "hasUnit", "isFinal", "numberDimensions", "sizeOfDimensions")} | {"qudt:hasQuantityKind", "qudt:hasUnit",
                                                                     "qudt:isDeltaQuantity"}
UNIT_PROPS = ("qudt:hasUnit", "S231:hasUnit", "S231:unit")
QUANTITY_PROPS = ("qudt:hasQuantityKind", "S231:hasQuantityKind", "S231:quantity")
IDENT = re.compile(r"[A-Za-z][A-Za-z0-9_]*")
LIB_NAME = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*(?:\.[a-z][a-z0-9]*(?:_[a-z0-9]+)*)*")
# The libs a lib of this name would hide or be taken for, and the names Windows keeps for devices
TAKEN_LIBS = ("sys", "hx", "ph", "axon", "ion", "kw.cdl")
DEVICES = {"con", "prn", "aux", "nul"} | {"%s%d" % (d, n) for d in ("com", "lpt") for n in range(1, 10)}
# Slots every component has, and the words of the expression grammar: a member with one of these names is renamed
TAKEN_SLOTS = {"id", "spec", "parentRef", "compName", "compLayout", "links", "cdlBlock", "cdlPath", "cdlLayer", "cdlCites"}
# Xeto types the emitter names without their lib, which a spec of the same name would stand in for
TAKEN_SPECS = {"Number", "Bool", "Int", "Str", "List", "Dict", "Obj", "Ref", "Enum", "Lib", "Spec", "Marker", "Float",
               "Duration", "Scalar", "Date", "Time", "DateTime", "Uri", "Comp", "Link", "Links", "None", "Self", "Unit", "Func",
               "Query", "Pragma", "CdlBoundWhen", "CdlBlock", "CdlWire", "CdlClass"}
# qudt's names for the units generate.UNITS lists under modelica-json's
QUDT_UNITS = {"PER-SEC": "1/s", "PER-K": "1/K", "NUM": "UNITLESS"}
UNIT_KEYS = {v: k for k, v in g.UNITS.items()}
INTS = {"integer", "int", "long", "short", "byte", "nonNegativeInteger", "positiveInteger", "unsignedInt", "unsignedLong",
        "nonPositiveInteger", "negativeInteger"}
# The whole numbers each XML Schema type holds: (least, most), None for no end
INT_RANGE = {"nonNegativeInteger": (0, None), "positiveInteger": (1, None), "nonPositiveInteger": (None, 0), "negativeInteger": (None, -1),
             "byte": (-128, 127), "short": (-32768, 32767), "int": (-2 ** 31, 2 ** 31 - 1), "long": (-2 ** 63, 2 ** 63 - 1),
             "unsignedInt": (0, 2 ** 32 - 1), "unsignedLong": (0, 2 ** 64 - 1)}
# The unit a quantity is counted in, where the two can contradict each other
QUANTITY_UNIT = {"ThermodynamicTemperature": "K", "Temperature": "K", "TemperatureDifference": "K", "Time": "s",
                 "VolumeFlowRate": "m³/s", "Pressure": "Pa", "PressureDifference": "Pa", "Power": "W", "ActivePower": "W",
                 "HeatFlowRate": "W", "Angle": "rad", "Frequency": "Hz", "Length": "m", "Density": "kg/m³", "SpecificEnergy": "J/kg",
                 "SpecificEnthalpy": "J/kg"}
MAX_ELEMENTS = 10000        # of one array or vectorized block
MAX_DEPTH = 50              # of an expression: brackets, signs, nots and ifs inside each other
MAX_INSIDE = 2000           # sets of parameter values a run checks nested classes at
TEMPERATURE = {"temperature": "temperature", "difference": "temperatureDifferential"}
ELEMENT_NODE = re.compile(r"(.+)\[\s*(\d+\s*(?:,\s*\d+\s*)?)\]")
ANSWERS = ("types", "quantities", "expressions", "names")


class UsageError(Exception):
    """The command cannot run: a bad name, a bad answers file, an output that is already there."""


class Skip(Exception):
    """One thing was refused or asked, and is already in the report."""


# ---- text ----

def plain(s):
    """Text on one line with no control, format or private character, for a comment or the report."""
    return g.one_line("".join(" " if unicodedata.category(c) in ("Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp") else c for c in s))


def tail(iri):
    """The name at the end of an IRI: after its #, else its last / or :."""
    for sep in "#/:":
        if sep in iri:
            iri = iri.rsplit(sep, 1)[1]
            break
    return urllib.parse.unquote(iri)


num_text = g.fmt_num


def flatten(v):
    """The scalars of a value of the expression evaluator."""
    return [y for x in v for y in flatten(x)] if isinstance(v, list) else [v]


def shape_of(v):
    """The size of a value in each dimension: () for a scalar."""
    return (len(v),) + (shape_of(v[0]) if v else ()) if isinstance(v, list) else ()


def depth(text):
    """How deep an expression nests, at most: brackets inside each other, a run of signs or nots, and every if."""
    deep = most = 0
    for c in text:
        deep += {"(": 1, "{": 1, "[": 1, ")": -1, "}": -1, "]": -1}.get(c, 0)
        most = max(most, deep)
    runs = [len(re.findall(r"[-+]|not", r)) for r in re.findall(r"(?:[-+]\s*|\bnot\b\s*)+", text)]
    return most + max(runs, default=0) + len(re.findall(r"\bif\b", text))


def plain_literal(v):
    """A true, a false or a text that carries its XML Schema type, as it is without one. Some tools write every type."""
    if isinstance(v, Typed) and v.type == XSD + "boolean" and v.value in (True, False, "true", "false"):
        return v.value in (True, "true")
    return v.value if isinstance(v, Typed) and v.type == XSD + "string" and isinstance(v.value, str) else v


def bang(text):
    """An expression with `!x` and `!(...)`, as some converters write Modelica's not, as `(not x)`. It takes in one name or
    one pair of brackets and no more, since Modelica's own not takes in a whole comparison."""
    while True:
        m = re.search(r"!\s*(?:[A-Za-z_][\w.]*|(?=\())", text)
        if m is None:
            return text
        end, deep = m.end(), 0
        if text[end:end + 1] == "(":
            while end < len(text):
                deep += {"(": 1, ")": -1}.get(text[end], 0)
                end += 1
                if not deep:
                    break
            if deep:
                return text
        inner = "not " + text[m.start() + 1:end].strip()
        text = inner if not (text[:m.start()] + text[end:]).strip() else "%s(%s)%s" % (text[:m.start()], inner, text[end:])


class Source:
    """The files' graph with every property under its short name, and a tick on each one that was read."""

    def __init__(self, graph):
        self.graph, self.nodes, self.used, self.draft = graph, {}, set(), False
        for nid, props in graph.nodes.items():
            out = self.nodes[nid] = {}
            for p, v in props.items():
                s = self.short(p)
                if s in out:
                    raise JsonLdError("%s: %s is given under two namespaces" % (nid, s))
                out[s] = [Ref(self.short(x)) for x in v] if p == "@type" else [plain_literal(x) for x in v] if s != p else v

    def short(self, iri):
        for space, name in SPACES.items():
            if iri.startswith(space):
                self.draft = self.draft or "S231P" in space
                return name + iri[len(space):]
        return iri

    def get(self, nid, prop):
        vals = self.nodes.get(nid, {}).get(prop)
        if vals is None:
            return []
        self.used.add((nid, prop))
        return vals

    def types(self, nid):
        return list(self.get(nid, "@type"))


class Kid:
    """One contained block: its node, class and the nodes of its members by CDL name."""

    def __init__(self, nid, name, cls):
        self.id, self.name, self.cls, self.sub, self.here, self.members = nid, name, cls, None, False, {}
        self.elements = []              # (node, index) of each element of an array the files hold a node for, sub[1]
        self.parts = []                 # (node, connector, index) of each element of a connector listed by itself, u[1]


class Seq:
    """One composite block of the files: a class on its own, or one written in place as a block of `home`."""

    def __init__(self, nid, spec, path, file, home=None):
        self.id, self.spec, self.path, self.file, self.home = nid, spec, path, file, home
        self.members = OrderedDict()    # name -> (node id, property that lists it)
        self.kids = OrderedDict()       # name -> Kid
        self.types = {}                 # parameter name -> CDL type
        self.dims = {}                  # parameter name -> dimensions
        self.renamed = {}               # a name as the file spells it -> its safe form
        self.wires = []                 # (end, end) in CDL names
        self.quantity = {}              # member name -> quantity of a K slot, and quantity_mbl
        self.units = {}                 # an element of a connector (g[1].u) -> the unit its node says
        self.bad = self.open = False    # refused; waiting for an answer
        self.ci = self.lines = self.slot = None     # slot: its name in `home`


_MAP = {}


def class_map(facts):
    """The class map's rows by CDL class path, checked against the facts once."""
    if not _MAP:
        _MAP.update(g.hx_rows(facts)[1])
    return _MAP


class Importer:
    def __init__(self, source, files, lib, answers):
        self.src, self.files, self.lib, self.answers = source, files, lib, answers
        self.replied = set()
        self.refused, self.asks, self.assumed, self.changed = [], [], [], []
        self.not_kept, self.notes, self.unitless, self.annotations = OrderedDict(), [], [], []
        self.seqs, self.ends, self.owner, self.seen = OrderedDict(), {}, {}, set()
        self.rows = {}                  # parameter -> its number of dimensions, read from its value
        self.given_up = []              # nodes that hold blocks and are no class that is read
        self.elements = {}              # id of an array -> [(node, index)], each element with a node of its own
        for nid in source.nodes:
            m = ELEMENT_NODE.fullmatch(urllib.parse.unquote(nid))
            if m:
                self.elements.setdefault(m.group(1), []).append((nid, [int(x) for x in m.group(2).split(",")]))
        g.CLAUSE7 = g.clause7()
        self.facts, consts, cdl = class_facts.load()
        g.CDL_CONSTANTS.clear()
        g.CDL_CONSTANTS.update(cdl)
        hxemit._CONSTANTS.clear()
        hxemit._CONSTANTS.update({**consts, **cdl})       # as hxemit.package_constants has them
        self.consts = consts
        for table in (g.QUANTITY_DECISIONS, g.POINT_UNITS, g.LITERAL_UNITS, g.UNIT_OVERRIDES, g.OTHER_SPECS):
            table.clear()                               # MBL's reviewed decisions are not a stranger's
        del hxemit.LITERALS[:]
        del hxemit.SKIPPED[:]
        self.enums = {c for c, x in self.facts.items() if x.kind == "enum"}
        self.known = set(self.facts) - self.enums
        # the packages of named whole numbers, such as G36's OperationModes, which a file may give as an Integer's type
        packages = {c.rpartition(".")[0] for c in consts}
        self.whole = {p for p in packages if all(float(v).is_integer() for c, v in consts.items() if c.rpartition(".")[0] == p)}
        self.mapped = class_map(self.facts)

    # ---- what the report says ----

    def refuse(self, where, why, seq=None):
        if seq is not None:
            seq.bad = True
        rec = {"at": plain(where), "why": plain(why)}
        if rec not in self.refused:
            self.refused.append(rec)

    def assume(self, where, what):
        rec = {"at": plain(where), "what": plain(what)}
        if rec not in self.assumed:
            self.assumed.append(rec)

    def change(self, where, was, now, why):
        self.changed.append({"at": plain(where), "file": plain(str(was)), "lib": plain(str(now)), "why": why})

    def reply(self, kind, key, seq, what, choices=None):
        """The answers file's reply to one question, or None once the question is in the report."""
        if key in self.answers.get(kind, {}):
            self.replied.add((kind, key))
            return self.answers[kind][key]
        rec = {"kind": kind, "key": key, "what": plain(what)}
        if choices:
            rec["choices"] = choices
        self.asks.append(rec)
        seq.open = True
        return None

    # ---- properties ----

    def refs(self, nid, prop, seq=None):
        out = []
        for v in self.src.get(nid, prop):
            if not isinstance(v, Ref):
                self.refuse(nid, "%s is %s, and not a reference to a node" % (prop, jsonld.show(v)), seq)
            else:
                out.append(v)
        return out

    def one(self, nid, prop, seq=None):
        """The single literal of a property as Python has it, or None."""
        vals = self.src.get(nid, prop)
        if not vals:
            return None
        if len(vals) > 1:
            self.refuse(nid, "%s has %d values, where one is read: %s" % (prop, len(vals), jsonld.show(vals)), seq)
            return None
        return self.scalar(vals[0], nid, prop, seq)

    def scalar(self, v, nid, prop, seq=None):
        """A literal as a bool, int, float, str or Ref; its data type checked against how it is written."""
        what = "%s %s" % (prop, jsonld.show(v))
        if isinstance(v, Typed):
            t, raw = v.type, v.value
            kind = t[len(XSD):] if t.startswith(XSD) else None
            text = raw.strip() if isinstance(raw, str) else raw
            if kind in ("string", "normalizedString", "token") and isinstance(raw, str):
                v = raw
            elif kind == "boolean" and (isinstance(raw, bool) or text in ("true", "false", "1", "0")):
                v = raw if isinstance(raw, bool) else text in ("true", "1")
            elif kind in INTS and not isinstance(raw, bool) and re.fullmatch(r"[+-]?[0-9]{1,400}", str(text)) \
                    and (INT_RANGE.get(kind, (None,))[0] is None or int(text) >= INT_RANGE[kind][0]) \
                    and (INT_RANGE.get(kind, (None, None))[1] is None or int(text) <= INT_RANGE[kind][1]):
                v = int(text)
            elif kind in ("double", "float", "decimal") and not isinstance(raw, bool) \
                    and re.fullmatch(r"[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]{1,5})?", str(text)):
                v = float(text)
                if isinstance(raw, str) and v == v and abs(v) != float("inf"):
                    self.digits(text, v, nid, prop)
            else:
                self.refuse(nid, "%s is not a value that is read" % what, seq)
                return None
        elif isinstance(v, jsonld.LongFloat):
            self.digits(v.text, v, nid, prop)
            v = float(v)
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            try:
                ok = abs(float(v)) != float("inf") and v == v
            except OverflowError:
                ok = False
            if not ok:
                self.refuse(nid, "%s is no number a controller can hold" % what, seq)
                return None
            if isinstance(v, int) and abs(v) > 2 ** 53:
                self.refuse(nid, "%s is a whole number with more digits than a controller holds" % what, seq)
                return None
        if isinstance(v, str) and prop != "S231:description" and any(unicodedata.category(c) == "Cc" and c not in "\t\r\n" for c in v):
            self.refuse(nid, "%s holds a control character" % prop, seq)
            return None
        if isinstance(v, jsonld.List):
            self.refuse(nid, "%s is a list, where one value is read" % prop, seq)
            return None
        return v

    def digits(self, text, v, nid, prop):
        if decimal.Decimal(text) != decimal.Decimal(repr(v)):
            self.change("%s %s" % (nid, prop), text, repr(v), "a double holds no more digits")

    def text(self, nid, prop, seq=None):
        v = self.one(nid, prop, seq)
        if v is not None and (not isinstance(v, str) or isinstance(v, Ref)):
            self.refuse(nid, "%s is %s, and not text" % (prop, jsonld.show(v)), seq)
            return None
        return v

    def flag(self, nid, prop, seq=None):
        v = self.one(nid, prop, seq)
        if v is not None and not isinstance(v, bool):
            self.refuse(nid, "%s is %s, and not true or false" % (prop, jsonld.show(v)), seq)
            return None
        return v

    def leave(self, nid, *props):
        """Put properties that are read but not carried back among the unread ones, for the report to list."""
        self.src.used -= {(nid, p) for p in props}

    # ---- names ----

    def names(self, owner, nid):
        """The names a node may mean, best first: its id after its owner's, its label, the end of its id."""
        out = []
        if nid.startswith(owner) and nid[len(owner):len(owner) + 1] in tuple("./#:"):
            out.append(urllib.parse.unquote(nid[len(owner) + 1:]))
        for p in ("S231:label", "S231:name"):
            v = self.src.nodes.get(nid, {}).get(p, [])
            if len(v) == 1 and isinstance(v[0], str) and not isinstance(v[0], Ref):
                out.append(v[0])
        if not nid.startswith("_:" + jsonld.UNNAMED):
            out.append(re.split(r"[./#:]", urllib.parse.unquote(nid))[-1])
        return [n for n in dict.fromkeys(out) if n]

    def label(self, nid, name):
        """Tick a label that only repeats the name."""
        for p in ("S231:label", "S231:name"):
            if self.src.nodes.get(nid, {}).get(p) == [name]:
                self.src.used.add((nid, p))

    def free_name(self, seq, nid):
        """The name of a member or block of the class itself, made safe for Xeto and for the expression grammar."""
        cands = [n for n in self.names(seq.id, nid) if not re.search(r"[./#:]", n)]
        if not cands:
            self.refuse(nid, "has no name: no id under %s and no label" % seq.id, seq)
            raise Skip()
        name = next((n for n in cands if IDENT.fullmatch(n)), cands[0])
        safe = re.sub(r"[^A-Za-z0-9_]", "_", name)
        if not re.search(r"[A-Za-z0-9]", safe):
            self.refuse(nid, "has the name %r, which holds no letter or digit a Xeto name can keep" % name, seq)
            raise Skip()
        if not safe[0].isalpha():
            safe = "x" + safe
        if g.lower(safe) in TAKEN_SLOTS or safe in cxf.KEYWORDS:
            safe += "_"
        self.label(nid, name)
        if safe != name:
            self.change(nid, name, safe, "renamed: not a name Xeto can take here")
            seq.renamed[name] = safe
        return safe

    def claim(self, nid, holder, prop, seq):
        """One node is one thing: listed by one owner."""
        have = self.owner.setdefault(nid, (holder, prop))
        if have[0] != holder:
            self.refuse(nid, "is listed by two blocks, %s and %s" % (have[0], holder), seq)
            raise Skip()
        if have[1] != prop and "S231:hasInstance" not in (have[1], prop):
            self.refuse(nid, "is listed twice by %s, under %s and %s" % (holder, have[1], prop), seq)
            raise Skip()
        return have[1] != prop

    def class_of(self, iri, where, seq):
        """The class an instance's @type names: a block of the files, else one this repo knows."""
        if iri in self.seqs:
            return self.seqs[iri].path
        name = tail(iri)
        why = cxf.continuous_refusal(name)
        if why:
            self.refuse(where, why, seq)
            raise Skip()
        hit = next((n for n in (name, g.OBC + name) if n in self.known), None)
        if hit is None:
            self.refuse(where, "is an instance of %s, a class neither this repo nor the files define" % iri, seq)
            raise Skip()
        row = self.mapped.get(hit)
        if row is not None and row["grade"] == "none":
            self.refuse(where, "is an instance of %s, which no component runs: %s" % (hit, row["reason"].split(". ")[0]), seq)
            raise Skip()
        if not iri.startswith((BASE, "S231:", cxf.S231)):
            self.assume(where, "%s is read as %s, by the end of its name" % (iri, hit))
        if self.facts[hit].kind == "composite":
            stamp = plant.load_stamp() if g.g36_lib(hit) == g.PLANT_LIB else g.load_stamp()
            self.assume(where, "%s is this repo's, from MBL %s, since the files do not define it" % (hit, g.stamp_line(stamp)))
        return hit

    # ---- structure ----

    def run(self):
        """Every step; the finished lib's files as {name: text}, or None when anything is refused or asked."""
        if self.src.draft:
            self.assume("the files", "the namespace S231P is a draft's spelling of S231")
        self.find()
        for seq in self.seqs.values():
            self.structure(seq)
        self.connect()
        for seq in self.seqs.values():
            self.declare(seq)
        for seq in self.seqs.values():
            if any(k.sub is not None and k.sub.bad for k in seq.kids.values()):
                seq.bad = True                          # what it uses is refused on its own account
            if any(k.sub is not None and k.sub.open for k in seq.kids.values()):
                seq.open = True
            if not seq.bad:
                try:
                    self.read(seq)
                except CxfError as e:
                    self.refuse(seq.id, self.own(str(e), seq), seq)
        self.sweep()
        self.build()
        for kind, recs in self.answers.items():
            for k in recs:
                if (kind, k) not in self.replied:
                    self.refuse("the answers file", "%s.%s answers nothing that was asked" % (kind, k))
        if not self.seqs and not self.refused:
            self.refuse("the files", "no composite block: nothing of type S231:Block holds a block")
        if self.refused or self.asks:
            return None
        return self.render()

    def own(self, text, seq):
        """A message of the generator's with this tool's path for the class cut off."""
        return text.replace(seq.path + ": ", "").replace(seq.path + ".", "")

    def find(self):
        """Every composite block of the files: those on their own, then those written in place, each after its home. One
        written in place is a class and its only use in one, so its node stands for both."""
        holds = {n: [v for v in p[CONTAINS] if isinstance(v, Ref)] for n, p in self.src.nodes.items() if CONTAINS in p}
        user = {v: n for n, vs in reversed(holds.items()) for v in vs}
        for nid in holds:
            if nid not in user:
                self.found(nid, None, holds)
        todo = list(self.seqs.values())
        for home in todo:                               # which grows as it goes
            for nid in holds[home.id]:
                if nid in holds and nid not in self.seqs and nid not in self.given_up:
                    self.found(nid, home, holds)
                    todo += [self.seqs[nid]] if nid in self.seqs else []
        gone = {n for h in self.given_up for n in self.reach(h)}
        for nid in holds:
            if nid in self.seqs or nid in gone:
                continue
            ring = [nid]
            while user[ring[-1]] not in ring:
                ring.append(user[ring[-1]])
            ring = ring[ring.index(user[ring[-1]]):][::-1]
            self.refuse(ring[0], "holds itself: %s" % " holds ".join(ring + ring[:1]))
            self.given_up.append(ring[0])
            gone |= self.reach(ring[0])

    def found(self, nid, home, holds):
        """Make a composite block a class to write, or refuse it."""
        def no(why):
            self.refuse(nid, why)
            self.given_up.append(nid)
        types = self.src.types(nid)
        own = [t for t in types if t not in BLOCK_TYPES]
        if not types or len(own) > 1 or own and own[0].startswith("S231:"):
            return no("holds blocks, and its type is %s, not S231:Block or the one class it is" % (", ".join(types) or "missing"))
        if own and own[0] in holds:
            return no("holds blocks of its own, and is an instance of %s, which the files define" % own[0])
        if own and {tail(own[0]), g.OBC + tail(own[0])} & set(g.CLAUSE7):
            return no("holds blocks of its own, and is an instance of %s, an elementary block" % own[0])
        if tail(nid) in g.CLAUSE7:
            return no("defines again a CDL elementary block")
        spec = self.answers.get("names", {}).get(nid)
        if spec is not None:
            self.replied.add(("names", nid))
        elif home is not None:
            name = next((n for n in self.names(home.id, nid) if not re.search(r"[./#:]", n)), "block")
            spec = "%s_%s" % (home.spec, re.sub(r"[^A-Za-z0-9_]", "_", name))
        else:
            last = re.split(r"[./]", tail(nid))[-1]
            cands = [n for n in [last] + self.names("", nid) if IDENT.fullmatch(n)]
            last = cands[0] if cands else last if not nid.startswith("_:") else ""
            spec = re.sub(r"[^A-Za-z0-9_]", "_", last).lstrip("_")
            spec = ("X" if spec[:1].isdigit() else "") + spec[:1].upper() + spec[1:]
            self.label(nid, last)
        if not isinstance(spec, str) or not re.fullmatch(r"[A-Z][A-Za-z0-9_]*", spec):
            return no("gives no spec name; name it under \"names\" in the answers file")
        if spec in TAKEN_SPECS:
            return no("would be the spec %s, a name Xeto's own types use; name it under \"names\" in the answers file" % spec)
        twin = next((s for s in self.seqs.values() if s.spec.lower() == spec.lower()), None)
        if twin is not None:
            return no("would be the spec %s, as %s would; name one under \"names\" in the answers file" % (spec, twin.id))
        seq = self.seqs[nid] = Seq(nid, spec, "%s.%s" % (self.lib, spec), ", ".join(self.src.graph.files[nid]), home)
        g.OTHER_SPECS[seq.path] = "%s::%s" % (self.lib, spec)
        self.seen.add(nid)
        if home is not None:
            self.assume(nid, "it is written in place, and becomes the spec %s" % spec)
        if own:
            self.assume(nid, "it says it is %s; what the file holds is read, and is not compared with that class" % own[0])
        if tail(nid) in self.known:
            self.assume(nid, "it carries the name of MBL's class, which this tool cannot check; the spec is named %s, and is "
                             "not taken for MBL's" % seq.path)

    def structure(self, seq):
        """The members and contained blocks of one class, by name."""
        taken = {}
        for prop in MEMBERS + (CONTAINS,):
            for nid in self.refs(seq.id, prop, seq):
                try:
                    if self.claim(nid, seq.id, prop, seq):
                        continue                # listed under hasInstance as well
                    if nid not in self.src.nodes:
                        self.refuse(nid, "is listed by %s, and the files hold no such node" % seq.id, seq)
                        raise Skip()
                    name = self.free_name(seq, nid)
                    if g.lower(name) in taken:
                        self.refuse(nid, "has the name %s, which %s has too" % (name, taken[g.lower(name)]), seq)
                        raise Skip()
                    taken[g.lower(name)] = nid
                    self.seen.add(nid)
                    if prop == CONTAINS:
                        self.kid(seq, nid, name)
                    else:
                        seq.members[name] = (nid, prop)
                        self.ends[nid] = (seq, name)
                except Skip:
                    pass

    def kid(self, seq, nid, name):
        here = self.seqs.get(nid)
        if here is not None:                    # written in place: its members are its class's
            k = seq.kids[name] = Kid(nid, name, here.path)
            k.sub, k.here, here.slot = here, True, name
            return
        members, elements = [], self.elements.get(urllib.parse.unquote(nid), [])
        for prop in MEMBERS:
            for m in self.refs(nid, prop, seq):
                if m in [e for e, _ in elements]:
                    continue                    # an element of the array, as a later modelica-json lists it
                try:
                    if not self.claim(m, nid, prop, seq):
                        self.seen.add(m)
                        members.append((m, prop))
                except Skip:
                    pass
        types = [t for t in self.src.types(nid) if t not in ("S231:Block", "S231:ElementaryBlock")]
        if CONTAINS in self.src.nodes[nid]:
            seq.bad = True                      # refused when the classes were found
            raise Skip()
        if len(types) != 1:
            self.refuse(nid, "has %s, where the one class it is an instance of is needed"
                        % ("the types " + ", ".join(types) if types else "no class as its type"), seq)
            raise Skip()
        k = seq.kids[name] = Kid(nid, name, self.class_of(types[0], nid, seq))
        k.sub = next((s for s in self.seqs.values() if s.path == k.cls), None)
        k.elements = elements
        k.members = members                     # matched with the class once every class of the files is read

    def class_members(self, k):
        """{CDL name: "in", "out" or "param"} of a contained block's class."""
        if k.sub is not None:
            kind = {"S231:hasInput": "in", "S231:hasOutput": "out", "S231:hasParameter": "param", "S231:hasConstant": "const"}
            return {n: kind.get(p) or self.port_type(nid)[0] or "param" for n, (nid, p) in k.sub.members.items()}
        ci = self.facts[k.cls]
        out = {c.name: c.direction for c in ci.conns}
        out.update({p.name: "const" if getattr(p, "constant", False) else "param" for p in ci.params})
        return out

    def match(self, seq, k):
        """Give each listed member of a contained block the name its class has for it."""
        if k.here:
            k.members = {n: nid for n, (nid, _) in k.sub.members.items()}
            return
        has = self.class_members(k)
        got = OrderedDict()
        for (nid, prop) in k.members:
            cands = self.names(k.id, nid)
            raw = {s: f for f, s in (k.sub.renamed if k.sub else {}).items()}
            hits = [n for n in has if n in cands or raw.get(n) in cands]
            cls = k.cls if k.sub is None else k.sub.id
            one = ELEMENT_NODE.fullmatch(urllib.parse.unquote(nid))
            port = next((n for n in has if one and has[n] in ("in", "out") and one.group(1) == urllib.parse.unquote(k.id) + "." + n), None)
            if port:                            # u[1], which its wire names too
                if not self.class_member(k, port)[2]:
                    self.refuse(nid, "is an element of %s of %s, which is no array" % (port, cls), seq)
                index = [int(x) for x in one.group(2).split(",")]
                k.parts.append((nid, port, index))
                self.ends[nid] = (seq, "%s.%s[%s]" % (k.name, port, ",".join(map(str, index))))
                if nid in self.src.nodes:
                    self.agree(seq, k, port, nid, self.class_member(k, port))
                    self.element_unit(seq, k, port, nid)
                continue
            if len(hits) != 1:
                self.refuse(nid, "is listed by %s, and %s of %s" % (
                    k.id, "its id and label name two members, %s," % " and ".join(hits) if hits else
                    "names no parameter or connector", cls), seq)
                continue
            n = hits[0]
            want = {"S231:hasInput": ("in",), "S231:hasOutput": ("out",), "S231:hasParameter": ("param", "const"),
                    "S231:hasConstant": ("param", "const")}.get(prop)
            if want and has[n] not in want:
                self.refuse(nid, "is listed under %s, and %s of %s is not one" % (prop, n, cls), seq)
                continue
            if n in got and got[n] != nid:
                self.refuse(nid, "and %s are both %s of %s" % (got[n], n, k.id), seq)
                continue
            got[n] = nid
            self.label(nid, n)
            self.ends[nid] = (seq, k.name + "." + n)
        k.members = got
        for nid, index in k.elements:
            self.element(seq, k, nid, index, has)

    def element(self, seq, k, nid, index, has):
        """A node for one element of an array, sub[1]. It repeats the array's class and lists connectors, and says no more."""
        self.seen.add(nid)
        at = "[%s]" % ",".join(map(str, index))
        self.label(nid, k.name + at)
        if self.src.nodes[k.id].get("S231:isArray") != [True]:
            self.refuse(nid, "is an element of %s, which is no array" % k.id, seq)
        if self.src.types(nid) and set(self.src.types(nid)) != set(self.src.types(k.id)):
            self.refuse(nid, "is of type %s, and its array of type %s" % (", ".join(self.src.types(nid)), ", ".join(self.src.types(k.id))), seq)
        for prop in MEMBERS:
            for m in self.refs(nid, prop, seq):
                try:
                    self.claim(m, nid, prop, seq)
                except Skip:
                    continue
                n = urllib.parse.unquote(m[len(nid) + 1:]) if m.startswith(nid + ".") else None
                if has.get(n) not in ("in", "out"):
                    self.refuse(m, "is listed by the element %s, and is no connector of it; a value goes on the array" % nid, seq)
                    continue
                self.seen.add(m)
                self.ends[m] = (seq, "%s%s.%s" % (k.name, at, n))
                if m in self.src.nodes:
                    self.agree(seq, k, n, m, self.class_member(k, n))
                    self.element_unit(seq, k, n, m)

    def element_unit(self, seq, k, n, nid):
        """Hold the unit said of one element of a connector to its class; `check` holds it to the other end of its wire."""
        sym, mine = self.units_of(seq, nid)[0], self.class_member(k, n)[3]
        if None not in (sym, mine) and sym != mine:
            self.refuse(nid, "has the unit %s, and its class gives %s the unit %s" % (sym, n, mine), seq)
        if sym is not None:
            seq.units[self.ends[nid][1]] = sym
        self.leave(nid, *UNIT_PROPS, *QUANTITY_PROPS, "qudt:isDeltaQuantity", "LBL:unit")

    def port_type(self, nid):
        """(direction, CDL type) of a connector node's @type, each None when it gives none."""
        for t in self.src.nodes.get(nid, {}).get("@type", []):
            if t.startswith("S231:") and t[5:] in g.CONNECTOR:
                return g.CONNECTOR[t[5:]]
        return None, None

    # ---- wires ----

    def connect(self):
        for seq in self.seqs.values():
            for k in seq.kids.values():
                self.match(seq, k)
        gone = {n for h in self.given_up + [s.id for s in self.seqs.values() if s.bad] for n in self.reach(h)}
        later = []
        for nid in self.src.nodes:
            for prop in WIRES:
                for to in self.src.get(nid, prop):
                    if not isinstance(to, Ref):
                        self.refuse(nid, "%s is %s, and not a reference to a node" % (prop, jsonld.show(to)))
                        continue
                    a, b = self.end(nid), self.end(to)
                    for x, e in ((nid, a), (to, b)):
                        if e is None and x not in gone:     # else what is wrong with it is told already
                            self.refuse(nid, "the wire to %s ends at %s, %s" % (
                                to, x, "which is no connector of a block that is read" if x in self.src.nodes else
                                "a node the files do not hold"), (a or b or (None,))[0])
                    if a is None or b is None:
                        continue
                    both = [(x, y) for x in self.sides(a) for y in self.sides(b) if x[0] is y[0]]
                    if not both:
                        self.refuse(nid, "the wire to %s leaves its class" % to, a[0])
                        continue
                    if len(both) > 1:                   # two ports of one block written in place
                        later.append((nid, to, both))
                    else:
                        self.wire(nid, to, *both[0])
        for nid, to, ((a, b), out) in later:
            # By its direction: from an input it runs inside to an output, and from an output outside to an input. A file may
            # state a wire from its far end, which shows when what it would drive has a driver already.
            back = self.class_members(a[0].home.kids[a[0].slot]).get(g.base_name(a[1])) == "out"
            seq, far = (out[0][0], out[1][1]) if back else (a[0], b[1])
            if any(far in w for w in seq.wires if not (back and w[0] == far)) and a[1] != b[1]:
                back = not back
            self.assume(nid, "the wire to %s is read as one %s the block" % (to, "outside" if back else "inside"))
            self.wire(nid, to, *(out if back else (a, b)))

    def wire(self, nid, to, a, b):
        """Add the wire between two ends of one class."""
        seq = a[0]
        if a[1] == b[1]:
            self.refuse(nid, "a wire joins it to itself", seq)
        elif (b[1], a[1]) in seq.wires or (a[1], b[1]) in seq.wires:
            self.assume(nid, "the wire to %s is given from both its ends, and is one wire" % to)
        else:
            seq.wires.append((a[1], b[1]))

    def end(self, nid):
        """(class, endpoint in CDL names) of a wire's end, by the lists of members, else by its id: modelica-json lists
        no element of an array (u[1]) anywhere but on its wire."""
        if nid in self.ends:
            self.seen.add(nid)
            return self.ends[nid]
        for seq in sorted(self.seqs.values(), key=lambda s: -len(s.id)):
            if not (nid.startswith(seq.id) and nid[len(seq.id):len(seq.id) + 1] in tuple("./#:")):
                continue
            parts = re.split(r"[./](?![^\[]*\])", urllib.parse.unquote(nid[len(seq.id) + 1:]))
            heads = [g.base_name(p) for p in parts]
            index = [re.sub(r"\d+", lambda m: str(int(m.group(0))), re.sub(r"\s", "", p[len(h):])) for p, h in zip(parts, heads)]
            if any(i and not g.ELEMENT_INDEX.fullmatch(i) for i in index) or not any(index) and nid not in self.src.nodes \
                    and len(parts) != 2:
                continue
            first = seq.renamed.get(heads[0], heads[0])
            if len(parts) == 1 and first in seq.members:
                ep = first + index[0]
            elif len(parts) == 2 and first in seq.kids and heads[1] in self.class_members(seq.kids[first]):
                ep = first + index[0] + "." + heads[1] + index[1]
            else:
                continue
            self.seen.add(nid)
            self.ends[nid] = (seq, ep)
            return self.ends[nid]
        return None

    @staticmethod
    def sides(end):
        """An end as its class has it, and for a port of a block written in place also as the block's user has it."""
        seq, ep = end
        return [end] + ([(seq.home, "%s.%s" % (seq.slot, ep))] if seq.home is not None and seq.slot and "." not in ep else [])

    # ---- declarations ----

    def declare(self, seq):
        """Which members are inputs, outputs and parameters, and each parameter's type."""
        for name, (nid, prop) in seq.members.items():
            if prop == "S231:hasInstance":
                prop = {"in": "S231:hasInput", "out": "S231:hasOutput"}.get(self.port_type(nid)[0], "S231:hasParameter")
                seq.members[name] = (nid, prop)
            if prop not in PORTS:
                self.param_type(seq, name, nid)

    def read(self, seq):
        """One class as the reader's CXF, then through generate.read_class."""
        doc = OrderedDict()
        root = doc[seq.path] = {"@id": BASE + seq.path, "@type": "S231:Block"}
        desc = self.text(seq.id, "S231:description", seq)
        if desc:
            root["S231:description"] = self.comment(seq.id, desc)
        for name, (nid, prop) in seq.members.items():
            node = doc[name] = {"@id": "%s%s.%s" % (BASE, seq.path, name)}
            listed = "S231:hasParameter" if prop == "S231:hasConstant" and self.outside(seq, name) else prop
            root.setdefault(listed, []).append({"@id": node["@id"]})
            if prop in PORTS:
                self.port(seq, name, nid, prop, node)
            else:
                self.param(seq, name, nid, node)
        for k in seq.kids.values():
            self.block(seq, k, doc, root)
        self.default_loop(seq, doc)
        if seq.bad or seq.open:
            return
        for a, b in seq.wires:
            x = doc.setdefault(a, {"@id": "%s%s.%s" % (BASE, seq.path, a)})
            x.setdefault("S231:isConnectedTo", []).append({"@id": "%s%s.%s" % (BASE, seq.path, b)})
        ctx = {"S231": cxf.S231, "qudt": cxf.QUDT}
        paths = {s.path for s in self.seqs.values()}
        seq.ci = g.read_class(cxf.Cxf({"@context": ctx, "@graph": list(doc.values())}, seq.file), BASE + seq.path,
                              self.known | paths, self.enums, None, True)
        for name, (q, mbl) in seq.quantity.items():
            x = seq.ci.param(name) or seq.ci.conn(name)
            x.qinferred, x.quantity_mbl = q, mbl

    def default_loop(self, seq, doc):
        """Refuse parameters whose defaults name each other in a circle."""
        uses = {}
        for name, (nid, prop) in seq.members.items():
            v = doc[name].get("S231:value") if prop not in PORTS else None
            uses[name] = [n for n in cxf.names(v) if n in seq.types] if isinstance(v, str) else []
        done = set()
        for start in uses:
            path, on, stack = [start], {start}, [iter(uses[start])]
            while stack and start not in done:
                n = next(stack[-1], None)
                if n is None:
                    stack.pop()
                    done.add(path[-1])
                    on.discard(path.pop())
                elif n in on:
                    self.refuse(seq.members[n][0], "its default is worked out from itself, through %s" % ", ".join(
                        path[path.index(n):]), seq)
                    return
                elif n not in done:
                    path.append(n)
                    on.add(n)
                    stack.append(iter(uses[n]))

    def comment(self, nid, text):
        out = plain(text)
        if re.sub(r"\s", "", text) != re.sub(r"\s", "", out):
            self.change(nid + " S231:description", text, out, "characters that do not print are left out")
        return out

    def data_type(self, t):
        """The CDL type or enumeration an IRI names as a data type, or None."""
        short = self.src.short(t)
        if short.startswith("S231:") and not short.startswith("S231:" + g.OBC):    # a later modelica-json's S231:Buildings...
            return short[5:] if short[5:] in g.XETO_TYPE else None
        names = (tail(t), g.OBC + tail(t))
        return next((e for e in names if e in self.enums), None) or ("Integer" if self.whole & set(names) else None)

    def param_type(self, seq, name, nid):
        """The CDL type of a parameter of the class: as declared, else the enumeration its default names, else asked."""
        types = [t for t in self.src.types(nid) if t not in ("S231:Parameter", "S231:Constant")]
        refs = self.refs(nid, "S231:isOfDataType", seq)
        got = []
        for t in types + refs:
            hit = self.data_type(t)
            if hit is None:
                self.refuse(nid, "is of type %s, which is no CDL type and no enumeration this repo knows" % t, seq)
                return
            got.append(hit)
        if not got:
            v = self.src.nodes[nid].get("S231:value", [])
            lit = tail(v[0]) if len(v) == 1 and isinstance(v[0], str) else ""
            owner = self.dotted(lit)[1] if "." in lit else None
            if owner in self.enums:
                got = [owner]
            else:
                key = "%s.%s" % (seq.spec, name)
                a = self.reply("types", key, seq, "parameter %s of %s has no type: Real, Integer, Boolean or an enumeration"
                               % (name, seq.spec))
                if a is None:
                    seq.types[name] = None
                    return
                got = [next((e for e in (a, g.OBC + str(a)) if e in self.enums or e in ("Real", "Integer", "Boolean")), None)]
                if got == [None]:
                    self.refuse("the answers file", "types.%s is %s, which is no CDL type and no enumeration this repo knows"
                                % (key, a), seq)
                    return
                self.assume(nid, "its type is %s, from the answers file" % got[0])
        if len(set(got)) > 1:
            self.refuse(nid, "has two types, %s" % " and ".join(got), seq)
            return
        if got[0] == "String":
            self.refuse(nid, "is a String parameter of the class itself, which no expression of CDL reads", seq)
            return
        seq.types[name] = got[0]
        seq.dims[name] = 0
        if self.src.nodes[nid].get("S231:isArray") == [True]:
            size = self.src.nodes[nid].get("S231:sizeOfDimensions", [""])[0]
            n = self.src.nodes[nid].get("S231:numberDimensions", [None])[0]
            n = self.scalar(n, nid, "S231:numberDimensions") if isinstance(n, Typed) else n
            seq.dims[name] = n if isinstance(n, int) else str(size).count(",") + 1
            v = self.src.nodes[nid].get("S231:value", [])
            if n is None and not size and len(v) == 1:
                # neither a size nor how many: a value in rows says it, when it is written out
                text = v[0] if isinstance(v[0], str) else "{{0}}" if isinstance(v[0], jsonld.List) and any(
                    isinstance(x, jsonld.List) for x in v[0]) else "{0}"
                try:
                    seq.dims[name] = cxf_types.type_of(text, {}, self.item_type)[1] or 1
                except CxfError:
                    pass
                self.rows[nid] = seq.dims[name]

    def outside(self, seq, name):
        """Whether the value of a parameter of a block written in place is its user's to work out: it names the user's
        parameters. One that names none is the class's own default. A name both have is refused."""
        nid = seq.members[name][0]

        def texts(vals):
            return [t for v in vals for t in (texts(v) if isinstance(v, jsonld.List) else [v] if isinstance(v, str) else [])]
        vals = self.src.nodes[nid].get("S231:value", [])
        if seq.home is None or not vals:
            return False
        answer = self.answers.get("expressions", {}).get("%s.%s" % (seq.spec, name))
        said = texts(vals) if answer is None else [str(answer)]
        if self.src.nodes[seq.id].get("S231:isArray") == [True] and not seq.dims.get(name) and (
                isinstance(vals[0], jsonld.List) or re.match(r"\s*(\{|fill\b)", "".join(said[:1]))):
            return True                                 # one value for each of the blocks it stands for
        try:
            used = {n for t in said for n in cxf.names(bang(t)) if "." not in n}
        except CxfError:
            return False                                # refused where it is read
        mine, theirs = [{n for n in used if s.renamed.get(n, n) in s.types} for s in (seq, seq.home)]
        if said == [name] and theirs:
            return True                                 # k = k: only the k around it can be meant
        if mine & theirs:
            self.refuse(nid, "its value names %s, which could mean a parameter of the block or of %s, which uses it" % (
                ", ".join(sorted(mine & theirs)), seq.home.id), seq)
        return bool(theirs) and not mine

    def param(self, seq, name, nid, node):
        t = seq.types[name]
        if t is None:
            return                                      # asked: the rest of it waits for the answer
        node["@type"] = "S231:Parameter"
        node["S231:isOfDataType"] = {"@id": "S231:" + t if t in g.XETO_TYPE else BASE + t}
        where = "%s.%s" % (seq.spec, name)
        array = self.array(seq, nid, node, where)
        outside = self.outside(seq, name)
        v = None if outside else self.value(seq, nid, "S231:value", t, where, array)
        if v is None and not outside and seq.members[name][1] == "S231:hasConstant":
            self.refuse(nid, "is a constant with no value", seq)
        if v is not None:
            node["S231:value"] = v
        if t in g.XETO_TYPE:
            self.unit(seq, nid, name, node, t)
            self.in_unit(seq, nid, self.units_of(seq, nid)[0], v)
        said = self.dimensions(seq, v) if array and isinstance(v, str) else 0
        if said and said != seq.dims[name]:
            self.refuse(nid, "its value %s has another size: %d dimensions, where it has %d" % (v, said, seq.dims[name]), seq)
        self.bounds(seq, nid, node, t, where, array)
        self.common(seq, nid, node)
        final, hidden = self.flag(nid, "S231:isFinal", seq), self.access(seq, nid) == "protected"
        if outside:                                     # the user of the class gives the value, so it must be free to
            self.assume(nid, "its value is worked out where the block is used, so it is a plain parameter of the spec %s" % seq.spec)
            return
        if final:
            node["S231:isFinal"] = True
        if hidden:
            node["S231:accessSpecifier"] = "protected"

    def port(self, seq, name, nid, prop, node):
        types = self.src.types(nid)
        direction, dtype = self.port_type(nid)
        odd = [t for t in types if not (t.startswith("S231:") and t[5:] in g.CONNECTOR)]
        if odd or len(types) > 1:
            self.refuse(nid, "is a connector of type %s, which is not read" % ", ".join(types), seq)
            return
        want = "in" if prop == "S231:hasInput" else "out"
        refs = self.refs(nid, "S231:isOfDataType", seq)
        declared = [self.data_type(t) for t in refs]
        if any(d not in ("Real", "Integer", "Boolean") for d in declared):
            self.refuse(nid, "is a connector of the data type %s, which is not read" % ", ".join(map(self.src.short, refs)), seq)
            return
        dtype = dtype or (declared[0] if declared else None)
        if dtype is None:
            self.refuse(nid, "is a connector with no type", seq)
            return
        if direction not in (None, want) or declared not in ([], [dtype]):
            self.refuse(nid, "is listed under %s, and its type is %s" % (prop, ", ".join(types + refs)), seq)
            return
        node["@type"] = "S231:%s%s" % (dtype, "Input" if want == "in" else "Output")
        where = "%s.%s" % (seq.spec, name)
        array = self.array(seq, nid, node, where)
        self.unit(seq, nid, name, node, dtype)
        self.bounds(seq, nid, node, dtype, where, array)
        self.condition(seq, nid, node, where)
        self.common(seq, nid, node)
        if self.access(seq, nid) == "protected":
            self.leave(nid, "S231:accessSpecifier")

    def common(self, seq, nid, node):
        desc = self.text(nid, "S231:description", seq)
        if desc:
            node["S231:description"] = self.comment(nid, desc)

    def access(self, seq, nid):
        v = self.text(nid, "S231:accessSpecifier", seq)
        if v not in (None, "public", "protected"):
            self.refuse(nid, "S231:accessSpecifier is %s, and not public or protected" % v, seq)
        return v

    def array(self, seq, nid, node, where):
        """Copy a node's array properties; answers whether it is an array."""
        is_array = self.flag(nid, "S231:isArray", seq)
        size, n = self.one(nid, "S231:sizeOfDimensions", seq), self.one(nid, "S231:numberDimensions", seq)
        if not is_array:
            if size is not None or n not in (None, 0):
                self.refuse(nid, "has an array size and is not marked S231:isArray", seq)
            return False
        node["S231:isArray"] = True
        if size is not None:
            text = str(size)
            parts = g.split_top(g.strip_size(text))
            if {p.strip() for p in parts} == {":"}:     # a size left to the value, as in Real k[:]
                size, n = None, len(parts) if n is None else n
        if size is not None:
            if n is not None and (isinstance(n, (bool, str)) or n != len(parts)):
                self.refuse(nid, "S231:numberDimensions is %s, and S231:sizeOfDimensions %s has %d" % (n, text, len(parts)), seq)
                return True
            parts = [self.expr(seq, p, "Integer", where + " (its size)", None) for p in parts]
            total = 1
            for p in parts:
                if p is not None and g.NUMBER.fullmatch(p):
                    total *= float(p)
                    if not float(p).is_integer() or float(p) < 0 or total > MAX_ELEMENTS:
                        self.refuse(nid, "its size %s is not one of 0 to %d elements" % (text, MAX_ELEMENTS), seq)
                        return True
            if None not in parts:
                node["S231:sizeOfDimensions"] = "(%s)" % ",".join(parts)
                node["S231:numberDimensions"] = len(parts)
        elif n is not None:
            if not isinstance(n, int) or isinstance(n, bool):
                self.refuse(nid, "S231:numberDimensions is %s, and not a whole number" % jsonld.show(n), seq)
            node["S231:numberDimensions"] = n
        elif nid in self.rows:
            node["S231:numberDimensions"] = self.rows[nid]
        return True

    def condition(self, seq, nid, node, where):
        on, text = self.flag(nid, "S231:isConditionalComponent", seq), self.one(nid, "S231:conditionalExpression", seq)
        if on is None and text is None or on is False and text is None:
            return
        if on is False:
            self.refuse(nid, "is marked as not conditional, and has the condition %s" % text, seq)
            return
        if text is None:
            text = self.reply("expressions", where, seq, "%s is conditional, and the file gives no condition" % where)
            if text is None:
                return
            self.assume(nid, "its condition is %s, from the answers file" % text)
        if on is None:
            self.assume(nid, "it is conditional, since it has a condition, though it is not marked so")
        if isinstance(text, bool):
            text = "true" if text else "false"
        if not isinstance(text, str):
            self.refuse(nid, "its condition is %s, and not an expression" % text, seq)
            return
        e = self.expr(seq, text, "Boolean", where, where)
        if e is not None:
            node["S231:isConditionalComponent"] = True
            node["S231:conditionalExpression"] = e

    def bounds(self, seq, nid, node, t, where, array):
        for side in ("min", "max"):
            v = self.one(nid, "S231:" + side, seq)
            if v is None:
                continue
            if isinstance(v, bool) or t not in ("Real", "Integer"):
                self.refuse(nid, "S231:%s is %s, which is no bound of a %s" % (side, v, t), seq)
            elif isinstance(v, str):
                each = re.fullmatch(r"\s*fill\s*\(([^,()]+),(.*)\)\s*", v) if array else None     # one bound, said of each element
                if each and [p.strip() for p in g.split_top(each.group(2))] != g.split_top(g.strip_size(
                        node.get("S231:sizeOfDimensions", ""))):
                    each = None                         # of another size than the array: it is held to that as it is
                e = self.expr(seq, each.group(1).strip() if each else v, "Real", where + " (its %s)" % side, None, "each" if array else False)
                if e is not None:
                    node["S231:" + side] = e
            else:
                node["S231:" + side] = v

    def unit_symbol(self, seq, nid, prop):
        """The CDL symbol of the unit one property names, or None."""
        vals = self.src.get(nid, prop)
        if vals in ([], [""]):                          # Modelica's "" is no unit
            return None
        v = vals[0] if len(vals) == 1 else None
        if isinstance(v, Typed):
            v = self.scalar(v, nid, prop, seq)
        if isinstance(v, Ref):
            key = tail(v) if "#" in v else urllib.parse.unquote(re.split(r"[/:]", v, maxsplit=0)[-1])
            if v.startswith(cxf.S231):
                key = urllib.parse.unquote(v[len(cxf.S231):])
            known = v.startswith(("http://qudt.org/vocab/unit", "https://qudt.org/vocab/unit", cxf.S231, "http://data.ashrae.org/S231P#"))
            sym = g.UNITS.get(QUDT_UNITS.get(key, key)) if known else None
        else:
            sym = g.MODELICA_UNITS.get(v) if isinstance(v, str) else None
        if sym is None or sym != "K" and sym not in g.NO_HAYSTACK_UNIT and sym not in g.XETO_UNIT:
            self.refuse(nid, "its unit %s is not one that is read; CDL values are in SI units" % jsonld.show(vals), seq)
        return sym

    def units_of(self, seq, nid):
        """(symbol, quantity, whether it is marked a difference) a node declares, however it is spelled."""
        syms = {}
        for prop in UNIT_PROPS:
            s = self.unit_symbol(seq, nid, prop)
            if s is not None:
                syms.setdefault(s, prop)
        if not syms and "LBL:unit" in self.src.nodes[nid]:
            s = self.unit_symbol(seq, nid, "LBL:unit")
            if s is not None:
                syms[s] = "LBL:unit"
        if len(syms) > 1:
            self.refuse(nid, "has two units, %s" % " and ".join(sorted(syms)), seq)
        kinds = []
        for prop in QUANTITY_PROPS:
            v = self.one(nid, prop, seq)
            if v is None or v == "":
                continue
            kind = tail(v) if isinstance(v, Ref) else v
            if not isinstance(kind, str) or not IDENT.fullmatch(kind):
                self.refuse(nid, "%s is %s, which names no quantity" % (prop, jsonld.show(v)), seq)
                continue
            kinds.append(kind)
        delta = self.flag(nid, "qudt:isDeltaQuantity", seq)
        if len(set(kinds)) > 1:
            self.refuse(nid, "has two quantities, %s" % " and ".join(sorted(set(kinds))), seq)
        sym = next(iter(syms), None)
        if sym is not None and kinds and QUANTITY_UNIT.get(kinds[0], sym) != sym:
            self.refuse(nid, "has the unit %s and the quantity %s, which is not counted in it" % (sym, kinds[0]), seq)
        return next(iter(syms), None), (kinds or [None])[0], delta

    def unit(self, seq, nid, name, node, t):
        """Copy a declared unit and quantity. A kelvin must say whether it is a temperature or a difference."""
        sym, kind, delta = self.units_of(seq, nid)
        if t == "Boolean" and sym not in (None, "1"):
            self.refuse(nid, "has the unit %s and is a Boolean" % sym, seq)
        elif t == "Boolean" and kind:
            self.refuse(nid, "has the quantity %s and is a Boolean" % kind, seq)
        if t != "Real" and sym in (None, "1") and kind is None and not delta:
            if sym:
                node["qudt:hasUnit"] = {"@id": "http://qudt.org/vocab/unit#UNITLESS"}
            return
        mbl = None
        if kind == "PressureDifference" or kind == "Pressure" and delta:
            kind, mbl = "Pressure", "PressureDifference"
        elif kind in ("ThermodynamicTemperature", "Temperature") and delta:
            kind = "TemperatureDifference"
        elif delta is not None:
            if delta != (kind == "TemperatureDifference"):
                self.leave(nid, "qudt:isDeltaQuantity")
        if sym is not None:
            node["qudt:hasUnit"] = {"@id": "http://qudt.org/vocab/unit#" + UNIT_KEYS[sym]}
        if kind is not None:
            node["qudt:hasQuantityKind"] = {"@id": "http://qudt.org/vocab/quantitykind#" + kind}
        q = None
        if sym == "K" and g.QUANTITY.get(kind) not in g.XETO_KELVIN:
            q = self.kelvin(seq, nid, name)
        if q or mbl:
            seq.quantity[name] = (q, mbl)

    def kelvin(self, seq, nid, name):
        """What a K slot with no quantity is: by its display unit, as the generator reads MBL's, else asked."""
        key = "%s.%s" % (seq.spec, name)
        if key not in self.answers.get("quantities", {}):
            for prop in ("S231:displayUnit", "S231:hasDisplayUnit"):
                v = self.src.nodes[nid].get(prop, [])
                shown = {"DEG_C": "degC", "degC": "degC", "K": "K"}.get(tail(v[0])) if len(v) == 1 and isinstance(v[0], str) else None
                if shown:
                    q = g.DISPLAY_QUANTITY[shown]
                    self.assume(nid, "it is a temperature%s, since it is shown in %s" % (
                        " difference" if q == "temperatureDifferential" else "", shown))
                    return q
        a = self.reply("quantities", key, seq, "%s is in K, and nothing says whether it is a temperature or a temperature "
                       "difference" % key, sorted(TEMPERATURE))
        if a is None:
            return None
        if a not in TEMPERATURE:
            self.refuse("the answers file", "quantities.%s is %s, and not temperature or difference" % (key, a), seq)
            return None
        self.assume(nid, "it is a %s, from the answers file" % {"difference": "temperature difference"}.get(a, a))
        return TEMPERATURE[a]

    # ---- values and expressions ----

    def value(self, seq, nid, prop, t, where, array):
        """A parameter's value as read_class takes it: a number, a bool or an expression's text; None for none. `array`
        is True when it must be an array, and "each" when a block that is an array takes one value or one per element."""
        vals = self.src.get(nid, prop)
        if not vals:
            if prop in self.src.nodes[nid]:
                self.refuse(nid, "%s is empty" % prop, seq)
            return None
        if len(vals) > 1 or isinstance(vals[0], jsonld.List):
            if not array:
                self.refuse(nid, "%s has %d values, where one is read: %s" % (prop, len(vals), jsonld.show(vals)), seq)
                return None
            if len(vals) > 1:
                self.assume(nid, "its %d values are in the order the file lists them; JSON-LD gives an array no order, "
                                 "only a @list" % len(vals))
                vals = [jsonld.List(vals)]
            text = self.brace(seq, nid, prop, vals[0], t, where)
            return None if text is None else self.expr(seq, text, t, where, None, array)
        v = self.scalar(vals[0], nid, prop, seq)
        if v is None:
            return None
        if t == "String":
            if not isinstance(v, str) or isinstance(v, Ref):
                self.refuse(nid, "%s is %s, and not text" % (prop, jsonld.show(v)), seq)
                return None
            return self.message(seq, nid, v)
        if isinstance(v, Ref):
            if t not in self.enums or self.dotted(tail(v))[1] is None:
                self.refuse(nid, "%s is %s, a reference to another node and no value of a %s" % (prop, v, t), seq)
                return None
            v = Ref(tail(v))                            # an enumeration item given as a node
        if isinstance(v, str):
            return self.expr(seq, str(v), t, where, where, array)
        ok = isinstance(v, bool) if t == "Boolean" else not isinstance(v, bool) and (
            t == "Real" or t == "Integer" and float(v).is_integer())
        if not ok or array is True:
            self.refuse(nid, "%s is %s, which is no value of %s %s" % (prop, jsonld.show(v), "an array of" if array is True
                                                                       else "a", t), seq)
            return None
        return v

    def brace(self, seq, nid, prop, xs, t, where):
        """A @list as the array literal of the expression grammar."""
        out = []
        for x in xs:
            if isinstance(x, jsonld.List):
                e = self.brace(seq, nid, prop, x, t, where)
            else:
                e = self.scalar(x, nid, prop, seq)
                e = None if e is None else num_text(e) if not isinstance(e, str) else str(e)
            if e is None:
                return None
            out.append(e)
        return "{%s}" % ", ".join(out)

    def message(self, seq, nid, text):
        """A String parameter's text. Modelica writes one in quotes, and some tools keep them."""
        t = text.strip()
        if len(t) > 1 and t[0] == t[-1] == '"':
            try:
                t = re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t", "r": "\r"}.get(m.group(1), m.group(1)), t[1:-1], flags=re.S)
            except re.error:
                pass
        elif t in seq.types:
            self.refuse(nid, "its text %s is also the name of a parameter; which is meant is not said" % t, seq)
            return None
        elif t != text:
            self.change(nid, text, t, "spaces around the text are left out")
        return t

    def dotted(self, name):
        """(full name, the enumeration that holds it or None for a constant) of a dotted name; (None, None) when it is
        neither. CDL.Types.X may stand for Buildings.Controls.OBC.CDL.Types.X."""
        for full in (name, g.OBC + name):
            owner, _, item = full.rpartition(".")
            if owner in self.enums and item in self.facts[owner].items:
                return full, owner
            if full in self.consts or g._cdl_constant(full, full) is not None:
                return full, None
        return None, None

    def expr(self, seq, text, t, where, key, array=False):
        """An expression's text, checked: in the grammar, every name known, and of the type it is used as. `key` names
        it in the answers file, for an expression a converter lost."""
        if key is not None and re.search(r"(?<![\w.])undefined(?![\w.])", text):
            a = self.reply("expressions", key, seq, "%s is given as %r; the word undefined is what a converter leaves when it "
                           "loses an expression" % (key, text))
            if a is None:
                return None
            self.assume(where, "its expression is %s, from the answers file, where the file has %s" % (a, text))
            text = str(a)
        was, text = text, bang(text)
        if text != was:
            self.assume(where, "the expression %s is read as %s" % (was, text))
        if not text.isascii():
            self.refuse(where, "the expression %r holds a character CDL does not" % text, seq)
            return None
        text = " ".join(text.split())
        if depth(text) > MAX_DEPTH:
            self.refuse(where, "the expression %r is nested too deep" % (text[:60] + "..."), seq)
            return None
        try:
            names = cxf.names(text)
        except CxfError as e:
            self.refuse(where, str(e), seq)
            return None
        swap = {}
        for n in names:
            if "." in n:
                full = self.dotted(n)[0]
                if full is None:
                    self.refuse(where, "the expression %r names %s, which is no enumeration item or constant this repo knows"
                                % (text, n), seq)
                    return None
                if full != n:
                    swap[n] = full
                    self.assume(where, "%s is %s" % (n, full))
            elif seq.renamed.get(n, n) not in seq.types:
                self.refuse(where, "the expression %r names %s, which is no parameter of the class%s" % (
                    text, n, ", though the block around it has one" if seq.home is not None and n in seq.home.types else ""), seq)
                return None
            elif n in seq.renamed:
                swap[n] = seq.renamed[n]
        if swap:
            text = re.sub(r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*", lambda m: swap.get(m.group(0), m.group(0)), text)
        if any(n in seq.types and seq.types[n] is None for n in cxf.names(text)):
            return text                                 # tried once its parameters have types
        why = self.mistyped(seq, text, t, array)
        if why:
            self.refuse(where, why, seq)
            return None
        return text

    def dimensions(self, seq, text):
        """How many dimensions an expression has, 0 when its type is not known yet or it is empty."""
        try:
            kind, dims = cxf_types.type_of(text, {n: (x, seq.dims.get(n, 0)) for n, x in seq.types.items()}, self.item_type)
            return dims if kind else 0
        except (CxfError, TypeError):
            return 0

    def item(self, lit):
        full, owner = self.dotted(lit)
        if full is None:
            return None
        if owner:
            return full.rpartition(".")[2]
        return self.consts[full] if full in self.consts else g._cdl_constant(full, full)

    def item_type(self, lit):
        """The type of a dotted name in an expression."""
        full, owner = self.dotted(lit)
        if full is None or owner:
            return full and (owner, 0)
        v = self.item(full)
        return "Boolean" if isinstance(v, bool) else "Integer" if float(v).is_integer() else "Real", 0

    def mistyped(self, seq, text, t, array):
        """Why an expression is not of type `t`, whatever its parameters are, or None."""
        try:
            kind, dims = cxf_types.type_of(text, {n: (x, seq.dims.get(n, 0)) for n, x in seq.types.items()}, self.item_type)
            if not [n for n in cxf.names(text) if "." not in n]:
                cxf.evaluate(text, {}, self.item)       # it has one value, which may divide by zero
        except CxfError as e:
            return str(e)
        if array is True and not dims:
            return "the expression %r is one value, and an array is needed" % text
        if kind in ("", t) and (array or not dims) or kind == "Integer" and t == "Real" and (array or not dims):
            return None
        if kind == "Real" and t == "Integer" and (array or not dims):
            return "the expression %r is a Real, and an Integer is whole" % text
        if kind in self.enums and t in self.enums and kind != t:
            return "the expression %r gives an item of %s, where one of %s is needed" % (text, kind, t)
        return "the expression %r is no value of a %s" % (text, t)

    def block(self, seq, k, doc, root):
        node = {"@id": "%s%s.%s" % (BASE, seq.path, k.name), "@type": BASE + k.cls}
        doc[k.name] = node
        root.setdefault(CONTAINS, []).append({"@id": node["@id"]})
        where = "%s.%s" % (seq.spec, k.name)
        vector = self.array(seq, k.id, node, where)
        self.condition(seq, k.id, node, where)
        self.common(seq, k.id, node)
        if self.access(seq, k.id) == "protected":
            node["S231:accessSpecifier"] = "protected"
        for n, nid in k.members.items():
            if nid not in self.src.nodes:
                continue                                # only listed: the class says what it is
            what = self.class_member(k, n)
            m = {"@id": "%s.%s" % (node["@id"], n)}
            if k.here:
                if what[0] in ("param", "const") and what[1] and self.outside(k.sub, n):
                    m["S231:value"] = self.value(seq, nid, "S231:value", what[1], "%s.%s" % (k.sub.spec, n), "each" if vector else what[2])
                    self.in_unit(seq, nid, self.units_of(k.sub, nid)[0], m["S231:value"])
                    if self.flag(nid, "S231:isFinal", seq):
                        m["S231:isFinal"] = True
            elif what[0] in ("in", "out"):
                self.kid_port(seq, k, n, nid, what, m)
            else:
                self.kid_param(seq, k, n, nid, what, m, where, vector)
            if len(m) > 1:
                node.setdefault("S231:hasInstance", []).append({"@id": m["@id"]})
                doc["%s.%s" % (k.name, n)] = m

    def class_member(self, k, n):
        """(in, out, param or const; CDL type; array; unit; quantity) of one member of a contained block's class."""
        kind = self.class_members(k)[n]
        if k.sub is not None:
            nid = k.sub.members[n][0]
            array = self.src.nodes[nid].get("S231:isArray") == [True]
            unit = None if k.here else self.units_of(k.sub, nid)[0]
            if kind in ("in", "out"):
                declared = [self.data_type(t) for t in self.src.nodes[nid].get("S231:isOfDataType", [])]
                return kind, self.port_type(nid)[1] or (declared or [None])[0], array, unit
            return kind, k.sub.types.get(n), array, unit
        ci = self.facts[k.cls]
        x = ci.conn(n) or ci.param(n)
        return kind, x.dtype, x.raw_size is not None, x.unit

    def in_unit(self, seq, nid, unit, v):
        """Hold a parameter's unit to that of the parameter it is given, when its value is one by name."""
        mine = self.units_of(seq, seq.members[v][0])[0] if isinstance(v, str) and v in seq.types else None
        if None in (unit, mine) or unit == mine:
            return
        if "1" in (unit, mine):                         # MBL itself gives a parameter in 1 to one in 1/K
            self.assume(nid, "it is in %s, and is given %s, which is in %s" % (unit, v, mine))
        else:
            self.refuse(nid, "is in %s, and is given %s, which is in %s" % (unit, v, mine), seq)

    def same_as_class(self, k, n, v):
        """Whether a value is the one the block's class gives the parameter itself. One that names a parameter is not taken
        for the same, since the two names may mean two things."""
        if k.sub is None:
            p = self.facts[k.cls].param(n)
            own = p.val if p.val is not None else p.expr
        else:
            vals = self.src.nodes[k.sub.members[n][0]].get("S231:value", [])
            own = self.scalar(vals[0], k.sub.members[n][0], "S231:value") if len(vals) == 1 else None
        if None in (own, v):
            return False
        a, b = [self.settle(x, {}) if isinstance(x, str) else float(x) if not isinstance(x, bool) else x for x in (own, v)]
        return a is not None and type(a) is type(b) and a == b

    def fixed(self, k, n):
        """How a class keeps a parameter from the blocks that use it: final, protected or not at all."""
        if k.sub is None:
            p = self.facts[k.cls].param(n)
            final, hidden = p.final, p.protected
        else:
            node = self.src.nodes[k.sub.members[n][0]]
            final, hidden = node.get("S231:isFinal") == [True], node.get("S231:accessSpecifier") == ["protected"]
        return "a final parameter" if final else "a protected parameter" if hidden else None

    def agree(self, seq, k, n, nid, what):
        """Check what a node says of a contained block's member against the class."""
        kind, dtype, array, _unit = what
        types = self.src.types(nid)
        want = {"in": ["S231:%sInput" % dtype], "out": ["S231:%sOutput" % dtype]}.get(kind, ["S231:Parameter", "S231:Constant"])
        odd = [t for t in types if t not in want and (t.startswith("S231:") or self.data_type(t) != dtype)]
        odd += [d for d in self.refs(nid, "S231:isOfDataType", seq) if self.data_type(d) != dtype]
        if odd and dtype is not None:
            self.refuse(nid, "is of type %s, and %s of %s is a %s %s" % (
                ", ".join(odd), n, k.cls if k.sub is None else k.sub.id, dtype,
                {"in": "input", "out": "output"}.get(kind, "parameter")), seq)
        if self.flag(nid, "S231:isArray", seq) and not array:
            self.refuse(nid, "is an array, and %s of %s is not" % (n, k.cls if k.sub is None else k.sub.id), seq)

    def kid_port(self, seq, k, n, nid, what, m):
        self.agree(seq, k, n, nid, what)
        if "S231:value" in self.src.nodes[nid]:
            self.src.get(nid, "S231:value")
            self.refuse(nid, "is a connector with a value", seq)
        for p in ("S231:isConditionalComponent", "S231:conditionalExpression"):
            if self.src.get(nid, p) not in ([], [False]):
                self.refuse(nid, "has a condition of its own, which only its class can give", seq)
                break
        sym, kind, _ = self.units_of(seq, nid)
        self.leave(nid, *QUANTITY_PROPS, "qudt:isDeltaQuantity")
        if sym is None:
            return
        if what[3] is not None and what[3] != sym:
            self.refuse(nid, "has the unit %s, and its class gives %s the unit %s" % (sym, n, what[3]), seq)
        elif what[3] is None and what[1] == "Real" and k.sub is None:
            m["qudt:hasUnit"] = {"@id": "http://qudt.org/vocab/unit#" + UNIT_KEYS[sym]}
        elif what[3] is None:
            self.leave(nid, *UNIT_PROPS, "LBL:unit")

    def kid_param(self, seq, k, n, nid, what, m, where, vector):
        self.agree(seq, k, n, nid, what)
        sym, kind, _ = self.units_of(seq, nid)
        if sym is not None and what[3] is not None and what[3] != sym:
            self.refuse(nid, "has the unit %s, and its class gives %s the unit %s" % (sym, n, what[3]), seq)
        if sym is None or what[3] is None:
            self.leave(nid, *UNIT_PROPS, "LBL:unit")
        self.leave(nid, *QUANTITY_PROPS, "qudt:isDeltaQuantity")
        for p in ("S231:isConditionalComponent", "S231:conditionalExpression"):
            if self.src.get(nid, p) not in ([], [False]):
                self.refuse(nid, "is a parameter with a condition", seq)
                break
        v = self.value(seq, nid, "S231:value", what[1], "%s.%s" % (where, n),
                       "each" if vector else what[2])
        if v is not None:
            fixed = self.fixed(k, n)
            if (what[0] == "const" or fixed) and self.same_as_class(k, n, v):
                self.assume(nid, "it repeats the value its class gives it")
                return
            if what[0] == "const" or fixed:
                self.refuse(nid, "gives a value to %s, %s of its class" % (n, fixed or "a constant"), seq)
            m["S231:value"] = v
            self.in_unit(seq, nid, sym or what[3], v)
        final = self.flag(nid, "S231:isFinal", seq)
        if final and v is not None:
            m["S231:isFinal"] = True
        elif final:
            self.leave(nid, "S231:isFinal")

    # ---- what no step read ----

    def sweep(self):
        """Every property nothing ticked: refused, or listed in the report."""
        skip = {n for s in self.seqs.values() if s.bad or s.open for n in self.reach(s.id)}
        skip |= {n for h in self.given_up for n in self.reach(h)}
        for nid, props in self.src.nodes.items():
            if nid in self.seen or nid in self.seqs or nid in skip:
                continue
            what = self.stranger(nid, props)
            if what:
                skip.update(what)
        for nid, props in self.src.nodes.items():
            if nid in skip:
                continue
            for p, v in props.items():
                if (nid, p) in self.src.used:
                    continue
                if p in NOT_KEPT:
                    self.not_kept.setdefault(p, []).append({"id": nid, "value": [plain(str(x)) for x in v]})
                elif p.startswith(("S231:", "qudt:")):
                    self.refuse(nid, "%s is not read%s" % (p, "" if not v else ": " + jsonld.show(v)))
                elif p == "@type":
                    self.refuse(nid, "its type %s is not read" % jsonld.show(v))
                else:
                    at = self.ends.get(nid)
                    self.annotations.append({"at": "%s.%s" % (at[0].spec, at[1]) if at else self.seqs[nid].spec
                                             if nid in self.seqs else nid, "id": nid, "property": p,
                                             "value": ["%s (%s)" % (x.value, x.type) if isinstance(x, Typed) else str(x) for x in v]})

    def reach(self, nid):
        """A node and every node it lists, down: what belongs to a class that was given up on is not news."""
        out, todo = set(), [nid]
        while todo:
            x = todo.pop()
            if x not in out:
                out.add(x)
                todo += [v for p in MEMBERS + (CONTAINS,) for v in self.src.nodes.get(x, {}).get(p, []) if isinstance(v, Ref)]
        return out

    def stranger(self, nid, props):
        """A node no class of the files holds. A definition this repo already has is noted; a block, connector or
        parameter on its own is refused; anything else goes on to the report property by property. Answers the nodes
        that are dealt with."""
        types = props.get("@type", [])
        name = tail(nid)
        word = re.split(r"[./#:]", name)[-1]

        def known():                                    # what else it says is reported or refused
            self.src.types(nid)
            if props.get("S231:value") == [word]:
                self.src.get(nid, "S231:value")         # its own name again
            return set()
        if set(types) & {"S231:Block", "S231:ElementaryBlock"}:
            if CONTAINS in props:
                return {nid}                            # refused when the classes were found
            if name in self.known or g.OBC + name in self.known:
                group, todo = set(), [nid]
                while todo:
                    x = todo.pop()
                    if x not in group and x not in self.seen:
                        group.add(x)
                        todo += [v for p in MEMBERS for v in self.src.nodes.get(x, {}).get(p, []) if isinstance(v, Ref)]
                self.notes.append({"at": nid, "what": "a definition of %s with its %d nodes: this repo's own facts on the class "
                                                      "are used, and the file's are not compared with them" % (name, len(group)),
                                   "nodes": sorted(group)})
                return group
            self.refuse(nid, "is a block that holds no blocks, and is no class this repo knows")
            return {nid}
        if {"S231:EnumerationType", "S231:EnumerationDatatype"} & set(types):
            if name in self.enums or g.OBC + name in self.enums:
                self.notes.append({"at": nid, "what": "a definition of the enumeration %s: this repo's own is used" % name})
                return known()
            self.refuse(nid, "is an enumeration this repo does not have")
            return {nid}
        owner = next((e for x in [name.rpartition(".")[0]] + [tail(t) for t in types] for e in (x, g.OBC + x) if e in self.enums), None)
        if owner is not None:
            if word not in self.facts[owner].items or self.dotted(name)[1] not in (None, owner):
                self.refuse(nid, "is no item of the enumeration %s" % owner)
                return {nid}
            self.notes.append({"at": nid, "what": "an item of the enumeration %s: this repo's own is used" % owner})
            return known()
        read = [p for p in props if p.startswith(("S231:", "qudt:")) and p not in NOT_KEPT]
        if types or read:
            self.refuse(nid, "belongs to no block of the files%s" % (
                "" if not types else "; its type is " + ", ".join(types)))
            return {nid}
        self.notes.append({"at": nid, "what": "a node no block uses"})
        return set()

    # ---- the lib ----

    def order(self):
        """The classes with each after the ones it uses."""
        out, state = [], {}

        def visit(s, stack):
            if state.get(s.path) == 2:
                return
            if state.get(s.path) == 1:
                loop = [x.spec for x in stack[stack.index(s):]] + [s.spec]
                self.refuse(s.id, "holds itself: %s" % " holds ".join(loop), s)
                return
            state[s.path] = 1
            for k in s.kids.values():
                if k.sub is not None:
                    visit(k.sub, stack + [s])
            state[s.path] = 2
            out.append(s)
        for s in self.seqs.values():
            visit(s, [])
        return out

    def build(self):
        """Units, orientation and bounds in the generator's order, each class checked and written."""
        classes = dict(self.facts)
        order = self.order()

        def ready(s):
            s.bad = s.bad or s.ci is None or any(k.sub is not None and k.sub.bad for k in s.kids.values())
            return not s.bad

        def step(s, f):
            try:
                f()
            except CxfError as e:
                self.refuse(s.id, self.own(str(e), s), s)
                classes.pop(s.path, None)
        for s in order:
            if ready(s):
                classes[s.path] = s.ci
        for s in order:
            if ready(s):
                s.whole = copy.deepcopy(s.ci)
                step(s, lambda: g.unroll_element_sinks(s.ci, classes))
        for s in order:
            if not ready(s):
                classes.pop(s.path, None)
        for path, e in g.infer_bound_units(classes).items():
            s = next(x for x in order if x.path == path)
            self.refuse(s.id, self.own(str(e), s), s)
        for s in order:
            if ready(s):
                step(s, lambda: g.orient(s.ci, classes))
            else:
                classes.pop(s.path, None)
        allc = dict(classes, **hxemit.composed(classes, self.mapped))
        cache = {}, {}
        for s in order:
            if ready(s):
                step(s, lambda: self.check(s, allc, cache))
        for s in order:
            if not ready(s):
                classes.pop(s.path, None)
                allc.pop(s.path, None)
        g.propagate_bounds(classes)
        for s in order:
            if ready(s):
                self.switched(s, classes)
        expand = g.expanding(allc, self.mapped)
        stamp = g.load_stamp()
        for s in order:
            if ready(s):
                step(s, lambda: self.emit(s, allc, stamp, s.path in expand))

    def switched(self, s, classes):
        """Say when a parameter is used at all, where its own default breaks a bound it takes from a block inside: the resolver
        does not judge the default of one that is off. LBNL's plant gives 0 to the Td of a PI loop. CXF does not say it, so it
        is worked out of the blocks, and only when each thing that names the parameter is a block that says when it uses it."""
        for p in s.ci.params:
            odd = [n for side, n in (("min", p.vmin), ("max", p.vmax)) if getattr(p, side + "_via", None) and isinstance(p.val, float)
                   and (p.val < n if side == "min" else p.val > n)]
            if not odd or p.enable:
                continue
            word = re.compile(r"(?<![\w.])%s(?![\w.])" % p.name)
            binds = [(i, k, e) for i in s.ci.insts for k, (_, e) in i.binds.items() if e and word.search(e)]
            others = [q.expr for q in s.ci.params] + [x.cond for x in s.ci.conns + s.ci.insts] + [
                str(d) for x in s.ci.params + s.ci.conns + s.ci.insts for d in (x.size if isinstance(x.size, tuple) else (x.size,))]
            used = [getattr(classes[i.cls].param(k), "enable", None) if e.strip() == p.name else None for i, k, e in binds]
            when = [w and g.lift_guard(w, i, classes[i.cls]) for w, (i, _, _) in zip(used, binds)]
            if None in when or any(word.search(x) for x in others if x):
                self.assume("%s.%s" % (s.spec, p.name), "its default %s is outside the bound %s it takes from a block inside; the "
                            "resolver asks for another value" % (num_text(p.val), num_text(odd[0])))
            else:
                p.enable = " or ".join("(%s)" % w for w in sorted(set(when))) if len(set(when)) > 1 else when[0]
                self.assume("%s.%s" % (s.spec, p.name), "its default %s is outside the bound %s of %s, which uses it only when %s" % (
                    num_text(p.val), num_text(odd[0]), " and ".join("%s.%s" % (i.name, k) for i, k, _ in binds), p.enable))

    def check(self, s, allc, cache):
        """What the mapper does not ask: both ends of a wire of one type and size, every input driven, no loop that
        nothing cuts."""
        ci, m = s.ci, hxemit.Mapper(s.ci, allc, self.mapped)
        drivers = s.drivers = {}

        def shape(ep):
            """(CDL type, dimensions left) of an endpoint."""
            parts = ep.split(".")
            heads = [g.base_name(p) for p in parts]
            n = sum(len([i for i in g.ELEMENT_INDEX.fullmatch(p[len(h):]).groups() if i]) for p, h in zip(parts, heads) if p != h)
            if len(parts) == 1:
                c, dims = ci.conn(heads[0]), 0
            else:
                i = ci.inst(heads[0])
                c, dims = allc[i.cls].conn(heads[1]), i.dims if i.size is not None else 0
            return c.dtype, dims + (c.dims if c.raw_size is not None else 0) - n
        for a, b in ci.edges:
            (ta, da), (tb, db) = shape(a), shape(b)
            if ta != tb:
                raise CxfError("the wire from %s to %s joins a %s to a %s" % (a, b, ta, tb))
            if da != db:
                raise CxfError("the wire from %s to %s joins %d dimensions to %d" % (a, b, da, db))
            drivers.setdefault(".".join(g.base_name(p) for p in b.split(".")), []).append((a, b))
        for a, b in ci.edges:
            (ua, qa), (ub, qb) = self.unit_at(ci, a, allc), self.unit_at(ci, b, allc)
            cdl = [".".join([getattr(ci.inst(h), "cdl_name", h)] + r) for h, *r in (x.split(".") for x in (a, b))]
            ua, ub = [s.units.get(x.replace(" ", ""), u) for x, u in zip(cdl, (ua, ub))]
            if ua is not None and ub is not None and ua != ub:
                raise CxfError("the wire from %s to %s joins %s to %s" % (a, b, ua, ub))
            if ua == ub == "K" and None not in (qa, qb) and qa != qb:
                raise CxfError("the wire from %s to %s joins a %s to a %s" % (a, b, qa, qb))
        for i in ci.insts:
            always = (self.mapped.get(i.cls) or {}).get("requires", {}).get("linkAlways", {})
            for c in allc[i.cls].conns:
                if c.direction == "in" and c.name in always and "%s.%s" % (i.name, c.name) not in drivers:
                    self.assume("%s.%s.%s" % (s.spec, i.name, c.name), "nothing drives it, and it is held at %s"
                                % num_text(always[c.name]))
            if self.truth(i.cond, m.defaults()) is not False:
                self.unbound(s, i, allc[i.cls])
        for ep, srcs in sorted(drivers.items()):
            for n, (a, b) in enumerate(srcs):
                for c, d in srcs[:n]:
                    if b == d and self.guard(ci, a, allc) == self.guard(ci, c, allc):
                        cond = " and ".join(x for x in self.guard(ci, a, allc)[1:] if x)
                        raise CxfError("%s and %s both drive %s%s" % (c, a, b, " when " + cond if cond else ""))
        self.hold(s, ci, m.defaults(), allc, drivers, s.spec, None)
        for c in ci.conns:
            if c.direction == "in" and not any(g.base_name(a) == c.name for a, _ in ci.edges):
                self.assume("%s.%s" % (s.spec, c.name), "nothing reads this input; it stays an input of the spec")
        loop, firm = [class_facts.loop(ci, allc, self.mapped, cache[f], f) for f in (False, True)]
        if firm:
            raise CxfError("the signal loop %s goes round with no Logical.Pre or Discrete.UnitDelay to cut it, and no comparison of Reals"
                           % " -> ".join(firm + firm[:1]))
        if loop:
            self.assume(s.spec, "the signal loop %s has no Logical.Pre or Discrete.UnitDelay; the resolver cuts it at a comparison "
                                "of Reals, which is then one cycle late" % " -> ".join(loop + loop[:1]))

    @staticmethod
    def guard(ci, ep, allc):
        """(the block, its condition, its connector's own) of an endpoint. The last is in the words of the block's class, so
        the block is told only when there is one."""
        head, _, last = ".".join(g.base_name(p) for p in ep.split(".")).partition(".")
        x = ci.inst(head) if last else ci.conn(head)
        own = allc[x.cls].conn(last).cond if last else None
        return head if own else None, " ".join(x.cond.split()) if x.cond else None, " ".join(own.split()) if own else None

    def there(self, ci, ep, env, subs, allc):
        """Whether an endpoint exists at a set of values, None when they do not settle it."""
        head, cond, own = self.guard(ci, ep, allc)
        held = [self.truth(cond, env), self.truth(own, subs[head]) if own else True]
        return False if False in held else None if None in held else True

    def apart(self, s, a, b):
        """Whether two conditions are never true together, whatever the parameters are; None when they are too many to try."""
        names = sorted({n for c in (a, b) for n in cxf.names(c or "true") if "." not in n})
        values = [(False, True) if s.types.get(n) == "Boolean" else self.facts[s.types[n]].items if s.types.get(n) in self.enums else None
                  for n in names]
        if None in values or math.prod(map(len, values)) > 1024:
            return None
        return not any(self.truth(a, e) and self.truth(b, e) for e in (dict(zip(names, v)) for v in itertools.product(*values)))

    @staticmethod
    def unit_at(ci, ep, allc):
        """The unit an endpoint declares, or None, and for a kelvin whether it is a temperature or a difference."""
        head, _, last = ".".join(g.base_name(p) for p in ep.split(".")).partition(".")
        i = ci.inst(head) if last else None
        c = allc[i.cls].conn(last) if last else ci.conn(head)
        q = getattr(c, "qinferred", None) or g.QUANTITY.get(c.qkind)
        return i and i.units.get(last) or c.unit, {"temperature": q, "temperatureDifferential": "temperature difference"}.get(q)

    def truth(self, cond, env):
        """Whether a condition holds at a set of values: True, False, or None when they do not settle it."""
        v = self.settle(cond, env) if cond else True
        return v if isinstance(v, bool) else None

    def inner(self, i, sub, env, e=None):
        """The parameters of a contained block's class at the values its user binds, which are worked out at `env`; for a
        vectorized block those of its element `e`, one index for each dimension, when it is given."""
        out, todo = {}, []
        for p in sub.params:
            val, expr = i.binds.get(p.name, (None, None))
            if p.name not in i.binds:
                todo.append(p)
                continue
            v = val if val is not None else self.settle(expr, env)
            if v is None:
                continue
            if e is not None and len(shape_of(v)) > p.dims:
                for n in e:
                    v = v[n] if isinstance(v, list) and n < len(v) else None
            out[p.name] = v
        while todo:
            left = []
            for p in todo:
                try:
                    v = p.val if p.val is not None or p.expr is None else cxf.evaluate(p.expr, out, self.item)
                except CxfError:
                    left.append(p)
                    continue
                if v is not None:
                    out[p.name] = v
            if len(left) == len(todo):
                break
            todo = left[::-1]
        return out

    def settle(self, expr, env):
        """An expression's value at a set of values, or None when they do not settle it."""
        try:
            return cxf.evaluate(expr, env, self.item)
        except CxfError:
            return None

    def undone(self, expr, env):
        """Why an expression has no value though every name in it has one, or None."""
        if any("." not in n and n not in env for n in cxf.names(expr)):
            return None
        try:
            cxf.evaluate(expr, env, self.item)
        except CxfError as e:
            return str(e)
        return None

    def extent(self, size, env):
        """An array's size in each dimension at a set of values, each None when they do not settle it; () for a scalar."""
        out = [self.settle(str(d), env) for d in (size if isinstance(size, tuple) else () if size is None else (size,))]
        return tuple(v if isinstance(v, float) else None for v in out)

    def span(self, ci, ep, env, subs, allc):
        """The size of what one end of a wire names, after its element indexes. An index past the end raises."""
        parts = ep.split(".")
        heads = [g.base_name(p) for p in parts]
        i = ci.inst(heads[0]) if len(parts) == 2 else None
        sizes = [self.extent(i.size, env), self.extent(allc[i.cls].conn(heads[1]).size, subs[i.name])] if i is not None else \
            [self.extent(ci.conn(heads[0]).size, env)]
        out = ()
        for p, h, size in zip(parts, heads, sizes):
            idx = [int(x) for x in g.ELEMENT_INDEX.fullmatch(p[len(h):]).groups() if x] if p != h else []
            for n, most in zip(idx, size):
                if n < 1 or most is not None and n > most:
                    raise CxfError("%s is none of the %s elements of %s" % (ep, "" if most is None else num_text(most),
                                                                            ".".join(heads)))
            out += size[len(idx):]
        return out

    def hold(self, s, ci, env, allc, drivers, at, seen):
        """Hold a class to what its parameters come to at one set of values: sizes, whole numbers, bounds, and one driver
        for every input. Then the same for each class of the files it uses, at the values it gives it."""
        def no(why):
            self.refuse(at, why, s)

        def agree(a, b):
            return len(a) == len(b) and all(None in (x, y) or x == y for x, y in zip(a, b))
        nested = seen is not None
        if not nested:
            self.inside = seen = {}
        say = lambda v: ",".join("?" if x is None else num_text(x) for x in v)  # noqa: E731
        subs = {i.name: self.inner(i, allc[i.cls], env) for i in ci.insts}
        on = {i.name: self.truth(i.cond, env) is not False for i in ci.insts}
        for x in ci.params + ci.conns + ci.insts:
            size = self.extent(x.size, env)
            if any(n is not None and (n < 0 or not n.is_integer()) for n in size) or \
                    math.prod(n for n in size if n is not None) > MAX_ELEMENTS:
                return no("the size of %s comes to %s" % (x.name, say(size)))
        for p in ci.params:
            self.fits(no, p.name, p, env.get(p.name), self.extent(p.size, env), env)
            if p.expr is not None and p.name not in env and p.dtype != "String" and (why := self.undone(p.expr, env)):
                no("the value of %s cannot be worked out: %s" % (p.name, why))
        for c in ci.conns:
            self.fits(no, c.name, c, None, self.extent(c.size, env), env)
        for i in ci.insts:
            for n in i.binds if on[i.name] else ():
                p = allc[i.cls].param(n)
                v, each = subs[i.name].get(n), self.extent(i.size, env)
                size = self.extent(p.size, subs[i.name])
                if v is None and p.dtype != "String" and i.binds[n][1] is not None and (why := self.undone(i.binds[n][1], env)):
                    no("the value of %s.%s cannot be worked out: %s" % (i.name, n, why))
                if each and isinstance(v, list) and len(shape_of(v)) != len(size):
                    size = each + size                  # a value for each element of a vectorized block
                off = getattr(p, "enable", None) and self.truth(p.enable, subs[i.name]) is False
                self.fits(no, "%s.%s" % (i.name, n), p, v, size, subs[i.name], off)
        for k in s.kids.values() if not nested else ():
            i = s.whole.inst(k.name)
            for nid, port, index in k.parts:
                size = self.extent(i.size, env) + self.extent(
                    allc[i.cls].conn(port).size, subs.get(i.name) or self.inner(i, allc[i.cls], env))
                if len(index) != len(size) or any(x < 1 or n is not None and x > n for x, n in zip(index, size)):
                    self.refuse(nid, "is none of the elements of %s.%s, whose size is %s" % (k.name, port, say(size)), s)
            size = self.extent(s.whole.inst(k.name).size, env) if k.elements else ()
            for nid, index in k.elements:
                if len(index) != len(size) or any(x < 1 or n is not None and x > n for x, n in zip(index, size)):
                    self.refuse(nid, "is none of the elements of %s, whose size is %s" % (k.name, say(size)), s)
        # s.whole still has the blocks that unrolling splits: the sizes a file gives are its
        whole = s.whole if not nested else ci
        wide = {i.name: subs.get(i.name) or self.inner(i, allc[i.cls], env) for i in whole.insts}
        for a, b in whole.edges:
            x, y = self.span(whole, a, env, wide, allc), self.span(whole, b, env, wide, allc)
            if not agree(x, y):
                no("the wire between %s and %s joins the size %s to the size %s" % (a, b, say(x), say(y)))
            elif None in x + y and not nested:
                self.assume("%s, %s" % (at, a), "whether its size is that of %s cannot be told at the parameters' defaults" % b)
        sinks = [(c.name, None, c, c.cond) for c in ci.conns if c.direction == "out"]
        sinks += [("%s.%s" % (i.name, c.name), i, c, i.cond) for i in ci.insts for c in allc[i.cls].conns if c.direction == "in"]
        for ep, i, c, cond in sinks:
            self.driven(s, ci, ep, i, c, cond, env, subs, allc, drivers.get(ep, []), at, nested)
        for i in ci.insts:
            sub = next((x for x in self.seqs.values() if x.path == i.cls), None)
            if sub is None or not on[i.name]:
                continue
            count = self.extent(i.size, env)
            each = count and None not in count and any(isinstance(v, list) for v in subs[i.name].values())
            for e in itertools.product(*(range(int(n)) for n in count)) if each else [None]:
                inside = self.inner(i, sub.ci, env, e)
                key = (i.cls, repr(sorted(inside.items())))
                if key in seen:
                    continue
                if len(seen) >= MAX_INSIDE:
                    self.assume("%s.%s" % (at, i.name), "its class is not checked at the values given here: there are more than %d "
                                                        "sets of them" % MAX_INSIDE)
                    break
                seen[key] = True
                self.hold(s, sub.ci, inside, allc, sub.drivers, "%s.%s%s" % (at, i.name, "" if e is None else "[%s]" % ",".join(str(n + 1) for n in e)), seen)

    def driven(self, s, ci, ep, i, c, cond, env, subs, allc, srcs, at, nested):
        """Hold one input of a block, or one output of the class, to one live driver at a set of values: for the whole of it,
        or for each element."""
        def no(why):
            self.refuse(at, why, s)

        def tell(what):
            self.assume("%s.%s" % (at, ep), what)
        here = self.truth(c.cond, subs[i.name]) if i is not None and c.cond else True
        there = self.truth(cond, env)
        size = self.extent(c.size, env if i is None else subs[i.name])
        if 0.0 in size + (self.extent(i.size, env) if i is not None else ()):
            return                                      # it has no element
        when = "the values given here" if nested else "the parameters' defaults"
        if not srcs:
            if i is not None and c.name in (self.mapped.get(i.cls) or {}).get("requires", {}).get("linkAlways", {}) or here is False:
                return
            if here is None:
                tell("nothing drives it, and it exists when %s" % c.cond)
            elif not nested or there is True:
                no("nothing drives %s" % ep)
            return
        want = int(math.prod(size)) if None not in size else None
        elements = {b for _, b in srcs if b != ep}
        if not nested and want is not None and len(elements) not in (0, want) and len(elements) == len({b for _, b in srcs}):
            return no("%d of the %d elements of %s are driven" % (len(elements), want, ep))
        if here is False or there is False:
            return                                      # a wire to what is not there is not there either
        held = [(a, b, self.there(ci, a, env, subs, allc), self.guard(ci, a, allc)) for a, b in srcs]
        for n, (a, b, live, why) in enumerate(held):
            for a2, b2, live2, why2 in held[:n]:
                if b != b2 and ep not in (b, b2):
                    continue
                if live and live2:
                    if b != b2:
                        return no("%s is driven whole, by %s, and by element" % (ep, a if b == ep else a2))
                    return no("%s and %s drive %s at once at %s" % (a2, a, b, when))
                if not nested and (why[0] or why2[0] or not self.apart(s, why[1], why2[1])) or nested and None in (live, live2) \
                        and False not in (live, live2):
                    tell("%s and %s both drive %s, and nothing shows that they never do at once" % (a2, a, b))
        whole = [live for a, b, live, _ in held if b == ep]
        if True in whole:
            return
        sure = {b for _, b, live, _ in held if b != ep and live}
        maybe = {b for _, b, live, _ in held if b != ep and live is not False}
        if len(held) == 1 and here is True and held[0][1] == ep and held[0][3] == (None, " ".join((cond or "").split()), None):
            return                                      # it and its one driver exist together
        if None in whole or None in (here, there):
            tell("whether anything drives it cannot be told at %s" % when)
        elif not maybe:
            no("nothing drives %s at %s: %s" % (ep, when, ", ".join("%s is switched off" % a for a, *_ in held)))
        elif want is None or len(sure) < want <= len(maybe):
            tell("whether all of its elements are driven cannot be told at %s" % when)
        elif len(maybe) < want:
            no("%d of the %d elements of %s are driven at %s" % (len(maybe), want, ep, when))

    def fits(self, no, at, x, v, size, env, off=False):
        """Hold one value, when there is one, to the size, the type and the bounds of what it is given to. The bounds do not
        judge one its class switches `off`, as the resolver has it: MBL gives 0 to the Td of a loop with no derivative."""
        ends = [(x.vmin, x.vmax) if isinstance(x, g.Param) else (x.cmin, x.cmax), (x.min_expr, x.max_expr)]
        lo, hi = [e if n is None and e is not None else n for n, e in zip(*ends)]
        lo, hi = [self.settle(e, env) if isinstance(e, str) else e for e in (lo, hi)]
        for side, e in (("min", lo), ("max", hi)):      # a bound for each element
            have = shape_of(v)[-x.dims:] if v is not None else size
            if isinstance(e, list) and (len(have) != len(shape_of(e)) or any(a is not None and a != b for a, b in zip(have, shape_of(e)))) \
                    and not (v is None and not size):
                return no("the %s of %s has the size %s, and %s the size %s" % (
                    side, at, ",".join(map(str, shape_of(e))), "it" if v is None else "its value",
                    ",".join("?" if y is None else num_text(y) for y in have) or "of one value"))
        los, his = [e if isinstance(e, list) else [e] for e in (lo, hi)]
        los, his = flatten(los), flatten(his)
        pairs = zip(los * (len(his) if len(los) == 1 else 1), his * (len(los) if len(his) == 1 else 1))
        for a, b in pairs:
            if isinstance(a, (int, float)) and isinstance(b, (int, float)) and a > b:
                no("the min %s of %s is over its max %s" % (num_text(a), at, num_text(b)))
                break
        if v is None:
            return
        got = tuple(float(n) for n in shape_of(v))
        if None in size and got:
            self.assume(at, "its value has the size %s, and whether that is its own size cannot be told at the parameters' defaults"
                        % ",".join(num_text(n) for n in got))
        if x.raw_size is not None or size:
            empty = 0.0 in got and (0.0 in size or None in size)
            if not empty and (len(got) != len(size) if size else not got) or any(
                    None not in (a, b) and a != b for a, b in zip(got, size)) and not empty:
                no("the value of %s has the size %s, and %s the size %s" % (
                    at, ",".join(num_text(n) for n in got) or "of one value", at.split(".")[-1],
                    ",".join("?" if n is None else num_text(n) for n in size)))
        ys = flatten(v)
        for n, y in enumerate(ys):
            if isinstance(y, bool) or not isinstance(y, (int, float)):
                continue
            lo, hi = los[n % len(los)], his[n % len(his)]
            if x.dtype == "Integer" and not float(y).is_integer():
                return no("the value of %s comes to %s, and an Integer is whole" % (at, num_text(y)))
            out = "under its min %s" % num_text(lo) if isinstance(lo, (int, float)) and y < lo else \
                "over its max %s" % num_text(hi) if isinstance(hi, (int, float)) and y > hi else None
            if out and not off:
                return no("the value %s of %s is %s" % (num_text(y), at, out))
            if out:
                self.assume(at, "its value %s is %s; its class uses it only when %s" % (num_text(y), out, x.enable))

    def unbound(self, s, i, sub):
        """A parameter a contained block leaves to its class: named when the class has a default, refused when not."""
        for p in sub.params:
            if p.name in i.binds or p.protected or getattr(p, "constant", False):
                continue
            at = "%s.%s.%s" % (s.spec, i.name, p.name)
            if p.val is not None or p.expr is not None:
                self.assume(at, "the file gives no value; its class's default is %s" % (
                    num_text(p.val) if p.val is not None else p.expr))
            elif getattr(p, "enable", None):
                self.assume(at, "the file gives no value and its class has no default; it applies when %s" % p.enable)
            else:
                raise CxfError("%s leaves %s unbound, and its class gives no default" % (i.name, p.name))

    def emit(self, s, allc, stamp, expand):
        before = len(hxemit.LITERALS)
        lines = hxemit.Mapper(s.ci, allc, self.mapped).emit(stamp, s.spec, "kw.cdl::CdlBlock", expand)
        mine = g.header(s.ci.path, stamp)[0]
        lines[lines.index(mine)] = "// GENERATED from %s in %s by cxf_import.py" % (plain(s.id), plain(s.file))
        self.verify(s, lines, allc)
        for _comp, inst, name, unit, why, _f in hxemit.LITERALS[before:]:
            if unit is None:
                self.unitless.append({"at": "%s.%s.%s" % (s.spec, inst, name), "why": why})
        s.lines = lines

    # ---- reading the finished Xeto back ----

    def verify(self, s, lines, allc):
        """Hold the written spec to the file: every block with its class, condition and values, every wire, every
        parameter and connector. A difference that is not a rounding refuses, since something was lost."""
        back = hxemit.parse_mapped("\n".join(lines), s.path, self.mapped, allc)
        unrolled = {i.name for i in s.whole.insts} - {i.name for i in s.ci.insts}
        lost = []
        by = {(c["cdlName"] or slot): c for slot, c in back["components"].items()}
        for i in s.whole.insts:
            parts = [c for n, c in by.items() if n == i.name or i.name in unrolled and n.startswith(i.name + "[")]
            if not parts:
                lost.append("the block " + i.name)
                continue
            for c in parts:
                want = g.OTHER_SPECS.get(i.cls) or g.spec_ref(i.cls)
                if c["class"] != want or (c["cond"] or None) != (i.cond or None):
                    lost.append("the class or condition of " + i.name)
                sub = allc[i.cls]
                names = g.slot_names([p.name for p in sub.params] + [x.name for x in sub.conns] + [x.name for x in sub.insts] +
                                     list(getattr(sub, "inst_names", [])), sub.path)
                one = next((x for x in s.ci.insts if x.cdl_name == c["cdlName"]), i) if i.name in unrolled else i
                for p, (val, expr) in one.binds.items():
                    self.compare(s, "%s.%s" % (one.cdl_name, p), val, expr, c["binds"].get(names[p]), lost, i.name in unrolled)
                extra = sorted(set(c["binds"]) - {names[p] for p in i.binds})
                if extra:
                    lost.append("the absence of a value on %s.%s" % (i.name, ", ".join(extra)))
        if len(by) < len(s.whole.insts):
            lost.append("a block")
        for p in s.whole.params:
            got = back["params"].get(p.name)
            if got is None or got["unit"] != p.unit or got["protected"] != p.protected or got["final"] != p.final:
                lost.append("the parameter %s or its unit" % p.name)
                continue
            for side, n, e in (("min", p.vmin, p.min_expr), ("max", p.vmax, p.max_expr)):
                w = e if n is None else num_text(n)
                if w is not None and got[side] != w:
                    lost.append("the %s of %s, written as %s" % (side, p.name, got[side]))
            if p.val is not None or p.expr is not None:
                self.compare(s, p.name, p.val, p.expr, got["default"], lost)
        for c in s.whole.conns:
            got = back["inputs" if c.direction == "in" else "outputs"].get(c.name)
            if got is None or got["type"] != c.dtype or got["unit"] != c.unit:
                lost.append("the connector %s or its unit" % c.name)
        flat = lambda x: ".".join(g.lower(g.base_name(q) if unrolled else q.replace(" ", "")) for q in x.split("."))  # noqa: E731
        want = g._conn_sets([frozenset((flat(a), flat(b))) for a, b in s.wires])
        have = g._conn_sets([frozenset(flat(x) for x in pair) for pair in back["connects"]])
        nets = lambda m: {frozenset(x for x in m if m[x] == r) for r in m.values()}  # noqa: E731
        if nets(want) != nets(have):
            lost.append("a wire: %s" % ", ".join(sorted(set(want) ^ set(have)) or ["the same ends, joined differently"]))
        if lost:
            raise CxfError("the written spec differs from the file: " + "; ".join(lost))

    def compare(self, s, at, val, expr, got, lost, split=False):
        """One value of the file against the one read back. A number may be rounded, and an expression of numbers may be
        its value; both are told. An array `split` into its elements reads back one value they share as that value."""
        def num(x):
            try:
                return float(x)
            except (TypeError, ValueError):
                return None
        if got is None:
            lost.append("the value of " + at)
            return
        got = str(got)
        if val is not None:
            if isinstance(val, bool):
                ok = got == ("true" if val else "false")
            else:
                ok = num(got) == val
                if not ok and num(got) is not None and abs(num(got) - val) <= 1e-11 * abs(val):
                    self.change("%s.%s" % (s.spec, at), num_text(val), got, "rounded to 12 digits")
                    ok = True
            if not ok:
                lost.append("the value %s of %s, written as %s" % (val, at, got))
            return
        squeeze = lambda x: re.sub(r"\s+", "", x)  # noqa: E731
        if squeeze(got) == squeeze(expr) or squeeze(expr).endswith("." + squeeze(got)) or split and g._bind_norm(got, True) == g._bind_norm(expr, True):
            return
        v = self.settle(expr, {})
        if isinstance(v, bool) and got == ("true" if v else "false") or isinstance(v, str) and got.rpartition(".")[2] == v:
            return
        if isinstance(v, float) and num(got) is not None and abs(num(got) - v) <= 1e-11 * max(abs(v), 1e-300):
            self.change("%s.%s" % (s.spec, at), expr, got, "an expression of numbers, written as its value; the expression is "
                                                           "kept beside it")
            return
        if isinstance(v, list):
            w = self.settle(got, {})
            if shape_of(v) == shape_of(w):
                pairs = list(zip(flatten(v), flatten(w)))
                if all(type(x) is type(y) and (x == y or isinstance(x, float) and abs(x - y) <= 1e-11 * abs(x)) for x, y in pairs):
                    for x, y in pairs:
                        if x != y:
                            self.change("%s.%s" % (s.spec, at), num_text(x), num_text(y), "rounded to 12 digits")
                    return
        lost.append("the expression %s of %s, written as %s" % (expr, at, got))

    def render(self):
        """The lib's files."""
        head = ["// %s: %d sequence%s imported from CXF" % (self.lib, len(self.seqs), "" if len(self.seqs) == 1 else "s")]
        head += ["//   %s, sha256 %s" % (plain(n), h) for n, h in self.files]
        head += ["// GENERATED by cxf_import.py. Import again rather than edit. Nothing here is bound to a point, and",
                 "// nothing here was checked for safety.", ""]
        body = "\n".join(head)
        for s in self.seqs.values():
            body += "\n" + "\n".join(s.lines) + "\n"
        used = set(re.findall(r"(?<![\w.@\"])@?([a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)*)::", strip_strings(body))) - {self.lib}
        depends = ["sys", "sys.comp"]
        for lib in sorted(used | {"kw.cdl"}, key=lambda x: (x.startswith("kw.cdl.g36"), x.startswith("kw.cdl"), x)):
            for d in tuple(g.OPEN_DEPENDS.get(lib, ())) + (lib,):
                if d not in depends:
                    depends.append(d)
        doc = "Imported from CXF by cxf_import.py: %s" % ", ".join(s.spec for s in self.seqs.values())
        pragma = "\n".join(head[:-1]) + "\n" + g.PRAGMA_LINE + "\n  doc: %s\n  version: \"0.0.1\"\n  depends: {\n" % g.xs(doc) \
            + "".join('    { lib: "%s" }\n' % d for d in depends) + "  }\n>\n"
        return {"lib.xeto": pragma, "sequences.xeto": body}


def strip_strings(text):
    """Xeto source with its comments and string literals cut out."""
    return re.sub(r'"(?:[^"\\]|\\.)*"|//[^\n]*', lambda m: '""' if m.group(0)[0] == '"' else "", text)


# ---- the report ----

def flat(value):
    """An annotation for a person: JSON inside a string is opened, and its filled fields listed."""
    found = []

    def walk(x, at, deep=0):
        if deep > 20:
            found.append((".".join(at[-2:]), json.dumps(x) if not isinstance(x, str) else x) if deep == 21 and not isinstance(
                x, (dict, list)) else ("", "(more, nested too deep to list here)"))
            return
        if isinstance(x, str) and x[:1] in ("[", "{"):
            try:
                x = json.loads(x)
            except (ValueError, RecursionError):
                pass
        if isinstance(x, dict):
            for k, v in x.items():
                walk(v, at + [str(k)], deep + 1)
        elif isinstance(x, list):
            for v in x:
                walk(v, at, deep + 1)
        elif x is not None:
            found.append((".".join(at[-2:]), x))
    walk(value, [])
    return ", ".join("%s %s" % f if f[0] else str(f[1]) for f in found)


def code(s):
    return "`%s`" % (plain(str(s)).replace("`", "'").replace("|", "\\|") or "(blank)")


def report_json(imp, outcome, lib):
    specs = []
    for s in imp.seqs.values():
        rec = {"spec": s.spec, "id": s.id, "file": s.file, "blocks": [], "wires": len(s.wires),
               "inputs": [n for n, (_, p) in s.members.items() if p == "S231:hasInput"],
               "outputs": [n for n, (_, p) in s.members.items() if p == "S231:hasOutput"],
               "parameters": [n for n, (_, p) in s.members.items() if p not in PORTS]}
        for k in s.kids.values():
            row = imp.mapped.get(k.cls)
            rec["blocks"].append({"name": k.name, "class": k.sub.spec if k.sub else k.cls, "runs as": g.OTHER_SPECS.get(k.cls) or (
                g.spec_ref(k.cls) if row is None or row["grade"] in ("array", "composite") else row["comp"] or "a link")})
        specs.append(rec)
    return OrderedDict([
        ("tool", "cxf_import.py"), ("lib", lib), ("outcome", outcome),
        ("files", [{"name": n, "sha256": h} for n, h in imp.files]), ("sequences", specs),
        ("refused", imp.refused), ("asked", imp.asks), ("assumed", imp.assumed), ("changed", imp.changed),
        ("annotations", imp.annotations), ("notKept", imp.not_kept), ("notes", imp.notes), ("numbersWithNoUnit", imp.unitless),
        ("remarks", [{"file": f, "key": k, "text": v} for f, k, v in imp.src.graph.notes])])


OUTCOME = {"written": "The lib is written. Read it, and this report, before you install it.",
           "refused": "No lib is written: the files hold something this tool does not read.",
           "asked": "No lib is written yet: the files leave something open. Answer it below and run the tool again."}


def report_md(r):
    """The same facts for a person. The JSON beside it holds every node id and value in full."""
    out = ["# CXF import: %s" % r["lib"], "", OUTCOME[r["outcome"]], ""]
    out += ["Nothing here is bound to a point, and nothing was checked for safety.", "", "| File | sha256 |", "|-|-|"]
    out += ["| %s | %s |" % (code(f["name"]), f["sha256"]) for f in r["files"]]

    def section(title, intro, rows):
        if rows:
            out.extend(["", "# %s (%d)" % (title, len(rows)), "", intro, ""] + rows)
    section("Refused", "Each of these stops the import.", ["- %s: %s" % (code(x["at"]), md(x["why"])) for x in r["refused"]])
    section("Asked", "Put the answers in a JSON file and pass it with `--answers`.",
            ["- %s: %s%s" % (code(x["key"]), md(x["what"]), " (%s)" % " or ".join(x["choices"]) if x.get("choices") else "")
             for x in r["asked"]])
    if r["asked"]:
        form = OrderedDict()
        for x in r["asked"]:
            form.setdefault(x["kind"], OrderedDict())[x["key"]] = ""
        out += ["", "```json"] + json.dumps(form, indent=2, ensure_ascii=True).replace("`", "\\u0060").split("\n") + ["```"]
    for s in r["sequences"]:
        out += ["", "# %s" % s["spec"], "", "From %s in %s. Blocks: %d. Wires: %d." % (
            code(s["id"]), code(s["file"]), len(s["blocks"]), s["wires"]), "",
                "Parameters: %s" % (", ".join(map(code, s["parameters"])) or "none"), "",
            "Inputs: %s" % (", ".join(map(code, s["inputs"])) or "none"), "",
            "Outputs: %s" % (", ".join(map(code, s["outputs"])) or "none"), "", "| Block | CDL class | Runs as |", "|-|-|-|"]
        out += ["| %s | %s | %s |" % (code(b["name"]), code(b["class"]), code(b["runs as"])) for b in s["blocks"]]
    section("The author's own notes", "Other vocabularies' words on the files' nodes, such as a Brick class or a unit. The lib does "
            "not carry them. They help a person bind the points.",
            ["- %s %s: %s" % (code(x["at"]), code(x["property"]), code("; ".join(flat(v) for v in x["value"]))) for x in r["annotations"]])
    section("Assumed", "What the tool read where the files left room.", ["- %s: %s" % (code(x["at"]), md(x["what"])) for x in r["assumed"]])
    section("Changed", "Names and values the lib spells differently.",
            ["- %s: %s is %s (%s)" % (code(x["at"]), code(x["file"]), code(x["lib"]), x["why"]) for x in r["changed"]])
    section("Not kept", "Properties no Xeto form carries. The JSON report lists each node and value.",
            ["- %s on %d node%s: %s" % (code(p), len(v), "" if len(v) == 1 else "s", ", ".join(code(x["id"]) for x in v[:5]) +
                                       (" and %d more" % (len(v) - 5) if len(v) > 5 else "")) for p, v in r["notKept"].items()])
    section("Numbers with no unit", "No unit in the files reaches these. They run as written, so the points bound around them must be in "
            "the unit the author meant.", ["- %s: %s" % (code(x["at"]), md(x["why"])) for x in r["numbersWithNoUnit"]])
    section("Other nodes", "Nodes outside every sequence.", ["- %s: %s" % (code(x["at"]), md(x["what"])) for x in r["notes"]])
    section("Remarks", "Keys of the files themselves.", ["- %s in %s: %s" % (code(x["key"]), code(x["file"]), code(x["text"])) for x in r["remarks"]])
    return "\n".join(out) + "\n"


def md(s):
    """Report text that may quote a file: nothing in it starts a tag, a link or a code span, and an address is code."""
    def word(w):
        if re.search(r"://|www\.|@", w):
            address, stop = re.fullmatch(r"(.*?)([,.;:]*)", w).groups()
            return code(address) + stop
        return re.sub(r"([\\`*_<>\[\]|#!&~])", r"\\\1", w)
    return " ".join(word(w) for w in plain(s).split(" "))


# ---- the command ----

def read_answers(path):
    if path is None:
        return {}
    doc, _ = jsonld.read_json(path)
    if not isinstance(doc, dict) or not all(isinstance(v, dict) for v in doc.values()) or set(doc) - set(ANSWERS):
        raise UsageError("the answers file holds %s, each an object" % ", ".join(ANSWERS))
    for kind, recs in doc.items():
        for k, v in recs.items():
            if not isinstance(v, str) or not v.strip():
                raise UsageError("%s.%s in the answers file is %s, and not text" % (kind, k, json.dumps(v)))
    return doc


def import_files(paths, lib, answers=None):
    """(the lib's files or None, the report) of the CXF in `paths`."""
    if not LIB_NAME.fullmatch(lib) or any(lib == t or lib.startswith(t + ".") for t in TAKEN_LIBS) or lib.split(".")[0] in DEVICES:
        raise UsageError("%s is no name for the lib: use lower case parts with dots between, such as acme.rules, and not one "
                           "that starts with %s or a device name of Windows" % (json.dumps(lib), ", ".join(TAKEN_LIBS)))
    graph, files = jsonld.read(paths)
    imp = Importer(Source(graph), files, lib, answers or {})
    try:
        out = imp.run()
    except RecursionError:
        out = None
        imp.refuse("the files", "a row of blocks or classes, each using the next, is too deep to follow")
    outcome = "written" if out is not None else "refused" if imp.refused else "asked"
    return out, report_json(imp, outcome, lib)


def write(out_dir, lib, files, report):
    """Write the report, and the lib when there is one. Each lands whole: written aside under `out_dir`, then renamed, so a
    link already there is replaced and never followed."""
    out_dir = pathlib.Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp = pathlib.Path(tempfile.mkdtemp(prefix=".cxf-import-", dir=out_dir))
    try:
        for ext, text in ((".json", json.dumps(report, indent=1, ensure_ascii=False) + "\n"), (".md", report_md(report))):
            f = tmp / ("report" + ext)
            f.write_text(text, encoding="utf-8", newline="\n")
            os.replace(f, out_dir / (lib + "-import" + ext))
        if files is not None:
            d = tmp / "lib"
            d.mkdir()
            for name, text in files.items():
                (d / name).write_text(text, encoding="utf-8", newline="\n")
            os.rename(d, out_dir / lib)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Import CXF, the JSON-LD form of ASHRAE Standard 231, as a Xeto lib.")
    ap.add_argument("files", nargs="+", metavar="file.jsonld")
    ap.add_argument("--lib", required=True, help="the name of the lib to write, such as acme.rules")
    ap.add_argument("--out", required=True, help="the directory to write it in")
    ap.add_argument("--answers", help="a JSON file with the answers to what an earlier run asked")
    a = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):              # a Windows console may lack a letter of a name
            stream.reconfigure(errors="backslashreplace")
    try:
        if os.path.lexists(os.path.join(a.out, a.lib)):
            raise UsageError("%s is already in %s; move it away first" % (a.lib, a.out))
        for ext in (".md", ".json"):
            if os.path.isdir(os.path.join(a.out, a.lib + "-import" + ext)):
                raise UsageError("%s-import%s in %s is a directory; move it away first" % (a.lib, ext, a.out))
        files, report = import_files(a.files, a.lib, read_answers(a.answers))
        write(a.out, a.lib, files, report)
    except (UsageError, JsonLdError) as e:
        print("cxf_import: %s" % plain(str(e)), file=sys.stderr)
        return 1 if isinstance(e, JsonLdError) else 2
    except OSError as e:
        print("cxf_import: %s" % e, file=sys.stderr)
        return 2
    for x in report["refused"]:
        print("refused: %s: %s" % (x["at"], x["why"]), file=sys.stderr)
    for x in report["asked"]:
        print("asked: %s: %s" % (x["key"], x["what"]), file=sys.stderr)
    n = len(report["sequences"])
    print("%s: %d sequence%s, %d blocks, %d wires; %d refused, %d asked. Report: %s" % (
        report["outcome"], n, "" if n == 1 else "s", sum(len(s["blocks"]) for s in report["sequences"]),
        sum(s["wires"] for s in report["sequences"]), len(report["refused"]), len(report["asked"]),
        os.path.join(a.out, a.lib + "-import.md")))
    return {"written": 0, "refused": 1, "asked": 3}[report["outcome"]]


if __name__ == "__main__":
    sys.exit(main())
