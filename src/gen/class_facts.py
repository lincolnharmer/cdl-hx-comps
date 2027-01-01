#!/usr/bin/env python3
#
# Copyright (c) 2026, kW Engineering
# Licensed under the Academic Free License version 3.0
#
"""What the CXF importer needs to know of MBL's classes, kept in the repo as class-facts.json.

  python -X utf8 src/gen/class_facts.py              # rewrite src/gen/class-facts.json from the generator's inputs

The importer (cxf_import.py) runs on a machine that holds neither MBL nor modelica-json. So this file records, for
each CDL elementary class, each CDL and G36 enumeration and each G36 composite, the chiller plant's included, its parameters and connectors as the
generator read them: names, types, units, defaults, bounds and array sizes. A composite also records the names of
its instances, which a slot name may not repeat, and which of its inputs reach each output with nothing that cuts a
loop on the way. Descriptions are left out. test_class_facts.py holds the file to the generator's inputs.
"""
import json
import pathlib
import pickle
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import generate as g  # noqa: E402

FACTS = HERE / "class-facts.json"
_READ = {}                                              # path -> what load read from it
DROP = ("name", "desc", "raw_bounds")


def _blank(kind):
    return vars(g.Param(None, None, None, None, None, None, False, False, None) if kind == "params"
                else g.Conn(None, None, None, None, None, None, None))


def _pack(kind, x):
    """The attributes of a parameter or connector that differ from a bare one's."""
    blank = _blank(kind)
    return {k: v for k, v in vars(x).items()
            if k not in DROP and v != blank.get(k) and not (v is None or v is False and k not in blank)}


def _unpack(kind, name, rec):
    x = g.Param(name, None, None, None, None, None, False, False, None) if kind == "params" \
        else g.Conn(name, None, None, None, None, None, None)
    for k, v in rec.items():
        setattr(x, k, tuple(v) if k == "size" and isinstance(v, list) else v)
    return x


def pack(classes, mapped, consts):
    """The document class-facts.json holds."""
    out = {}
    for path in sorted(classes):
        ci = classes[path]
        rec = {"kind": ci.kind}
        if ci.kind == "enum":
            rec["items"] = list(ci.items)
        else:
            rec["params"] = {p.name: _pack("params", p) for p in ci.params}
            rec["conns"] = {c.name: _pack("conns", c) for c in ci.conns}
        if ci.kind == "composite":
            rec["insts"] = [i.name for i in ci.insts]
        out[path] = rec
    caches = {}, {}
    for path in sorted(classes):
        if classes[path].kind == "composite":
            whole, firm = ({o: sorted(i) for o, i in sorted(feedthrough(path, classes, mapped, caches[c], c).items())} for c in (False, True))
            out[path].update({"through": whole}, **({"firm": firm} if firm != whole else {}))
    stamp = g.load_stamp()
    import plant
    later = plant.load_stamp()
    return {"mbl": stamp["mbl"], "mblCommit": stamp["mblCommit"], "modelicaJson": stamp["modelicaJson"],
            "plant": {k: later[k] for k in ("mbl", "mblDate", "mblCommit", "modelicaJson")},
            "note": "Names, types, units, defaults and bounds of MBL's classes, written by class_facts.py. See NOTICE.",
            "constants": g.constant_names(consts), "cdlConstants": dict(sorted(g.CDL_CONSTANTS.items())), "classes": out}


def load(path=None):
    """(classes, G36 constants, CDL constants) from class-facts.json. A composite holds its parameters and connectors and no instances;
    `inst_names` and `through` keep what the file says of them."""
    key = str(path or FACTS)
    if key in _READ:
        return pickle.loads(_READ[key])                 # a copy, since the generator's passes write on the classes
    doc = json.loads(pathlib.Path(key).read_text(encoding="utf-8"))
    classes = {}
    for cls, rec in doc["classes"].items():
        ci = g.ClassInfo(cls, rec["kind"], None)
        ci.items = list(rec.get("items", []))
        ci.params = [_unpack("params", n, r) for n, r in rec.get("params", {}).items()]
        ci.conns = [_unpack("conns", n, r) for n, r in rec.get("conns", {}).items()]
        ci.inst_names = rec.get("insts", [])
        if "through" in rec:
            ci.through, ci.firm = rec["through"], rec.get("firm", rec["through"])
        for p in ci.params:
            p.uvia = None               # a unit found through an instance is this class's own, seen from outside
        classes[cls] = ci
    _READ[key] = pickle.dumps((classes, doc["constants"], doc["cdlConstants"]))
    return classes, doc["constants"], doc["cdlConstants"]


