#!/usr/bin/env bash
# Functional and speed check of one run's browser dashboard in headless Chrome.
# Chrome and the driver share a private network namespace (bwrap --unshare-net): the
# debugging port is reachable only inside it, and the page cannot reach any network.
# Usage: bash tools/check_dashboard.sh RUN_DIR [software]   (default: GPU through ANGLE/OpenGL)
# Prints numbers and pass/fail flags only, never images.
set -euo pipefail
cd "$(dirname "$0")/.."
run=$(cd "${1:?usage: check_dashboard.sh RUN_DIR [software]}" && pwd)
page=$(ls "$run"/07-dashboard/Anatomy-*.html)
flags="--use-gl=angle --use-angle=gl"
[[ ${2:-} == software ]] && flags=""
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
timeout 300 bwrap --dev-bind / / --unshare-net -- bash -c '
  google-chrome --headless=new --no-sandbox --no-first-run --disable-background-networking --disable-component-update \
    --user-data-dir="$1/profile" --window-size=1600,1000 --enable-webgl --ignore-gpu-blocklist $4 \
    --remote-debugging-port=9333 --remote-debugging-address=127.0.0.1 about:blank 2>"$1/chrome.err" &
  c=$!
  "$2/.venv/seg-cpu/bin/python" -I "$2/tools/dashboard_check.py" "file://$3" "$2/tools/dashboard_check.js"
  kill $c; wait $c 2>/dev/null || true
' _ "$work" "$PWD" "$page" "$flags"
