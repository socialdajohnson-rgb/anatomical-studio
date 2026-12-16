#!/usr/bin/env bash
# Developer check of one viewer page in headless Chrome: load time, frame time, controls, errors.
# Chrome and the driver share a private network namespace (bwrap --unshare-net): the debugging
# port is reachable only inside it, and the page cannot reach any network. Linux only.
# Usage: PY=runtime/bin/python bash check_viewer.sh "VIEWER.html" [software|angle-gl]
# SHOTS=DIR also saves review screenshots (open, front, axial cut, sagittal cut) to DIR.
# angle-gl forces ANGLE on desktop OpenGL; under headless capture on some NVIDIA drivers it drops
# opaque draws, so the default leaves the backend to Chrome.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
page=$(realpath "${1:?usage: check_viewer.sh VIEWER.html [software|angle-gl]}")
export PY=${PY:-python3}
flags="--enable-unsafe-swiftshader"
[[ ${2:-} == angle-gl ]] && flags="--use-gl=angle --use-angle=gl"
[[ ${2:-} == software ]] && flags="--use-gl=angle --use-angle=swiftshader --enable-unsafe-swiftshader"
work=$(mktemp -d)
trap 'sleep 1; rm -rf "$work" 2>/dev/null || true' EXIT
timeout 300 bwrap --dev-bind / / --unshare-net -- bash -c '
  google-chrome --headless=new --no-sandbox --no-first-run --disable-background-networking --disable-component-update \
    --user-data-dir="$1/profile" --window-size=1600,1000 --enable-webgl --ignore-gpu-blocklist $4 \
    --remote-debugging-port=9333 --remote-debugging-address=127.0.0.1 about:blank 2>"$1/chrome.err" &
  c=$!
  "$PY" -I "$2/viewer_check.py" "file://$3" "$2/viewer_check.js" $5
  kill $c; wait $c 2>/dev/null || true
'  _ "$work" "$here" "$page" "$flags" "${SHOTS:+$(mkdir -p "$SHOTS" && cd "$SHOTS" && pwd)}"
