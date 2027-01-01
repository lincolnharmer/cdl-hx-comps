#!/usr/bin/env bash
# regen_plant.sh -- rebuild the plant lib's inputs from MBL with modelica-json, and verify them.
#
#   MBL_PLANT_DIR=<modelica-buildings clone> MJ_PLANT_DIR=<modelica-json clone> bash src/gen/regen_plant.sh
#
# The plant lib comes from a later MBL and modelica-json than the other libs, so it has its own pins, stamp_plant.json,
# and its own source directory, $KW_CDL_PLANT_SOURCE or ~/.cache/kw-cdl/source-plant, which this script empties first.
# The two clones must be at the pinned commits. package-lock-plant.json pins modelica-json's dependencies: the script
# copies it into MJ_PLANT_DIR and runs `npm ci` there, which replaces its node_modules.
#
# What it writes (cxf_source.py describes the layout): the CXF and the pruned json of every class of
# G36.Plants.Chillers outside Validation, and of the classes outside Plants they use (plant.py SHARED).
# Then it checks every file against source_manifest_plant.json.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
: "${MBL_PLANT_DIR:?set MBL_PLANT_DIR to a modelica-buildings clone at the commit stamp_plant.json pins}"
: "${MJ_PLANT_DIR:?set MJ_PLANT_DIR to a modelica-json clone at the commit stamp_plant.json pins}"
if python3 -c "" >/dev/null 2>&1; then PY=python3; else PY=python; fi
stamp() { "$PY" -X utf8 -c "import json,sys; print(json.load(open(sys.argv[1], encoding='utf-8'))[sys.argv[2]])" \
  "$HERE/stamp_plant.json" "$1"; }
[ "$(git -C "$MBL_PLANT_DIR" rev-parse HEAD)" = "$(stamp mblCommit)" ] \
  || { echo "MBL_PLANT_DIR is not at $(stamp mblCommit)" >&2; exit 1; }
[ "$(git -C "$MJ_PLANT_DIR" rev-parse HEAD)" = "$(stamp modelicaJson)" ] \
  || { echo "MJ_PLANT_DIR is not at $(stamp modelicaJson)" >&2; exit 1; }
SRC="${KW_CDL_PLANT_SOURCE:-$HOME/.cache/kw-cdl/source-plant}"
# As regen_cxf.sh does: empty only a directory this script wrote, or an empty or new one, and never one in this repo.
MARK=".kw-cdl-source"
inside=$("$PY" -c "import pathlib,sys; s,r=(pathlib.Path(a).resolve() for a in sys.argv[1:]); print(s==r or r in s.parents)" \
  "$SRC" "$HERE/../..")
[ "$inside" = "False" ] || { echo "KW_CDL_PLANT_SOURCE $SRC is inside the repo; choose a directory outside it" >&2; exit 1; }
if [ -d "$SRC" ] && [ -n "$(ls -A "$SRC")" ] && [ ! -f "$SRC/$MARK" ]; then
  echo "$SRC is not empty and was not written by this script (no $MARK); set KW_CDL_PLANT_SOURCE to another directory" >&2
  exit 1
fi
cp "$HERE/package-lock-plant.json" "$MJ_PLANT_DIR/package-lock.json"
(cd "$MJ_PLANT_DIR" && npm ci --ignore-scripts --omit=dev --no-audit --no-fund >/dev/null)
win() { if command -v cygpath >/dev/null 2>&1; then cygpath -w "$1"; else echo "$1"; fi; }
export MODELICAPATH="$(win "$MBL_PLANT_DIR")"
OUT="$(mktemp -d)"
trap 'rm -rf "$OUT"' EXIT
# One run converts the whole package and every class it uses, the shared ones and the CDL blocks included.
(cd "$OUT" && MSYS_NO_PATHCONV=1 node "$(win "$MJ_PLANT_DIR/app.js")" -l warn \
   -i "$(win "$MBL_PLANT_DIR/Buildings/Controls/OBC/ASHRAE/G36/Plants/Chillers")" --exclude '**.Validation' \
   -o json,cxf -d . -p 2>&1 | grep -v 'INVALID_ALT_NUMBER\|trace-warnings' || true)
rm -rf "$SRC"
mkdir -p "$SRC"
touch "$SRC/$MARK"
"$PY" -X utf8 "$HERE/plant.py" pin "$OUT" "$SRC" "$(win "$MBL_PLANT_DIR")"
"$PY" -X utf8 "$HERE/cxf_source.py" --plant --check "$SRC"
