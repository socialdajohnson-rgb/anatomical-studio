#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
src=$(mktemp -d "$PWD/runs/geometry477.XXXXXXXX")
trap 'rm -rf -- "$src"' EXIT
python3 -I checks/replay477.py "$src"
sha256sum -c --quiet evidence/first-run.sha256
cp runs/AS-002/integrated/{Left,Right,Top}.obj "$src/"
ulimit -v 524288
ulimit -t 60
timeout 75 bwrap --new-session --unshare-net --unshare-pid --unshare-ipc --die-with-parent --clearenv \
 --ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/lib64 /lib64 --symlink usr/bin /bin --dev /dev --proc /proc \
 --ro-bind "$src" /src --ro-bind "$PWD/checks/geometry477.py" /bench.py \
 --chdir / -- python3 -I -B /bench.py | python3 -I checks/replay477.py check
