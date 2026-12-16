#!/usr/bin/env bash
# Usage: capture.sh VIEWER.html OUTDIR FPS [t1,t2,...]   (network-isolated headless Chrome)
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
page=$(realpath "$1"); out=$(mkdir -p "$2" && cd "$2" && pwd)
work=$(mktemp -d); trap 'sleep 1; rm -rf "$work" 2>/dev/null || true' EXIT
bwrap --dev-bind / / --unshare-net -- bash -c '
  google-chrome --headless=new --no-sandbox --no-first-run --disable-background-networking --disable-component-update \
    --user-data-dir="$1/profile" --window-size=1600,760 --enable-webgl --ignore-gpu-blocklist --enable-unsafe-swiftshader \
    --hide-scrollbars --force-device-scale-factor=1 \
    --remote-debugging-port=9333 --remote-debugging-address=127.0.0.1 about:blank 2>"$1/chrome.err" &
  c=$!
  "$PY" -I "$2/capture.py" "file://$3" "$2/timeline.js" "$4" "$5" "$6"
  kill $c; wait $c 2>/dev/null || true
' _ "$work" "$here" "$page" "$out" "$3" "${4:-}"
