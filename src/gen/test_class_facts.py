#
# Copyright (c) 2026, kW Engineering
# Licensed under the Academic Free License version 3.0
#
"""class-facts.json against the generator's inputs, and against the files of the repo it must agree with."""
import hashlib
import json
import pathlib
import sys

import pytest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import class_facts  # noqa: E402
import cxf_corpora  # noqa: E402
import generate as g  # noqa: E402


@pytest.mark.inputs
def test_the_file_is_what_the_inputs_give():
    """Wrong behaviour caught: MBL or the reader moved on and the importer's facts left behind."""
    assert class_facts.FACTS.read_text(encoding="utf-8") == class_facts.render(class_facts.build())


def test_the_facts_give_the_class_map():
    """Wrong behaviour caught: a parameter, default or unit lost on the way into the file, which would map a block the
    importer reads differently from one the generator reads. Needs no inputs."""
    g.CLAUSE7 = g.clause7()
    rows, _ = g.hx_rows(class_facts.load()[0])
    want = json.loads((HERE / "class-map.json").read_text(encoding="utf-8"))["classes"]
    got = json.loads(json.dumps(rows))
    for r in list(got.values()) + list(want.values()):
        r.pop("g36TextRefs")                            # counts the G36 instances, which the file leaves out
    assert got == want


def test_a_loop_is_found_and_a_cut_one_is_not():
    """Wrong behaviour caught: a feedback through a UnitDelay called a loop, or one with nothing to cut it passed."""
    classes, _, _ = class_facts.load()
    g.CLAUSE7 = g.clause7()
    _, mapped = g.hx_rows(classes)
    for cls, want in (("Reals.Abs", True), ("Discrete.UnitDelay", False), ("Logical.Pre", False), ("Reals.Sort", True)):
        ci = g.ClassInfo("X", "composite", None)
        ci.insts = [g.Inst("a", g.CDL_PREFIX + cls, {}, None, None)]
        ci.edges = [("a.y", "a.u")]
        assert bool(class_facts.loop(ci, classes, mapped, {})) is want, cls


def test_a_corpus_digest_is_the_same_on_windows(tmp_path):
    """Catches: files taken in the order Windows sorts paths, which ignores case, so no download matches its pin."""
    for name in ("a", "B"):
        (tmp_path / name).write_bytes(name.encode())
    lines = "".join("%s %s\n" % (n, hashlib.sha256(n.encode()).hexdigest()) for n in ("B", "a"))
    assert cxf_corpora.digest(tmp_path) == (2, hashlib.sha256(lines.encode()).hexdigest())
