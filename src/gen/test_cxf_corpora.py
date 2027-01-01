#
# Copyright (c) 2026, kW Engineering
# Licensed under the Academic Free License version 3.0
#
"""The importer on files other people's tools wrote, and on this repo's own sequences exported and read again.

- Two public projects (cxf_corpora.py). Run that script once to fetch them; these tests skip without them.
- CDL_EXPORTS names a directory of this repo's 116 air-side sequences as cdlExport writes them, one file per class, and
  of the chiller plant's 73 under plant/ (validation/cxf-import/export.sh makes it). The round trips skip without it, and
  need the generator's inputs.
"""
import collections
import contextlib
import json
import os
import pathlib
import re
import sys

import pytest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import cxf_corpora  # noqa: E402
import cxf_import as ci  # noqa: E402
import cxf_source  # noqa: E402
import generate as g  # noqa: E402
import hxemit  # noqa: E402
import jsonld  # noqa: E402
import plant  # noqa: E402


def project(name):
    try:
        return cxf_corpora.project(name, fetch=False)
    except cxf_corpora.CorpusError as e:
        pytest.skip(str(e))


@pytest.fixture(scope="module")
def library():
    return project("open-control-library")


@pytest.fixture(scope="module")
def engine():
    return project("open-control-engine")


def load(path, answers=None):
    """(files or None, report); a file that is no JSON-LD the reader takes is a refusal too."""
    try:
        return ci.import_files([path], "acme.rules", answers)
    except jsonld.JsonLdError as e:
        return None, {"outcome": "refused", "refused": [{"at": "the file", "why": str(e)}], "asked": [], "sequences": []}


def totals(reports):
    s = [s for r in reports for s in r["sequences"]]
    return len(s), sum(len(x["blocks"]) for x in s), sum(x["wires"] for x in s)


def raw_wires(path):
    """The wires of a file, counted with none of the importer's code."""
    d = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    out = set()
    for n in d["@graph"]:
        v = n.get("S231:isConnectedTo", [])
        out |= {frozenset((n["@id"], x["@id"])) for x in (v if isinstance(v, list) else [v])}
    return len(out)


def test_the_fault_rules(library):
    """Wrong behaviour caught: a rule that imported before refused now, a wire or block of one lost, or a rule on a clock
    block taken."""
    files = sorted(library.glob("faults/**/graph.cxf.jsonld"))
    assert len(files) == 141
    done, clock = [], []
    for f in files:
        out, r = load(f)
        if out is None:
            assert {x["why"].split(",")[0] for x in r["refused"]} == {
                "is an instance of Buildings.Controls.OBC.CDL.Reals.Sources.CivilTime"}, (f, r["refused"])
            clock.append(f)
            continue
        assert r["sequences"][0]["wires"] == raw_wires(f)
        done.append(r)
    assert (len(done), len(clock)) == (133, 8) and totals(done) == (133, 1130, 1841)
    ports = [x for r in done for x in r["annotations"]]
    assert sum("brick#" in ci.flat(x["value"][0]).lower() for x in ports) > 300
    assert sum(len(r["changed"]) for r in done) == 1        # one threshold, rounded at its twelfth digit


# The older modelica-json lost some expressions of these sequences and wrote "undefined" for them, and CXF leaves out some
# types and quantities. The importer asks for each, and the test answers from the pinned CXF of the same class.
def answers_from_mbl(cls, asked, classes):
    c, out = classes[cls], collections.defaultdict(dict)
    for a in asked:
        name, _, sub = a["key"].partition(".")[2].partition(".")
        x = c.param(name) or c.conn(name) or c.inst(name)
        if a["kind"] == "types":
            v = x.dtype
        elif a["kind"] == "quantities":
            q = g.QUANTITY.get(x.qkind) or x.qinferred
            v = {v: k for k, v in ci.TEMPERATURE.items()}[q]
        elif sub:
            val, expr = x.binds[sub]
            v = expr if expr is not None else g.fmt_num(val)
        else:
            v = x.expr if isinstance(x, g.Param) else x.cond
        out[a["kind"]][a["key"]] = v
    return dict(out)


@pytest.fixture(scope="module")
def mbl():
    return g.load_classes(g.cxf_source.source_root())


@pytest.mark.inputs
def test_the_sequences_an_older_tool_made_from_mbl(engine, mbl):
    """Wrong behaviour caught: a sequence refused that says enough, one with a lost expression written as if it had none,
    or a wire lost."""
    files = sorted(f for f in engine.glob("third_party/**/cxf/**/*.jsonld") if "CXF-Core" not in f.name)
    outcome, done = collections.Counter(), []
    for f in files:
        out, r = load(f)
        first = r["outcome"]
        if first == "asked":
            cls = g.G36_PREFIX + f.as_posix().split("/G36/")[1][:-len(".jsonld")].replace("/", ".")
            out, r = load(f, answers_from_mbl(cls, r["asked"], mbl))
            assert out is not None, (f, r["refused"], r["asked"])
        outcome[first] += 1
        if out is not None:
            assert r["sequences"][0]["wires"] == raw_wires(f), f
            done.append(r)
        elif "Types" in f.parts:
            assert [x["why"] for x in r["refused"]] == ["no composite block: nothing of type S231:Block holds a block"]
        else:
            assert f.name == "CoolingCoilValve.jsonld" and all("is not one that is read; CDL values are in SI" in x["why"]
                                                               for x in r["refused"])
    assert outcome == {"written": 17, "asked": 17, "refused": 11} and totals(done) == (34, 974, 1657)


