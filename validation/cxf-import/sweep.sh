#!/usr/bin/env bash
# sweep.sh <work dir>: run 133 fault rules and 32 other sequences of the two public projects on the component engine, and
# compare every output at every minute with what evaluate.py works out from the CDL definitions. run.sh must have been run
# on the same <work dir>, which builds the environment. Exits 1 when a sequence differs, but for the rules LINES names.
# Those take a moving average, which Haxall's comp takes of straight lines between the steps: they run once more against
# values worked out that way (evaluate.py --lines), and then none may differ.
#
# Environment: FAN_HOME and PYTHON, as for run.sh.
set -euo pipefail
[ $# -eq 1 ] || { echo "usage: sweep.sh <work dir>" >&2; exit 2; }
: "${FAN_HOME:?set FAN_HOME}"
LINES="ahu/AHU-0022 hw/HW-0011 sys/SYS-0006 vav/VAV-0005 vfd/VFD-0004"
HERE=$(cd "$(dirname "$0")" && pwd)
GEN=$(cd "$HERE/../../src/gen" && pwd)
if [ -z "${PYTHON:-}" ]; then
  if python3 -c "" >/dev/null 2>&1; then PYTHON=python3; else PYTHON=python; fi
fi
osp() { if command -v cygpath >/dev/null 2>&1; then cygpath -m "$1"; else printf '%s' "$1"; fi; }
WORK=$(cd "$1" && pwd); ENVD=$WORK/env; OUT=$WORK/sweep
[ -f "$ENVD/lib/xeto/kw.cdl.xetolib" ] || { echo "no environment in $WORK: run run.sh first" >&2; exit 2; }
rm -rf "$OUT"; mkdir "$OUT"
"$PYTHON" -X utf8 - "$(osp "$GEN")" "$(osp "$HERE")" "$(osp "$OUT")" $LINES <<'PY'
import contextlib, io, pathlib, subprocess, sys
gen, here, out = sys.argv[1], pathlib.Path(sys.argv[2]), pathlib.Path(sys.argv[3])
sys.path.insert(0, gen)
import cxf_corpora, cxf_import
fix = cxf_corpora.project("open-control-engine") / "crates/oce-cxf/tests/fixtures"
good = fix / "composite_contract/accepted"
sets = {"try.rules": sorted(cxf_corpora.project("open-control-library").glob("faults/**/graph.cxf.jsonld")),
        "try.seq": sorted(fix.glob("g36/*.jsonld")) + [fix / "utilities/optimal_start_none.jsonld", fix / "nested_composite.jsonld"] +
        [good / (n + ".jsonld") for n in ("minimal_nested", "two_level_nesting", "disabled_nested_output_with_outside_driver")]}
# what evaluate.py has no equations for, it leaves out; the importer is given the same files
def work_out(name, lib, files, *flags):
    return subprocess.Popen([sys.executable, "-X", "utf8", str(here / "evaluate.py"), *flags, str(out / (name + "-cases.json")), lib] +
                            [str(f) for f in files], stdout=subprocess.PIPE, text=True, encoding="utf-8")


jobs = {lib: work_out(lib, lib, fs) for lib, fs in sets.items()}
lines = work_out("lines", "try.rules", [f for f in sets["try.rules"] if "/".join(f.parts[-3:-1]) in sys.argv[4:]], "--lines")
if print("with --lines: " + lines.communicate()[0].strip()) or lines.returncode:
    sys.exit("evaluate.py fails")
for lib, job in jobs.items():
    said = job.communicate()[0]
    print(lib + ": " + said.strip())
    if job.returncode:
        sys.exit("evaluate.py fails")
    files = [str(f) for f in sets[lib] if "not worked out: %s:" % f not in said]
    args = ["--answers", str(here / "sweep-answers.json")] if lib == "try.seq" else []
    with contextlib.redirect_stderr(io.StringIO()) as err:
        if cxf_import.main(files + ["--lib", lib, "--out", str(out)] + args):
            sys.exit(err.getvalue())
PY
cd "$ENVD"
play() {  # play <name of a cases file>
  "$FAN_HOME/bin/fan" "$(osp "$HERE/ImportRun.fan")" "$(osp "$OUT/$1-cases.json")" > "$OUT/$1.txt" 2> "$OUT/$1.err" || true
  echo "$1: $(tail -1 "$OUT/$1.txt")"
}
for l in try.rules try.seq; do
  rm -rf "src/xeto/$l" "lib/xeto/$l.xetolib"; cp -r "$OUT/$l" src/xeto/
  "$FAN_HOME/bin/fan" xeto build $l > "$OUT/$l.log" 2>&1 || true
  [ -f "lib/xeto/$l.xetolib" ] || { tail -20 "$OUT/$l.log"; echo "$l did not compile" >&2; exit 1; }
done
play try.rules; play try.seq; play lines
odd=0
known=$(for r in $LINES; do r=${r#*/}; echo "try.rules::${r:0:1}$(echo "${r:1}" | tr 'A-Z-' 'a-z_')"; done)
for s in $(sed -n 's/^FAIL \([^ ]*\): .*/\1/p' "$OUT/try.rules.txt" "$OUT/try.seq.txt"); do
  n=$(sed -n "/^FAIL $s:/,/^[PFA0-9]/p" "$OUT/try.rules.txt" "$OUT/try.seq.txt" | grep -c '^  ')
  if grep -qx "$s" <<< "$known"; then echo "$s: $n values differ, a moving average"; else echo "$s: $n values differ"; odd=1; fi
done
for x in "try.rules 133" "try.seq 32" "lines 5"; do
  [ "$(grep -c '^PASS\|^FAIL' "$OUT/${x% *}.txt")" -eq "${x#* }" ] || { echo "${x% *}: not every sequence ran" >&2; exit 1; }
done
grep -q "^ALL PASS" "$OUT/lines.txt" || { echo "a moving average differs when worked out of straight lines too" >&2; exit 1; }
exit $odd
