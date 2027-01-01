#!/usr/bin/env python3
#
# Copyright (c) 2027, kW Engineering
# Licensed under the Academic Free License version 3.0
#
"""The plant step of the generator: kw.cdl.g36.plant, LBNL's Guideline 36 chiller plant.

The other libs come from MBL 14.0.0. The plant comes from a later commit of MBL and of modelica-json, which
stamp_plant.json pins, because one of its classes was corrected after the release and the older modelica-json cannot
read 16 of them. The two versions meet in two places:
- The CDL elementary blocks. The plant runs on kw.cdl, generated from 14.0.0. changed_blocks compares the .mo of each
  block the plant uses at both commits, and CDL_CHANGED names each one that differs and why kw.cdl still holds for it.
- The shared G36 classes. SHARED names each one and the spec the plant lib carries it as. One whose .mo differs from
  14.0.0 takes a name of its own, so nobody takes it for common's.

  python -X utf8 src/gen/plant.py pin <run dir> <source dir> <MBL dir>   # regen_plant.sh's last step

generate.py calls generate(). A class modelica-json or the generator refuses stops it, by name.
"""
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import cxf  # noqa: E402
import cxf_source  # noqa: E402
import generate as g  # noqa: E402
import hxemit  # noqa: E402
import mjson  # noqa: E402
from cxf import CxfError  # noqa: E402

LIB = g.PLANT_LIB
PACKAGE = g.G36_PREFIX + "Plants.Chillers."
# The classes outside Plants the plant classes use, and the spec name of each in the plant lib; None keeps the
# generator's own name, for a class no other lib holds.
SHARED = {g.G36_PREFIX + "Generic.TrimAndRespond": "GenericTrimAndRespondMblMaster",
          g.OBC + "Utilities.PIDWithEnable": None}
# Each CDL elementary block the plant uses whose .mo differs between 14.0.0 and the plant's MBL, and why the comp
# kw.cdl runs it on still runs it. test_plant.py holds this table to the two checkouts.
CDL_CHANGED = {
    g.CDL_PREFIX + "Logical.TrueFalseHold":
        "The test of the hold time moved into a helper variable (MBL issue 4836). The two conditions are the same.",
    g.CDL_PREFIX + "Reals.IntegratorWithReset": "Documentation only (MBL issue 4960).",
    g.CDL_PREFIX + "Reals.PIDWithReset": "Documentation only (MBL issue 4960)."}


def load_stamp():
    return json.loads((HERE / "stamp_plant.json").read_text(encoding="utf-8"))


def rel_path(cls):
    """Where a class sits in the source directory, below cxf/ or json/."""
    return (cls[len(g.G36_PREFIX):] if cls.startswith(g.G36_PREFIX) else cls[len(g.OBC):]).replace(".", "/")


def package_classes(mbl):
    """Every class of the Chillers package outside its Validation packages, from an MBL checkout's files."""
    root = pathlib.Path(mbl)
    base = root.joinpath(*PACKAGE.rstrip(".").split("."))
    return sorted(".".join(f.relative_to(root).with_suffix("").parts) for f in base.rglob("*.mo")
                  if f.name != "package.mo" and "Validation" not in f.parts)


def pin(run, src, mbl):
    """Pin one modelica-json run into the source directory: the CXF and the pruned json of every class of the package
    and of SHARED. A class that wrote either not refuses, naming every such class."""
    run, src, missing = pathlib.Path(run), pathlib.Path(src), []
    todo = package_classes(mbl) + sorted(SHARED)
    for cls in todo:
        for kind, ext in (("cxf", ".jsonld"), ("json", ".json")):
            f = run / kind / (cls.replace(".", "/") + ext)
            if not f.is_file():
                missing.append("%s: no %s" % (cls, kind))
                continue
            out = src / LIB / kind / (rel_path(cls) + ext)
            out.parent.mkdir(parents=True, exist_ok=True)
            if kind == "cxf":
                cxf.merge(out, [f])
            else:
                cxf.pin_json(out, f, prune=True)
    if missing:
        raise CxfError("modelica-json left out:\n  " + "\n  ".join(missing))
    print("pinned %d plant classes" % len(todo))