def test_every_fixture_made_to_be_rejected_is_refused(engine):
    """Wrong behaviour caught: a wrong file taken, one turned down by a crash, or one turned down with no reason."""
    files = sorted(engine.glob("crates/**/rejected/*.jsonld"))
    assert len(files) == 64
    for f in files:
        out, r = load(f)
        if r["asked"] and not r["refused"]:             # a type left out: answered, it must still be refused
            out, r = load(f, {"types": {a["key"]: "Real" for a in r["asked"]}})
        assert out is None and r["refused"] and all(x["at"] and x["why"] for x in r["refused"]), f.name


def test_a_fixture_falls_to_its_planted_fault_through_a_nested_block(engine):
    """Wrong behaviour caught: a fault inside a composite written in place that is refused only for something else. The two
    carveout fixtures hold a block inside an elementary one, which is refused before the array in it is looked at."""
    why = {"array_marked_nested_composite_input": "arr is an array with no size", "self_loop": "listed by two blocks", "pure_cycle": "holds itself",
           "carveout_member_array_hasinput": "an elementary block", "carveout_member_array_hasinstance": "an elementary block",
           "conditional_nested_output_shared_with_leaf": "listed by two blocks", "diamond_cycle": "listed by two blocks",
           "disabled_nested_output_dual_boundary_driver": "listed twice", "disabled_nested_output_undirected_driver": "listed twice",
           "disabled_nested_output_without_outside_driver": "nothing drives sub.u", "nested_input_dual_port_pruned_by_lister": "listed twice",
           "nested_input_dual_port_with_guard": "listed twice", "nested_input_one_active_owner_dropped": "listed by two blocks",
           "nested_input_shared_active_output": "listed by two blocks", "reachable_cycle": "listed by two blocks", "self_reference": "could mean",
           "root_dual_port_claimed_by_leaf": "listed twice", "root_dual_port_claimed_by_nested_composite": "listed twice",
           "root_dual_port_to_disabled_nested_input": "listed twice", "root_shares_disabled_nested_input": "listed by two blocks",
           "root_shares_disabled_nested_output": "listed by two blocks"}
    for name, says in why.items():
        f = next(engine.glob("crates/**/rejected/%s.jsonld" % name))
        _, r = load(f, {"types": {"M.x": "Real", "M_sub.x": "Real"}} if name == "self_reference" else None)
        assert any(says in x["why"] for x in r["refused"]), (name, r["refused"])


@pytest.mark.parametrize("item", ["ReliefDamper", "ReturnFanDp", "ReliefFan", "BarometricRelief"])
def test_a_sequence_imports_at_another_choice_of_its_own(tmp_path, item):
    """Wrong behaviour caught: an output that its class switches off counted as a second driver. MBL's multiple zone
    controller wires two dampers to one output, and its building pressure control says which of the two exists."""
    cls = "Buildings.Controls.OBC.ASHRAE.G36.AHUs.MultiZone.VAV.Controller"
    d = json.loads((exports() / (cls + ".jsonld")).read_text(encoding="utf-8"))
    n = next(n for n in d["@graph"] if n["@id"].endswith("VAV.Controller.buiPreCon"))
    n["S231:value"] = "Buildings.Controls.OBC.ASHRAE.G36.Types.PressureControl." + item
    f = tmp_path / "c.jsonld"
    f.write_text(json.dumps(d), encoding="utf-8")
    facts = ci.class_facts.load()[0]
    out, r = load(f, answers_from_mbl(cls, load(f)[1]["asked"], facts))
    assert out is not None, r["refused"]


def test_no_fixture_makes_the_importer_crash(engine):
    """Wrong behaviour caught: an exception of Python's own on any of the project's files."""
    n = collections.Counter(load(f)[1]["outcome"] for f in sorted(engine.glob("crates/**/*.jsonld")))
    assert sum(n.values()) == 228 and n["written"] == 90, n


def exports():
    d = os.environ.get("CDL_EXPORTS")
    if not d or not pathlib.Path(d).is_dir():
        pytest.skip("CDL_EXPORTS names no directory of exported sequences; validation/cxf-import/export.sh makes one")
    return pathlib.Path(d)


