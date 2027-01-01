#
# Copyright (c) 2027, kW Engineering
# Licensed under the Academic Free License version 3.0
#
"""What a release says about itself. Run from the repo root: python -X utf8 -m pytest src/gen -q"""
import datetime
import io
import os
import pathlib
import re
import sys
import zipfile

import pytest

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


# ---- release/package.py ----

sys.path.insert(0, str(ROOT / "release"))
import package  # noqa: E402

WHEN = datetime.datetime(2027, 1, 2, 3, 4, 6, tzinfo=datetime.timezone.utc)


def zipped(entries):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for n, body in entries.items():
            z.writestr(n, body)
    return out.getvalue()


@pytest.fixture
def built(tmp_path):
    """A repo with a build in it, small stand-ins for the pods and libs."""
    for src in package.DOCS.values():
        (tmp_path / src).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / src).write_text("## 0.8.0\n" if src == "CHANGELOG.md" else "x", encoding="utf-8")
    for p in package.PODS:
        (tmp_path / "src/fan" / p).mkdir(parents=True)
        (tmp_path / "src/fan" / p / "build.fan").write_text("x")
    for n in package.LIBS:
        (tmp_path / "src/xeto" / n).mkdir(parents=True, exist_ok=True)
        (tmp_path / "src/xeto" / n / "lib.xeto").write_text("x")
    (tmp_path / "lib/fan").mkdir(parents=True)
    (tmp_path / "lib/xeto").mkdir()
    for p in package.PODS:
        (tmp_path / "lib/fan" / (p + ".pod")).write_bytes(zipped({
            "meta.props": "pod.name=%s\npod.version=0.8.0\nbuild.host=somehost\nbuild.user=someuser\nbuild.ts=now\n" % p,
            "a.fcode": "code"}))
    for n in package.LIBS:
        (tmp_path / "lib/xeto" / (n + ".xetolib")).write_bytes(zipped({"xeto-meta.props": "version=0.8.0\n"}))
    return tmp_path


def test_a_packaged_pod_names_no_build_machine(built):
    # Wrong behavior caught: a release pod that tells the world who built it and on what machine.
    files = package.collect(built, WHEN)
    assert len(files) == 17
    for p in package.PODS:
        meta = package.props(files["lib/fan/%s.pod" % p], "meta.props")
        assert (meta["build.host"], meta["build.user"], meta["build.ts"]) == ("release", "release", "2027-01-02T03:04:06Z UTC")
        assert meta["pod.name"] == p
        assert package.leaks("x", files["lib/fan/%s.pod" % p], ["somehost", "someuser"]) == []


def test_a_word_inside_a_pod_or_lib_is_found():
    # Wrong behavior caught: a path of the build machine that compression hides from the check.
    data = zipped({"a.txt": "built in /home/me/src "})
    assert package.leaks("x.pod", data, ["/home/"]) == ["x.pod!a.txt holds '/home/'"]


@pytest.mark.parametrize("plant,said", [
    (lambda r: (r / "lib/fan/cdlComps.pod").unlink(), "cdlComps.pod is not built"),
    (lambda r: (r / "lib/xeto/kw.cdl.xetolib").write_bytes(zipped({"xeto-meta.props": "version=0.7.0\n"})), "version 0.7.0, not 0.8.0"),
    (lambda r: os.utime(r / "lib/fan/cdlResolve.pod", (1, 1)), "older than src/fan/cdlResolve"),
])
def test_a_build_that_is_not_this_release_is_refused(built, plant, said):
    # Wrong behavior caught: a zip of a missing, stale or differently versioned pod or lib.
    plant(built)
    with pytest.raises(ValueError, match=said):
        package.collect(built, WHEN)
