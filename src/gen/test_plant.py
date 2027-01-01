#
# Copyright (c) 2027, kW Engineering
# Licensed under the Academic Free License version 3.0
#
"""Tests for the plant step of the generator (plant.py), held to MBL's own source at the commit stamp_plant.json pins.
The tests marked plant_inputs need the plant's source directory (regen_plant.sh) and MBL_PLANT_DIR, and the 14.0.0
inputs the other generator tests need."""
import collections
import json
import os
import pathlib
import re
import shutil
import sys

import pytest

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))

import connector_points  # noqa: E402
import cxf  # noqa: E402
import cxf_source  # noqa: E402
import generate as g  # noqa: E402
import hxemit  # noqa: E402
import mo_reader  # noqa: E402
import plant  # noqa: E402
from test_generate import _legal_lines, bounds_lost  # noqa: E402

LIB = ROOT / "src" / "xeto" / g.PLANT_LIB
TEXT = (LIB / "g36.xeto").read_text(encoding="utf-8")
CLASSES = re.findall(r'(?m)^\w+: kw\.cdl::CdlBlock <.*?cdlClass:"([^"]+)"', TEXT)
MBL = os.environ.get("MBL_PLANT_DIR")


@pytest.fixture(scope="module")
def loaded():
    with plant.carried():
        classes, mine = plant.load()
        _, mapped = g.hx_rows(classes)
        yield dict(classes, **hxemit.composed(classes, mapped)), mine, mapped


def _source(cls):
    return mo_reader.read(pathlib.Path(MBL).joinpath(*cls.split(".")).with_suffix(".mo").read_text(encoding="utf-8"),
                          cls, pathlib.Path(MBL))


@pytest.mark.plant_inputs
@pytest.mark.parametrize("cls", CLASSES)
def test_a_plant_class_reads_back_as_mbl_wrote_it(cls, loaded):
    # Wrong behavior caught: a connector, parameter, default, unit, component, connection or final binding that differs
    # between the .mo and the lib. The reader of the .mo shares no code with the generator. It does not compare array
    # sizes or a connector's condition, which the next test does.
    classes, _, mapped = loaded
    assert g.compare(_source(cls), hxemit.parse_mapped(TEXT, cls, mapped, classes)) == []


@pytest.mark.plant_inputs
def test_every_array_size_and_condition_is_mbls(monkeypatch):
    # Wrong behavior caught: a connector or component that lost its condition, so it is there in every arrangement, or
    # an array sized by another parameter.
    def norm(x):
        x = re.sub(r"\s+", "", x or "")
        return x[1:-1] if x.startswith("(") and mo_reader._balanced(x, 0)[1] == len(x) else x
    seen, decl = {}, mo_reader._decl

    def spy(stmt):
        d = decl(stmt)
        if d and not {"parameter", "constant"} & set(d[0]) and "." in d[1]:
            size = re.match(r"[\w.]+\s+\w+\s*\[([^\]]*)\]", stmt)
            seen[d[2]] = (norm(d[5]), norm(size and size.group(1)))
        return d
    monkeypatch.setattr(mo_reader, "_decl", spy)
    n = collections.Counter()
    for cls, body in re.findall(r'(?ms)^\w+: kw\.cdl::CdlBlock <.*?cdlClass:"([^"]+)".*?\{\n(.*?)^\}', TEXT):
        seen.clear()
        mo_reader.read(pathlib.Path(MBL).joinpath(*cls.split(".")).with_suffix(".mo").read_text(encoding="utf-8"), cls)
        got, elements = {}, set()
        for meta in re.findall(r"(?m)^  \w+: [^<\n]*<((?:cdlInput|cdlOutput|cdlInstance)\b.*)", body):
            name, cond, size = (re.search(k + r':"([^"]*)"', meta) for k in ("cdlName", "cdlCondition", "cdlArraySize"))
            if "[" in name.group(1):
                elements.add(name.group(1).split("[")[0])
            else:
                got[name.group(1)] = (norm(cond and cond.group(1)), norm(size and size.group(1)))
        assert {k: v for k, v in seen.items() if k not in elements} == got, cls
        n.update(elements=len(elements), sizes=sum(v[1] != "" for v in got.values()),
                 conditions=sum(v[0] != "" for v in got.values()))
    assert n == {"sizes": 502, "conditions": 585, "elements": 12}


