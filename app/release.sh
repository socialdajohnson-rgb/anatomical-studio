#!/usr/bin/env bash
# Build the release zip: tests, a fabricated sample viewer, checksums. Linux, from this folder.
#   PY=/path/to/runtime/bin/python bash release.sh     ->  ../dist/AnatomicalStudio-VERSION.zip
# The zip holds code, locks, docs, tests and the fabricated sample only: no scan data, no models.
set -euo pipefail
umask 022
APP=$(cd "$(dirname "$0")" && pwd)
PY=${PY:?set PY to the runtime python (STUDIO_HOME/runtime/bin/python)}
VERSION=$(cat "$APP/VERSION")
NAME=AnatomicalStudio-$VERSION
DIST=$(cd "$APP/.." && pwd)/dist
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

echo "1/4 tests"
"$PY" -I -B -m unittest discover -s "$APP/tests" >"$work/tests.log" 2>&1 || { tail -30 "$work/tests.log"; exit 1; }
tail -n 3 "$work/tests.log"

echo "2/4 package files"
dest="$work/$NAME"
mkdir -p "$dest"
(cd "$APP" && git ls-files --cached --others --exclude-standard . ) | grep -v -E '(^|/)__pycache__/|^release\.sh$' \
    | while read -r f; do mkdir -p "$dest/$(dirname "$f")"; cp -p "$APP/$f" "$dest/$f"; done

echo "3/4 fabricated sample viewer"
STUDIO_HOME="$work/home" "$PY" -I -B "$APP/studio/studio.py" demo --engine truth --no-blender \
    --out "$work/out" --name Sample --threads 4 >/dev/null
mkdir -p "$dest/examples"
cp "$work"/out/Sample-*/"Sample viewer.html" "$dest/examples/Try the viewer.html"
if grep -q -a -e TEST_ID_823759 -e CANARY_3916 "$dest/examples/Try the viewer.html"; then
    echo "canary identifier found in sample" >&2; exit 1
fi

echo "4/4 checksums and zip"
find "$dest" -type f -exec chmod 644 {} + && chmod 755 "$dest/studio.sh" "$dest/Start.command"
(cd "$dest" && find . -type f ! -name SHA256SUMS | sed 's#^\./##' | LC_ALL=C sort | xargs -d '\n' sha256sum > SHA256SUMS)
mkdir -p "$DIST"
rm -f "$DIST/$NAME.zip"
(cd "$work" && TZ=UTC find "$NAME" -exec touch -d '2026-12-16 00:00:00' {} + && \
    LC_ALL=C find "$NAME" -type f | LC_ALL=C sort | zip -q -X -@ "$DIST/$NAME.zip")
(cd "$DIST" && sha256sum "$NAME.zip" | tee "$NAME.zip.sha256")
