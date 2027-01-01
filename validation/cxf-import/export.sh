#!/usr/bin/env bash
# export.sh <work dir>: write this repo's Guideline 36 sequences as CXF with cdlExport, the 116 air-side ones into
# <work dir>/exports and the chiller plant's 73 into <work dir>/exports/plant.
# The round trip test reads them: CDL_EXPORTS=<work dir>/exports pytest src/gen/test_cxf_corpora.py
#
# Environment: FAN_HOME, a stock Haxall 4.0.7 or SkySpark 4.0.7 directory. The build.sh of validation/mbl-g36 makes the
# environment under <work dir>, and nothing in FAN_HOME is changed.
set -euo pipefail
[ $# -eq 1 ] || { echo "usage: export.sh <work dir>" >&2; exit 2; }
: "${FAN_HOME:?set FAN_HOME}"
HERE=$(cd "$(dirname "$0")" && pwd)
osp() { if command -v cygpath >/dev/null 2>&1; then cygpath -m "$1"; else printf '%s' "$1"; fi; }
bash "$HERE/../mbl-g36/build.sh" "$1"
WORK=$(cd "$1" && pwd)
rm -rf "$WORK/exports"; mkdir "$WORK/exports"
cd "$WORK/env"
"$FAN_HOME/bin/fan" "$(osp "$HERE/ExportAll.fan")" "$(osp "$WORK/exports")"
