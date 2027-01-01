#!/usr/bin/env python3
#
# Copyright (c) 2027, kW Engineering
# Licensed under the Academic Free License version 3.0
#
"""Make the release files from a build in this repo: <out>/cdl-hx-comps-<version>.zip and <out>/SHA256SUMS.

  python3 release/package.py <out dir> [--stock <Haxall or SkySpark dir>]...

Build first, as the readme says, from a clean checkout. It refuses an uncommitted change, a pod or lib that is missing,
older than its source or at another version, and a file that holds this machine's user, host or directories. --stock
checks that the zip replaces no file of that install. Python 3.12 or later, no packages.

The Fantom compiler writes the build machine's user and host into a pod. They are replaced with "release" here. Every
date in the files is the commit's, so the same commit packages to the same bytes wherever the build gives the same."""
import argparse
import datetime
import hashlib
import io
import os
import pathlib
import re
import socket
import subprocess
import sys
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
PODS = ("cdlComps", "cdlResolve")
LIBS = ("kw.cdl", "kw.cdl.comps", "kw.cdl.doc", "kw.cdl.g36.ahu", "kw.cdl.g36.common", "kw.cdl.g36.plant",
        "kw.cdl.g36.terminal", "kw.cdl.resolve")
DOCS = {"INSTALL.txt": "release/INSTALL.txt", "LICENSE": "LICENSE", "CHANGELOG.md": "CHANGELOG.md",
        "KnownIssues.md": "src/xeto/kw.cdl.doc/KnownIssues.md",
        "NOTICE": "src/xeto/kw.cdl/NOTICE", "NOTICE-plant": "src/xeto/kw.cdl.g36.plant/NOTICE",
        "run_sequence.fan": "examples/run_sequence.fan"}


def version(root=ROOT):
    """The version the changelog opens with. src/gen/test_release.py holds every pod and lib to it."""
    return re.search(r"^## (\d+\.\d+\.\d+)", (root / "CHANGELOG.md").read_text(encoding="utf-8"), re.M).group(1)


def machine_words():
    """What a file must not hold: this machine's user, host and directories. Short names are only looked for in paths."""
    home, user, host = str(pathlib.Path.home()), os.environ.get("USER") or pathlib.Path.home().name, socket.gethostname()
    words = {str(ROOT), home + "/", "/home/", "/Users/", "C:\\Users", "/tmp/"}
    words |= {w for w in (user, host) if len(w) > 4}
    if os.environ.get("FAN_HOME"):
        words.add(os.environ["FAN_HOME"])
    return sorted(words)


def rezip(data, when, edit=lambda name, body: body):
    """A zip's bytes again, each entry dated `when` and passed through edit(name, bytes), in the order it has."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as src, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
        for e in src.infolist():
            info = zipfile.ZipInfo(e.filename, when.timetuple()[:6])
            info.compress_type, info.external_attr = zipfile.ZIP_DEFLATED, 0o644 << 16
            dst.writestr(info, edit(e.filename, src.read(e)))
    return out.getvalue()


def clean_pod_meta(when):
    """An edit of a pod's meta.props: no build user or host, and the commit's time."""
    new = {"build.host": "release", "build.user": "release", "build.ts": when.strftime("%Y-%m-%dT%H:%M:%SZ UTC"),
           "build.tsKey": when.strftime("%y%m%d%H%M%S"), "build.platform": None}

    def edit(name, body):
        if name != "meta.props":
            return body
        lines = []
        for line in body.decode("utf-8").splitlines():
            k = line.partition("=")[0]
            if k not in new:
                lines.append(line)
            elif new[k] is not None:
                lines.append(k + "=" + new[k])
        return ("\n".join(lines) + "\n").encode("utf-8")
    return edit


def props(data, name):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        return dict(line.split("=", 1) for line in z.read(name).decode("utf-8").splitlines() if "=" in line)


def leaks(name, data, words):
    """Each word a file holds, the entries of a pod or lib read unpacked."""
    bodies = [(name, data)]
    if zipfile.is_zipfile(io.BytesIO(data)):
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            bodies = [(name + "!" + n, z.read(n)) for n in z.namelist()] + [(name, "\n".join(z.namelist()).encode())]
    return ["%s holds %r" % (n, w) for n, b in bodies for w in words if w.encode("utf-8") in b]


def newest(path):
    return max(f.stat().st_mtime for f in path.rglob("*") if f.is_file())


def collect(root, when):
    """{path in the zip: bytes}, or a ValueError that says what is wrong with the build."""
    want, files = version(root), {}
    built = [("lib/fan/%s.pod" % p, "src/fan/" + p, "meta.props", "pod.version", clean_pod_meta(when)) for p in PODS] + \
            [("lib/xeto/%s.xetolib" % n, "src/xeto/" + n, "xeto-meta.props", "version", lambda _, b: b) for n in LIBS]
    for path, src, meta, key, edit in built:
        f = root / path
        if not f.is_file():
            raise ValueError("%s is not built: see Building in the readme" % path)
        if f.stat().st_mtime < newest(root / src):
            raise ValueError("%s is older than %s: build again" % (path, src))
        data = f.read_bytes()
        got = props(data, meta).get(key)
        if got != want:
            raise ValueError("%s is version %s, not %s" % (path, got, want))
        files[path] = rezip(data, when, edit)
    for name, src in DOCS.items():
        files["cdl-hx-comps-%s/%s" % (want, name)] = (root / src).read_bytes()
    return files


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("out")
    ap.add_argument("--stock", action="append", default=[], help="an install the zip must replace no file of")
    a = ap.parse_args(argv)
    git = lambda *args: subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, check=True).stdout.strip()
    if git("status", "--porcelain"):
        sys.exit("refused: the checkout has changes that are not committed")
    when = datetime.datetime.fromtimestamp(int(git("log", "-1", "--format=%ct")), datetime.timezone.utc)
    try:
        files = collect(ROOT, when)
    except ValueError as e:
        sys.exit("refused: %s" % e)
    files["cdl-hx-comps-%s/INSTALL.txt" % version()] += ("\nBuilt from commit %s\n" % git("rev-parse", "HEAD")).encode("ascii")
    bad = [x for n, b in files.items() for x in leaks(n, b, machine_words())]
    bad += ["%s is in %s already" % (n, s) for s in a.stock for n in files if (pathlib.Path(s) / n).exists()]
    if bad:
        sys.exit("refused:\n  " + "\n  ".join(bad))
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    name = "cdl-hx-comps-%s.zip" % version()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for n in sorted(files):
            info = zipfile.ZipInfo(n, when.timetuple()[:6])
            info.compress_type, info.external_attr = zipfile.ZIP_DEFLATED, 0o644 << 16
            z.writestr(info, files[n])
    (out / name).write_bytes(buf.getvalue())
    sums = "%s  %s\n" % (hashlib.sha256(buf.getvalue()).hexdigest(), name)
    (out / "SHA256SUMS").write_bytes(sums.encode("ascii"))
    print("%s from commit %s: %d files, %d bytes" % (name, git("rev-parse", "HEAD"), len(files), len(buf.getvalue())))
    print(sums, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
