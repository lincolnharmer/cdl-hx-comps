#
# Copyright (c) 2026, kW Engineering
# Licensed under the Academic Free License version 3.0
#
"""Shared setup for the generator's tests.

Tests marked `inputs` read three things that are not in the repo:
- the generator's source directory (cxf_source.py), which regen_cxf.sh rebuilds from MBL with modelica-json;
- MBL's CDL .mo files, which mbl_fetch.py downloads at MBL's release commit into its cache;
- MBL_DIR, a modelica-buildings clone at the pinned commit, which the round-trip tests read MBL's .mo from.
Tests marked `plant_inputs` read those and the plant lib's own two: the source directory regen_plant.sh rebuilds, and
MBL_PLANT_DIR, a modelica-buildings clone at the commit stamp_plant.json pins.
When any of them is missing or does not verify, the marked tests skip, and the run ends with a line naming what is
missing and how to get it, which prints even under -q. Every other test runs either way. A test that reads an input
but carries no mark fails without the inputs, so a missing mark shows up rather than passing unrun.
"""
import json
import os
import pathlib
import re
import subprocess
import sys
import zlib

import pytest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import cxf_source  # noqa: E402
import mbl_fetch  # noqa: E402

_PROBLEMS = []
_SKIPPED = []


def _mbl_dir_problem(var="MBL_DIR", stamp="stamp.json"):
    d = os.environ.get(var)
    commit = json.loads((HERE / stamp).read_text(encoding="utf-8"))["mblCommit"]
    if not d or not (pathlib.Path(d) / "Buildings").is_dir():
        return "set %s to a modelica-buildings clone at %s" % (var, commit)
    head = subprocess.run(["git", "-C", d, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    if head != commit:
        return "%s %s is at %s, not %s" % (var, d, head or "no commit", commit)
    return None


def input_problems():
    """One line per input that is missing or does not verify; empty when every input is in place."""
    problems = []
    try:
        cxf_source.verify()
    except cxf_source.SourceError as e:
        problems.append(str(e).splitlines()[0])
    try:
        mbl_fetch.source_dir(fetch_missing=False)
    except mbl_fetch.MblSourceError as e:
        problems.append(str(e).splitlines()[0])
    p = _mbl_dir_problem()
    if p:
        problems.append(p)
    return problems


def plant_problems():
    """input_problems for the plant lib's own inputs."""
    problems = []
    try:
        cxf_source.verify_plant()
    except cxf_source.SourceError as e:
        problems.append(str(e).splitlines()[0])
    p = _mbl_dir_problem("MBL_PLANT_DIR", "stamp_plant.json")
    return problems + [p] * bool(p)


def pytest_configure(config):
    config.addinivalue_line("markers", "plant_inputs: reads the plant's generator source and MBL_PLANT_DIR as well")
    config.addinivalue_line("markers", "inputs: reads the generator source, the MBL .mo cache or MBL_DIR")


def pytest_make_parametrize_id(config, val, argname):
    """A short id for a long or odd text. pytest puts a test's id in an environment variable and in the name of its
    directory, and Windows takes neither a long one nor every character."""
    if isinstance(val, str) and not re.fullmatch(r"[\w.-]{0,40}", val, re.ASCII):
        return "%s-%08x" % (re.sub(r"\W+", "_", val[:60], flags=re.ASCII)[:16].strip("_"), zlib.crc32(val.encode("utf-8", "surrogatepass")))
    return None


def pytest_collection_modifyitems(config, items):
    both = [item for item in items if item.get_closest_marker("plant_inputs")]
    marked = [item for item in items if item.get_closest_marker("inputs")] + both
    found = input_problems() if marked else []
    more = plant_problems() if both else []
    for group, problems in ((marked, found), (both, more)):
        if not problems:
            continue
        skip = pytest.mark.skip(reason="the generator's inputs are missing: " + "; ".join(problems))
        for item in group:
            item.add_marker(skip)
        _PROBLEMS.extend(problems)
        _SKIPPED.extend(i for i in group if i not in _SKIPPED)


def pytest_terminal_summary(terminalreporter):
    if _SKIPPED:
        terminalreporter.write_line("%d tests that read the generator's inputs were skipped:" % len(_SKIPPED),
                                    yellow=True)
        for p in _PROBLEMS:
            terminalreporter.write_line("  " + p, yellow=True)


@pytest.fixture(scope="session")
def mbl_cdl():
    """MBL's CDL source, from the cache mbl_fetch.py downloads into."""
    return mbl_fetch.source_dir(fetch_missing=False)