# a whole string literal, not an expression that holds one
STRING = re.compile(r'"(?:[^"\\]|\\.)*"', re.S)


def older_form(doc):
    """One CXF document of the plant's modelica-json in the form the pinned 14.0.0 one writes and the generator reads.
    Four spellings changed; the content did not:
    - an enumeration is an EnumerationDatatype, where it was an EnumerationType;
    - the type of a parameter declared by a CDL enumeration is S231:Buildings..., where it was ex:Buildings...;
    - a string value keeps its quote marks, where it had none;
    - one element of an array instance a connect names, sub[1], is a node with a type, a label and its connectors,
      where it was named by the connect alone. Each such node repeats the type of the instance it belongs to, which
      is checked here, and then only its connections stay. Anything else on one refuses in the generator."""
    nodes = {n["@id"].replace("%5B", "[").replace("%5D", "]").replace("http://example.org#", "ex:"): n
             for n in doc["@graph"]}
    for nid, n in nodes.items():
        if n.get("@type") == "S231:EnumerationDatatype":
            n["@type"] = "S231:EnumerationType"
        t = n.get("S231:isOfDataType")
        if t is not None and t["@id"].startswith("S231:Buildings."):
            n["S231:isOfDataType"] = {"@id": "ex:" + t["@id"][len("S231:"):]}
        v = n.get("S231:value")
        if isinstance(v, str) and STRING.fullmatch(v):
            n["S231:value"] = re.sub(r"\\(.)", r"\1", v[1:-1])
        if "[" in nid:
            whole = nodes.get(nid[:nid.index("[")] if nid.endswith("]") else "")
            if whole is not None and "@type" in n and n["@type"] != whole.get("@type"):
                raise CxfError("%s has type %s and its array %s" % (nid, n["@type"], whole.get("@type")))
            for k in ("@type", "S231:label", "S231:hasInstance"):
                n.pop(k, None)
    return doc


def read_source(src):
    """[(class path, cxf.Cxf, json output)] of every class in the plant's source directory."""
    base, out = pathlib.Path(src) / LIB, []
    for f in sorted((base / "cxf").rglob("*.jsonld")):
        rel = f.relative_to(base / "cxf").with_suffix("")
        jdoc = json.loads((base / "json" / rel).with_suffix(".json").read_text(encoding="utf-8"))
        cls = mjson.class_path(jdoc)
        if rel_path(cls) != rel.as_posix():
            raise CxfError("%s holds %s" % (f, cls))
        out.append((cls, cxf.Cxf(older_form(json.loads(f.read_text(encoding="utf-8"))), f.name), jdoc))
    return out


def quantities():
    """The plant's decisions on units, in quantities.json's shape (quantities-plant.json)."""
    return {k: v for k, v in json.loads((HERE / "quantities-plant.json").read_text(encoding="utf-8")).items()
            if k != "note"}


def _mo(mbl, cls):
    return pathlib.Path(mbl).joinpath(*cls.split(".")).with_suffix(".mo")


def changed_blocks(old, new, classes, mine):
    """Every CDL block the plant classes use, and every one those use, whose .mo differs between two MBL checkouts."""
    todo = {i.cls for c in mine for i in classes[c].insts if i.cls.startswith(g.CDL_PREFIX)}
    seen = set()
    while todo:
        cls = todo.pop()
        seen.add(cls)
        text = _mo(new, cls).read_text(encoding="utf-8")
        todo |= {c for c in re.findall(r"Buildings\.Controls\.OBC\.CDL\.[\w.]*\w", text) if _mo(new, c).is_file()} - seen
    return sorted(c for c in seen if not _mo(old, c).is_file() or _mo(old, c).read_bytes() != _mo(new, c).read_bytes())


