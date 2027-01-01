#!/usr/bin/env bash
# build.sh <work dir>: make a Haxall path environment at <work dir>/env that holds this repo's CDL libraries and
# its two pods, cdlComps and cdlResolve, compiled with Haxall's own tools. run.sh replays in that environment.
#
# Environment:
#   FAN_HOME     a Haxall 4.0.7 or SkySpark 4.0.7 directory (its bin/fan is used)
set -euo pipefail
[ $# -eq 1 ] || { echo "usage: build.sh <work dir>" >&2; exit 2; }
: "${FAN_HOME:?set FAN_HOME}"
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(cd "$HERE/../.." && pwd)
osp() { if command -v cygpath >/dev/null 2>&1; then cygpath -m "$1"; else printf '%s' "$1"; fi; }

LIBS="kw.cdl.comps kw.cdl kw.cdl.g36.common kw.cdl.g36.ahu kw.cdl.g36.terminal kw.cdl.g36.plant kw.cdl.resolve"
mkdir -p "$1"; WORK=$(cd "$1" && pwd); ENVD=$WORK/env
rm -rf "$ENVD/src" "$ENVD/lib"
mkdir -p "$ENVD/src/xeto" "$ENVD/src/fan" "$ENVD/lib/xeto" "$ENVD/lib/fan"
for l in $LIBS; do cp -r "$REPO/src/xeto/$l" "$ENVD/src/xeto/"; done
cp -r "$REPO/src/fan/cdlComps" "$REPO/src/fan/cdlResolve" "$ENVD/src/fan/"
printf 'path=%s;%s\n' "$(osp "$ENVD")" "$(osp "$FAN_HOME")" > "$ENVD/fan.props"
echo "repo $(git -C "$REPO" describe --always --dirty 2>/dev/null || echo unknown)" > "$ENVD/build.log"

cd "$ENVD"
for p in cdlComps cdlResolve; do
  "$FAN_HOME/bin/fan" src/fan/$p/build.fan compile >> build.log 2>&1 || { tail -20 build.log; echo "$p build failed" >&2; exit 1; }
  [ -f lib/fan/$p.pod ] || { echo "missing lib/fan/$p.pod" >&2; exit 1; }
done
"$FAN_HOME/bin/fan" xeto build $LIBS >> build.log 2>&1 || { tail -20 build.log; echo "xeto build failed" >&2; exit 1; }
for l in $LIBS; do [ -f "lib/xeto/$l.xetolib" ] || { echo "missing lib/xeto/$l.xetolib" >&2; exit 1; }; done
echo "built: $ENVD (log: $ENVD/build.log)"
