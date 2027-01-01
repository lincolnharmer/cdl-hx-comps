#!/usr/bin/env bash
# run.sh <work dir>: import the files cases.json names with cxf_import.py, compile the libs it writes beside this
# repo's own, resolve each with cdlResolve, run it on Haxall's component engine, and compare it with the values worked out by
# hand (README.md). Exits 1 when any step fails or any value differs.
#
# Environment: FAN_HOME, a stock Haxall 4.0.7 or SkySpark 4.0.7 directory. The build.sh of validation/mbl-g36 makes the
# environment under <work dir>, and nothing in FAN_HOME is changed. PYTHON, the Python 3 interpreter (default python3,
# else python). The two projects' files come from src/gen/cxf_corpora.py, which downloads them once.
set -euo pipefail
[ $# -eq 1 ] || { echo "usage: run.sh <work dir>" >&2; exit 2; }
: "${FAN_HOME:?set FAN_HOME}"
HERE=$(cd "$(dirname "$0")" && pwd)
GEN=$(cd "$HERE/../../src/gen" && pwd)
if [ -z "${PYTHON:-}" ]; then
  if python3 -c "" >/dev/null 2>&1; then PYTHON=python3; else PYTHON=python; fi
fi
osp() { if command -v cygpath >/dev/null 2>&1; then cygpath -m "$1"; else printf '%s' "$1"; fi; }
bash "$HERE/../mbl-g36/build.sh" "$1"
WORK=$(cd "$1" && pwd); ENVD=$WORK/env
rm -rf "$WORK/imported"
"$PYTHON" -X utf8 - "$(osp "$GEN")" "$(osp "$HERE")" "$(osp "$WORK/imported")" <<'PY'
import json, pathlib, sys
sys.path.insert(0, sys.argv[1])
import cxf_corpora, cxf_import
here, out = pathlib.Path(sys.argv[2]), sys.argv[3]
for x in json.loads((here / "cases.json").read_text(encoding="utf-8"))["import"]:
    src = (cxf_corpora.project(x["project"]) if "project" in x else here) / x["file"]
    args = [str(src), "--lib", x["lib"], "--out", out] + (["--answers", str(here / x["answers"])] if "answers" in x else [])
    rc = cxf_import.main(args)
    if rc:
        sys.exit("the import of %s exits %d" % (x["file"], rc))
PY
libs=$(cd "$WORK/imported" && for d in */; do echo "${d%/}"; done)
for l in $libs; do cp -r "$WORK/imported/$l" "$ENVD/src/xeto/"; done
cd "$ENVD"
# shellcheck disable=SC2086
"$FAN_HOME/bin/fan" xeto build $libs > imported.log 2>&1 || { tail -20 imported.log; exit 1; }
for l in $libs; do [ -f "lib/xeto/$l.xetolib" ] || { tail -20 imported.log; echo "$l did not compile" >&2; exit 1; }; done
"$FAN_HOME/bin/fan" "$(osp "$HERE/ImportRun.fan")" "$(osp "$HERE/cases.json")"
