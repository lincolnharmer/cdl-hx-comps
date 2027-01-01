#
# Copyright (c) 2027, kW Engineering
# Licensed under the Academic Free License version 3.0
#
"""What a release says about itself. Run from the repo root: python -X utf8 -m pytest src/gen -q"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]


def test_every_pod_and_lib_has_the_version_the_changelog_opens_with():
    # Wrong behavior caught: a pod or a lib left at another version than the release it ships in.
    want = re.search(r"^## (\d+\.\d+\.\d+)", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), re.M).group(1)
    got = {str(f.parent.relative_to(ROOT)): re.search(r'^  version: "([^"]*)"$', f.read_text(encoding="utf-8"), re.M).group(1)
           for f in sorted((ROOT / "src" / "xeto").glob("*/lib.xeto"))}
    got.update({str(f.parent.relative_to(ROOT)): re.search(r'Version\("([^"]*)"\)', f.read_text(encoding="utf-8")).group(1)
                for f in sorted((ROOT / "src" / "fan").glob("*/build.fan"))})
    assert len(got) == 10, sorted(got)
    assert {k: v for k, v in got.items() if v != want} == {}


def test_every_lib_says_it_is_alpha():
    # Wrong behavior caught: a lib with no maturity, which Haxall reads and lists as stable.
    bad = [f.parent.name for f in sorted((ROOT / "src" / "xeto").glob("*/lib.xeto"))
           if '\n  maturity: "alpha"\n' not in f.read_text(encoding="utf-8")]
    assert bad == []
