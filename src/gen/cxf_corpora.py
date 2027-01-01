#!/usr/bin/env python3
#
# Copyright (c) 2026, kW Engineering
# Licensed under the Academic Free License version 3.0
#
"""Two public projects that write CXF, as test data for the importer. Nothing of theirs is kept in this repo.

  python -X utf8 src/gen/cxf_corpora.py              # download what the cache lacks, and check it
  python -X utf8 src/gen/cxf_corpora.py --check      # check the cache, download nothing

open-control-library holds fault detection rules. open-control-engine holds test fixtures, good and bad, and CXF made
from MBL sequences by an older modelica-json. Each is taken from GitHub at a pinned commit, and only its .jsonld files
and its licences are unpacked, into $KW_CDL_CXF_CACHE, else ~/.cache/kw-cdl/cxf. One digest over all of a project's
files is checked each time. Both projects are licensed MIT or Apache-2.0, at the user's choice, and the files made from
MBL are under MBL's licence. All three allow this use.
"""
import hashlib
import io
import os
import pathlib
import shutil
import sys
import tarfile
import urllib.request

ARCHIVE = "https://codeload.github.com/jscott3201/%s/tar.gz/%s"
# project -> (commit, number of files, digest of them as digest() takes it)
PINS = {
    "open-control-library": ("fae839e5fd4f144e359dcd0c753cdaf4f20e5d07", 894,
                             "c60d863a75806760b68a194a16221d2b103fce3cac5e5047c257dfbd34c0d6ad"),
    "open-control-engine": ("45e3dea9f54feff00ef7ee967a5307f0e954bffd", 282,
                             "424e596dd80bca7669f016bedf605a9dba92e84b6a638ff38b16c88d8579690b"),
}


class CorpusError(Exception):
    pass


def root():
    env = os.environ.get("KW_CDL_CXF_CACHE")
    return pathlib.Path(env) if env else pathlib.Path.home() / ".cache" / "kw-cdl" / "cxf"


def digest(d):
    """(number of files, sha256 over every file's path and sha256) of a project's directory."""
    h, n = hashlib.sha256(), 0
    for f in sorted((p for p in d.rglob("*") if p.is_file()), key=lambda p: p.relative_to(d).parts):
        h.update(("%s %s\n" % (f.relative_to(d).as_posix(), hashlib.sha256(f.read_bytes()).hexdigest())).encode())
        n += 1
    return n, h.hexdigest()


def wanted(name):
    return name.endswith(".jsonld") or name.rsplit("/", 1)[-1].startswith("LICENSE") or name.endswith("/legal.html")


def unpack(data, d):
    """Write a project's wanted files under `d`. Only plain files are taken, and none outside it."""
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        for m in tar:
            rel = pathlib.PurePosixPath(m.name).parts[1:]
            if not m.isfile() or not rel or not wanted(m.name) or ".." in rel or m.name.startswith("/"):
                continue
            f = d.joinpath(*rel)
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(tar.extractfile(m).read())


def project(name, fetch=True):
    """The checked directory of one project."""
    commit, n, want = PINS[name]
    d = root() / ("%s-%s" % (name, commit[:8]))
    if not d.is_dir():
        if not fetch:
            raise CorpusError("no %s in %s; run: python -X utf8 src/gen/cxf_corpora.py" % (name, root()))
        req = urllib.request.Request(ARCHIVE % (name, commit), headers={"User-Agent": "cxf-corpora-fetch"})
        with urllib.request.urlopen(req, timeout=120) as r:
            data = r.read()
        part = d.with_name(d.name + ".part")
        shutil.rmtree(part, ignore_errors=True)
        part.mkdir(parents=True)
        unpack(data, part)
        if digest(part) != (n, want):
            raise CorpusError("%s at %s holds %d files with digest %s, and the pin is %d and %s" % ((name, commit) + digest(part) + (n, want)))
        os.replace(part, d)
    if digest(d) != (n, want):
        raise CorpusError("%s does not match its pin; delete it and run this again" % d)
    return d


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if args not in ([], ["--check"]):
        sys.exit("usage: cxf_corpora.py [--check]")
    try:
        for name in PINS:
            print("%s: %s" % (name, project(name, not args)))
    except (CorpusError, OSError) as e:
        print("cxf_corpora: %s" % e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