@pytest.mark.plant_inputs
def test_the_lib_holds_every_class_of_the_package_and_every_count_is_mbls(loaded):
    # Wrong behavior caught: a class modelica-json refused and the generator passed over in silence, and a round trip
    # that compares empty sets. The counts are read from the .mo files.
    want = plant.package_classes(MBL) + sorted(plant.SHARED)
    assert sorted(loaded[1]) == sorted(want) and len(want) == 77
    assert len(CLASSES) == 73 and sorted(set(want) - set(CLASSES)) == [plant.PACKAGE + "Types." + n for n in (
        "Actuator", "ChillersAndStages", "HeadPressureControl", "TowerSpeedControl")]
    n = collections.Counter()
    for cls in CLASSES:
        r = _source(cls)
        for k in ("connects", "components", "params", "inputs", "outputs"):
            n[k] += len(r[k])
        n["conditions"] += sum(c["cond"] is not None for c in r["components"].values())
    assert n == {"connects": 3050, "components": 1597, "params": 840, "inputs": 469, "outputs": 237, "conditions": 361}


@pytest.mark.plant_inputs
def test_every_parameter_bound_reaches_the_lib(loaded):
    # Wrong behavior caught: a bound MBL declares on a plant parameter dropped without a word.
    classes, mine, _ = loaded
    with plant.carried():
        missing, exprs = bounds_lost({c: classes[c] for c in mine}, {g.PLANT_LIB + "/g36.xeto": TEXT})
    bounds = sum(r is not None for c in mine for p in classes[c].params for r in getattr(p, "raw_bounds", (None, None)))
    assert missing == [] and (bounds, exprs) == (51, 6)


@pytest.mark.plant_inputs
def test_regeneration_gives_the_committed_bytes(tmp_path):
    # Wrong behavior caught: a generator or a table that changed without its output, or a hand edit of the output.
    for d in (g.LIBS + "/" + g.PLANT_LIB, g.GEN):
        (tmp_path / d).mkdir(parents=True)
    plant.generate(tmp_path)
    made = [f.relative_to(tmp_path) for f in tmp_path.rglob("*") if f.is_file()]
    assert len(made) == 3
    for f in made:
        assert (tmp_path / f).read_bytes() == (ROOT / f).read_bytes(), f


@pytest.mark.plant_inputs
def test_every_cdl_block_that_changed_since_the_release_is_listed(loaded):
    # Wrong behavior caught: a plant class run on a kw.cdl block whose meaning moved after 14.0.0, with nobody told.
    classes, mine, _ = loaded
    assert plant.changed_blocks(os.environ["MBL_DIR"], MBL, classes, mine) == sorted(plant.CDL_CHANGED)


@pytest.mark.plant_inputs
def test_trim_and_respond_differs_from_the_releases_in_descriptions_only():
    # Wrong behavior caught: the docs' claim that the carried class behaves as common's going stale.
    cls = g.G36_PREFIX + "Generic.TrimAndRespond"
    a, b = (mo_reader.read(pathlib.Path(d).joinpath(*cls.split(".")).with_suffix(".mo").read_text(encoding="utf-8"), cls)
            for d in (os.environ["MBL_DIR"], MBL))
    assert a == b


def test_a_shared_class_is_carried_under_a_name_that_says_so():
    # Wrong behavior caught: two libs that both hold a GenericTrimAndRespond, one from each MBL.
    assert "\nGenericTrimAndRespondMblMaster: " in TEXT and "\nObcUtilitiesPidWithEnable: " in TEXT
    assert "GenericTrimAndRespond:" not in TEXT and "kw.cdl.g36.common::" not in TEXT
    assert not g.CARRIED, "a test left the carried names on"


@pytest.mark.plant_inputs
def test_the_notice_reproduces_mbls_license_at_the_plants_pin():
    # Wrong behavior caught: a NOTICE that drops a clause of MBL's licence or names another commit.
    stamp = plant.load_stamp()
    notice = " ".join((LIB / "NOTICE").read_text(encoding="utf-8").split())
    assert [l for l in _legal_lines(stamp["mblCommit"], MBL) if l not in notice] == []
    assert stamp["mblCommit"][:8] in notice


