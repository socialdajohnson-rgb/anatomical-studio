#!/usr/bin/env bash
# Functional and speed check of one run's browser dashboard in headless Chrome.
# Chrome and the driver share a private network namespace (bwrap --unshare-net): the
# debugging port is reachable only inside it, and the page cannot reach any network.
# Usage: bash tools/check_dashboard.sh RUN_DIR [software|angle-gl]   (default: Chrome's own GPU backend)
# angle-gl forces ANGLE on desktop OpenGL; under headless capture on this NVIDIA driver it drops
# opaque draws (seen 16 Dec 2026), so review screenshots use the default backend.
# Prints numbers and pass/fail flags. SHOTS=DIR also saves review screenshots of the page to DIR.
set -euo pipefail
cd "$(dirname "$0")/.."
run=$(cd "${1:?usage: check_dashboard.sh RUN_DIR [software]}" && pwd)
page=$(ls "$run"/07-dashboard/Anatomy-*.html)
flags="--enable-unsafe-swiftshader"
[[ ${2:-} == angle-gl ]] && flags="--use-gl=angle --use-angle=gl"
[[ ${2:-} == software ]] && flags="--use-gl=angle --use-angle=swiftshader --enable-unsafe-swiftshader"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
timeout 300 bwrap --dev-bind / / --unshare-net -- bash -c '
  google-chrome --headless=new --no-sandbox --no-first-run --disable-background-networking --disable-component-update \
    --user-data-dir="$1/profile" --window-size=1600,1000 --enable-webgl --ignore-gpu-blocklist $4 \
    --remote-debugging-port=9333 --remote-debugging-address=127.0.0.1 about:blank 2>"$1/chrome.err" &
  c=$!
  "$2/.venv/seg-cpu/bin/python" -I "$2/tools/dashboard_check.py" "file://$3" "$2/tools/dashboard_check.js" $5
  kill $c; wait $c 2>/dev/null || true
' _ "$work" "$PWD" "$page" "$flags" "${SHOTS:+$(mkdir -p "$SHOTS" && cd "$SHOTS" && pwd)}"
