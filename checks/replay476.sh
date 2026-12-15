#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
src=$(mktemp -d "$PWD/runs/geometry476.XXXXXXXX")
trap 'rm -rf -- "$src"' EXIT
python3 -I checks/replay476.py "$src"
ulimit -v 524288
ulimit -t 60
timeout 75 bwrap --new-session --unshare-net --unshare-pid --unshare-ipc --die-with-parent --clearenv \
 --ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/lib64 /lib64 --symlink usr/bin /bin --dev /dev --proc /proc \
 --ro-bind "$src" /src --ro-bind "$PWD/checks/geometry476.py" /bench.py \
 --chdir / -- python3 -I -B /bench.py | python3 -I checks/replay476.py check