# The classes with an input that does not reach their output at the same instant, though no loop cut is written on it:
# the output is the integral of that input.
INTEGRATES = {g.CDL_PREFIX + "Reals.IntegratorWithReset": {"u"}, g.CDL_PREFIX + "Reals.MovingAverage": {"u"}}

# The comparisons of Reals, whose Boolean Modelica holds for the instant. The resolver breaks a loop at one where it finds
# nothing better, which LBNL's chiller plant needs.
COMPARES = {g.CDL_PREFIX + "Reals." + c: {"u", "u1", "u2"} for c in ("Hysteresis", "GreaterThreshold", "LessThreshold", "Greater", "Less")}


def inst_through(cls, classes, mapped, cache, firm=False):
    """{output: inputs that reach it at the same instant} of one class; with `firm`, those that reach it through no
    comparison of Reals either."""
    ci = classes[cls]
    if ci.kind == "composite":
        if getattr(ci, "through", None) is not None:
            return ci.firm if firm else ci.through
        return feedthrough(cls, classes, mapped, cache, firm)
    row = mapped.get(cls) or {}
    held = set(row.get("requires", {}).get("loopCut", [])) | INTEGRATES.get(cls, set()) | (COMPARES.get(cls, set()) if firm else set())
    ins = {c.name for c in ci.conns if c.direction == "in"} - held
    return {c.name: ins for c in ci.conns if c.direction == "out"}


def signal_graph(ci, classes, mapped, cache, firm=False):
    """{endpoint: endpoints it is computed from at the same instant} of a composite, each without array indices."""
    strip = lambda x: ".".join(g.base_name(p) for p in x.split("."))  # noqa: E731
    back = {}
    for a, b in ci.edges:
        back.setdefault(strip(b), set()).add(strip(a))
    for i in ci.insts:
        for o, ins in inst_through(i.cls, classes, mapped, cache, firm).items():
            back.setdefault("%s.%s" % (i.name, o), set()).update("%s.%s" % (i.name, x) for x in ins)
    return back


def feedthrough(path, classes, mapped, cache, firm=False):
    """{output: the inputs of the composite that reach it at the same instant}."""
    if path not in cache:
        ci = classes[path]
        back = signal_graph(ci, classes, mapped, cache, firm)
        ins = {c.name for c in ci.conns if c.direction == "in"}
        out = {}
        for c in ci.conns:
            if c.direction == "out":
                seen, todo = set(), [c.name]
                while todo:
                    x = todo.pop()
                    if x not in seen:
                        seen.add(x)
                        todo += back.get(x, ())
                out[c.name] = seen & ins
        cache[path] = out
    return cache[path]


def loop(ci, classes, mapped, cache, firm=False):
    """The endpoints of one loop of `ci` that no block cuts, in signal order, or None; with `firm`, one that passes through no
    comparison of Reals. `cache` is for one value of `firm`."""
    back = signal_graph(ci, classes, mapped, cache, firm)
    done = set()
    for start in sorted(back):
        if start in done:
            continue
        path, on, stack = [start], {start}, [iter(sorted(back.get(start, ())))]
        while stack:
            x = next(stack[-1], None)
            if x is None:
                stack.pop()
                done.add(path[-1])
                on.discard(path.pop())
            elif x in on:
                return list(reversed(path[path.index(x):]))
            elif x not in done:
                path.append(x)
                on.add(x)
                stack.append(iter(sorted(back.get(x, ()))))
    return None


def render(doc):
    """The file's text: one line per class, so a change shows which class it touches."""
    head = {k: v for k, v in doc.items() if k != "classes"}
    lines = [json.dumps(head, ensure_ascii=False, indent=1)[:-2] + ',', ' "classes": {']
    rows = ["  %s: %s" % (json.dumps(k), json.dumps(v, ensure_ascii=False, separators=(",", ":")))
            for k, v in doc["classes"].items()]
    return "\n".join(lines) + "\n" + ",\n".join(rows) + "\n }\n}\n"


def build():
    """The document from the generator's inputs: the classes of MBL 14.0.0, and those only the plant lib holds."""
    import plant
    src = g.cxf_source.verify()
    later, mine = plant.load(air=src)
    classes = g.load_classes(src)
    classes.update({c: later[c] for c in mine if c not in classes})
    _, mapped = g.hx_rows(classes)
    return pack(classes, mapped, g.load_constants(src))


if __name__ == "__main__":
    FACTS.write_text(render(build()), encoding="utf-8", newline="\n")
    print("wrote %s" % FACTS.name)