def test_the_plants_point_meta_is_its_table():
    # Wrong behavior caught: a point spec dropped, moved to another connector, or written on one the table calls a gap;
    # a connector of the plant missing from the table; or a spec outside Project Haystack's point libs.
    rows = connector_points.load(plant=True)["connectors"]
    assert collections.Counter((r["class"], "spec" in r) for r in rows) == {
        ("point", True): 55, ("point", False): 126, ("signal", False): 519, ("unclear", False): 6}
    got = {}
    for spec, body in re.findall(r"(?ms)^(\w+): kw\.cdl::CdlBlock <.*?\{\n(.*?)^\}", TEXT):
        for slot, meta in re.findall(r"(?m)^  (\w+): [^<\n]*<(cdl(?:In|Out)put, [^\n]*)", body):
            m = re.search(r'cdlPointSpec:(\S+?), (?:cdlPointUnit:"%(?:RH)?", cdlPointScale:"0\.01", )?cdlPointScope:"(\w+)"', meta)
            got[(spec, slot)] = m and m.groups()
    assert got == {(r["composite"], r["slot"]): (r["spec"], r["scope"]) if "spec" in r else None for r in rows}
    assert {r["spec"].split("::")[0] for r in rows if "spec" in r} == {"ph.points", "ph.points.x"}


def test_a_missing_class_is_refused_by_name(tmp_path):
    # Wrong behavior caught: modelica-json failing on one class, and the lib shipping without it.
    with pytest.raises(cxf.CxfError, match=r"Generic\.TrimAndRespond: no cxf"):
        plant.pin(tmp_path, tmp_path / "out", tmp_path)


def _doc(*nodes):
    return {"@graph": [dict(n) for n in nodes]}


def test_older_form_reads_the_four_spellings():
    # Wrong behavior caught: an enumeration or an array element of the newer CXF read as something else.
    d = plant.older_form(_doc({"@id": "a", "@type": "S231:EnumerationDatatype"},
                              {"@id": "p", "S231:isOfDataType": {"@id": "S231:Buildings.X.Y"}},
                              {"@id": "ex:C.sub", "@type": "S231:Block"},
                              {"@id": "http://example.org#C.sub%5B1%5D", "@type": "S231:Block", "S231:label": "sub[1]",
                               "S231:isConnectedTo": {"@id": "q"}},
                              {"@id": "m", "S231:value": '"Say \\"no\\"."'}, {"@id": "e", "S231:value": 'f("a", "b")'}))["@graph"]
    assert d[0]["@type"] == "S231:EnumerationType"
    assert d[1]["S231:isOfDataType"] == {"@id": "ex:Buildings.X.Y"}
    assert d[3] == {"@id": "http://example.org#C.sub%5B1%5D", "S231:isConnectedTo": {"@id": "q"}}
    assert (d[4]["S231:value"], d[5]["S231:value"]) == ('Say "no".', 'f("a", "b")')


def test_no_message_carries_its_quote_marks():
    # Wrong behavior caught: an alarm message that reads "The water level ..." with the quote marks of the Modelica
    # literal in it, which the round trip strips on both sides and so cannot see.
    messages = re.findall(r'(?m)^    message: (".*")$', TEXT)
    assert len(messages) == 15 and not [m for m in messages if m.startswith('"\\"')]


def test_older_form_refuses_an_element_of_another_type():
    # Wrong behavior caught: dropping a type that differs from the array's, so the element runs as the wrong block.
    with pytest.raises(cxf.CxfError, match="has type S231:Other"):
        plant.older_form(_doc({"@id": "ex:C.sub", "@type": "S231:Block"}, {"@id": "ex:C.sub[1]", "@type": "S231:Other"}))


@pytest.mark.parametrize("decl,default,cond", [
    ("parameter Boolean a=sum({if t[i] == 1 then 1 else 0 for i in 1:n}) > 0", "sum({if t[i] == 1 then 1 else 0 for i in 1:n}) > 0", None),
    ("parameter Integer m[n, n]={if i <= j then 1 else 0 for i in 1:n, j in 1:n}", "{if i <= j then 1 else 0 for i in 1:n, j in 1:n}", None),
    ("parameter Boolean b=if c then a else d", "if c then a else d", None),
    ("CDL.Logical.Not x if have", None, "have")])
def test_the_source_reader_ends_a_default_where_modelica_does(decl, default, cond):
    # Wrong behavior caught: a comprehension's own `if` read as the condition of the declaration.
    d = mo_reader._decl(decl)
    assert (d[4], d[5]) == (default, cond)