def norm(read, lib):
    """A spec read back into CDL terms, with the importing lib's name for a class replaced by nothing."""
    val = lambda v: re.sub(r"\s+", "", str(v)) if v is not None else None  # noqa: E731
    return {
        "blocks": {s: (c["class"], val(c["cond"]), {k: val(v) for k, v in c["binds"].items()}, sorted(c["finals"]), c["units"], val(c["size"]))
                   for s, c in read["components"].items()},
        "wires": {tuple(sorted(c)) for c in read["connects"]},
        "parameters": {n: (val(p["default"]), p["unit"], p["type"], p["final"], p["protected"], val(p["size"] or None), p["min"], p["max"])
                       for n, p in read["params"].items()},
        "connectors": {n: (c["type"], c["unit"], val(c["size"])) for side in ("inputs", "outputs") for n, c in read[side].items()}}


def survives(files, classes, same=lambda want: want, names=contextlib.nullcontext()):
    """Each file's spec compared with this repo's own of the same class; the wires of all of them, and the classes that
    were asked for a quantity. `same` turns what the repo's spec says into what an import can say, and `names` are the names its lib gives shared classes."""
    facts, _, _ = ci.class_facts.load()
    _, mapped = g.hx_rows(facts)
    allc = dict(facts, **hxemit.composed(facts, mapped))
    ours = dict(classes, **hxemit.composed(classes, mapped)), mapped
    wires, asked = 0, []
    for f in files:
        cls = f.name[:-len(".jsonld")]
        with names:
            text = (g.REPO / g.LIBS / g.g36_lib(cls) / "g36.xeto").read_text(encoding="utf-8")
            want = same(norm(hxemit.parse_mapped(text, cls, ours[1], ours[0]), cls))
        out, r = load(f)
        if r["outcome"] == "asked":
            # the export leaves out what MBL leaves out: whether a kelvin is a difference, which quantities.json decides
            assert {a["kind"] for a in r["asked"]} == {"quantities"}
            asked.append(cls)
            out, r = load(f, answers_from_mbl(cls, r["asked"], classes))
        assert out is not None, (cls, r["refused"], r["asked"])
        path = "acme.rules." + r["sequences"][0]["spec"]
        got = norm(hxemit.parse_mapped(out["sequences.xeto"], path, mapped, dict(allc, **{path: classes[cls]})), path)
        for k in want:
            assert got[k] == want[k], (cls, k)
        wires += r["sequences"][0]["wires"]
    return wires, asked


@pytest.mark.inputs
def test_every_sequence_survives_export_and_import(mbl):
    """Wrong behaviour caught: a block, class, condition, value, unit, connector or wire of any of this repo's 116 air-side
    sequences that cdlExport and the importer, one after the other, do not give back."""
    files = sorted(exports().glob("*.jsonld"))
    assert {f.name[:-len(".jsonld")] for f in files} == {p for p, c in mbl.items() if g.held(p) and c.kind == "composite"}
    wires, asked = survives(files, mbl)
    assert (len(files), wires, len(asked)) == (116, 7219, 26)


@pytest.fixture(scope="module")
def chillers():
    return plant.load()


@pytest.mark.plant_inputs
def test_every_sequence_of_the_plant_survives_export_and_import(chillers):
    """Wrong behaviour caught: the same for the chiller plant, which has arrays of two dimensions, arrays of composites and
    arrays wired by element. One name differs: the importer takes Generic.TrimAndRespond for common's spec, and the plant
    lib carries a later MBL's, which differs only in its descriptions."""
    classes, mine = chillers
    files = sorted((exports() / "plant").glob("*.jsonld"))
    assert {f.name[:-len(".jsonld")] for f in files} == {p for p in mine if classes[p].kind == "composite"}
    renamed = []

    def same(want):
        for s, b in want["blocks"].items():
            if b[0] == g.PLANT_LIB + "::GenericTrimAndRespondMblMaster":
                renamed.append(s)
                want["blocks"][s] = ("kw.cdl.g36.common::GenericTrimAndRespond",) + b[1:]
        return want
    wires, asked = survives(files, classes, same, plant.carried())
    assert (len(files), wires, len(asked), len(renamed)) == (73, 3070, 7, 2)


@pytest.mark.plant_inputs
def test_a_later_modelica_json_is_read(chillers):
    """Wrong behaviour caught: the spellings of modelica-json's master branch refused. It gives each element of an array of
    blocks, and each element of a connector a wire names, a node of its own, and names an enumeration another way."""
    done = []
    for f in sorted(cxf_source.plant_root().glob("**/*.jsonld")):
        out, r = load(f)
        if "Types" in f.parts:
            assert [x["why"] for x in r["refused"]] == ["no composite block: nothing of type S231:Block holds a block"]
            continue
        if r["outcome"] == "asked":
            name = "Buildings.Controls.OBC." + ("" if "Utilities" in f.parts else "ASHRAE.G36.")
            cls = name + f.as_posix().split("/cxf/")[1][:-len(".jsonld")].replace("/", ".")
            out, r = load(f, answers_from_mbl(cls, r["asked"], chillers[0]))
        assert out is not None, (f, r["refused"], r["asked"])
        assert r["sequences"][0]["wires"] == raw_wires(f), f
        done.append(r)
    assert totals(done) == (73, 1597, 3070)