class carried:
    """Within it, the shared classes take their names in the plant lib (generate.CARRIED)."""

    def __enter__(self):
        g.CARRIED.update({c: n for c, n in SHARED.items() if n})

    def __exit__(self, *_):
        g.CARRIED.clear()


def load(src=None, air=None):
    """(every class, the plant lib's own paths), the plant's read from its source and the CDL blocks from 14.0.0's.
    Refuses when one of the plant's classes was left out, with the reason."""
    read = read_source(src or cxf_source.verify_plant())
    want = [c for c, _, _ in read]
    classes = g.load_classes(air or cxf_source.verify(), quantities=quantities(), more=[x[1:] for x in read])
    gone = [c for c in want if c not in classes]
    if gone:
        why = g.load_classes.report
        raise CxfError("the plant lib lacks classes it needs:\n  " + "\n  ".join(
            "%s: %s" % (c, "; ".join(r for r in why if r.startswith(c)) or "no reason reported") for c in gone))
    return classes, want


def cdl_constants():
    """CDL.Constants as generate.load_constants reads a G36 package of constants: two plant classes name eps and
    small, and no class of the other libs names one, so the plant lib carries the package."""
    path = g.CDL_PREFIX + "Constants"
    return {path: {"type": "Real", "desc": "Package with constants", "items": {
        n.rpartition(".")[2]: (v, None) for n, v in g.CDL_CONSTANTS.items()}}}


def generate(out):
    """Write kw.cdl.g36.plant/g36.xeto and its two reports under `out`."""
    stamp = load_stamp()
    with carried():
        classes, mine = load()
        del hxemit.LITERALS[:]
        del hxemit.SKIPPED[:]
        hxemit.DECIDED.clear()
        _, mapped = g.hx_rows(classes)
        allc = dict(classes, **hxemit.composed(classes, mapped))
        points, expand = hxemit.point_index(plant=True), g.expanding(allc, mapped)
        paths = sorted(mine, key=lambda p: (classes[p].kind != "enum", p))
        consts = cdl_constants()
        bad = g.unresolved_names(classes, paths, consts)
        if bad:
            raise CxfError("dotted names that resolve to nothing:\n  " + "\n  ".join(bad))
        stray = sorted({c for c, _ in points} - {g.held_name(p) for p in mine})
        if stray:
            raise CxfError("the plant point table names composites the generator has not: " + ", ".join(stray))

        def emit(ci):
            if ci.kind == "enum":
                return g.emit_class(ci, classes, stamp)
            return hxemit.Mapper(ci, allc, mapped, points).emit(stamp, g.held_name(ci.path), "kw.cdl::CdlBlock",
                                                               ci.path in expand)
        text = g.render(allc, paths, stamp, "%s: %s" % (LIB, g.G36_TITLES[LIB]), emit=emit)
        for p in consts:
            text += "\n" + "\n".join(g.emit_constants(p, consts[p], stamp)) + "\n"
        g.check_lib_refs(LIB, text)
        lits = {"%s.%s.%s" % d for d in hxemit.DECIDED}
        unused = sorted(set(quantities().get("literalUnits", {})) - lits)
        if unused:
            raise CxfError("quantities-plant.json literalUnits names no literal: " + ", ".join(unused))
        (out / g.LIBS / LIB / "g36.xeto").write_text(text, encoding="utf-8", newline="\n")
        for name, rep in (("units", g.units_report(hxemit.LITERALS, hxemit.SKIPPED)),
                          ("bounds", g.bounds_report(classes, [(LIB, [p for p in paths if classes[p].kind != "enum"])],
                                                     g.load_classes.bounds))):
            (out / g.GEN / ("%s-report-plant.txt" % name)).write_text(rep, encoding="utf-8", newline="\n")
        print("%s: %d specs" % (LIB, len(paths)))


if __name__ == "__main__":
    if len(sys.argv) == 5 and sys.argv[1] == "pin":
        pin(*sys.argv[2:])
    else:
        sys.exit("usage: plant.py pin <run dir> <source dir> <MBL dir>")
