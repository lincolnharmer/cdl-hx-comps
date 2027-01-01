#!/usr/bin/env bash
# export.sh <work dir>: write this repo's 116 Guideline 36 sequences as CXF into <work dir>/exports, with cdlExport.
# The round trip test reads them: CDL_EXPORTS=<work dir>/exports pytest src/gen/test_cxf_corpora.py
#
# Environment: FAN_HOME and HX_ENV_PATH, as for validation/mbl-g36, whose build.sh makes the environment.
set -euo pipefail
[ $# -eq 1 ] || { echo "usage: export.sh <work dir>" >&2; exit 2; }
: "${FAN_HOME:?set FAN_HOME}" "${HX_ENV_PATH:?set HX_ENV_PATH}"
HERE=$(cd "$(dirname "$0")" && pwd)
osp() { if command -v cygpath >/dev/null 2>&1; then cygpath -m "$1"; else printf '%s' "$1"; fi; }
bash "$HERE/../mbl-g36/build.sh" "$1"
WORK=$(cd "$1" && pwd)
rm -rf "$WORK/exports"; mkdir "$WORK/exports"
cd "$WORK/env"
"$FAN_HOME/bin/fan" "$(osp "$HERE/ExportAll.fan")" "$(osp "$WORK/exports")"
