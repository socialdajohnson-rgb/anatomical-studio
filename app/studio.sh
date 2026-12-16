#!/usr/bin/env bash
# Anatomical Studio for Linux x86_64.
#   ./studio.sh setup [--wheels DIR]... [--models-from DIR]   one-time install (the only network use)
#   ./studio.sh doctor | demo | list FOLDER | build FOLDER [--series N] | rebuild WORK_DIR   (see --help)
set -euo pipefail
umask 077
APP=$(cd "$(dirname "$0")" && pwd)
fail() { printf '%s\n' "$1" >&2; exit 1; }
[ "$(uname -s)" = Linux ] && [ "$(uname -m)" = x86_64 ] \
    || fail 'This launcher is for Linux on x86_64. On an Apple silicon Mac, open Start.command.'
if [ -f "$APP/SHA256SUMS" ]; then
    (cd "$APP" && sha256sum --quiet --strict -c SHA256SUMS) || fail 'Some app files are missing or changed. Get a fresh copy.'
fi
export STUDIO_HOME=${STUDIO_HOME:-${XDG_DATA_HOME:-$HOME/.local/share}/anatomical-studio}
unset PYTHONHOME PYTHONPATH
export PYTHONNOUSERSITE=1 PYTHONUTF8=1
if [ "${1:-}" = setup ]; then
    shift
    PY312=$(command -v python3.12) || fail 'Setup needs Python 3.12 (Ubuntu 24.04: sudo apt install python3.12 python3.12-venv).'
    exec "$PY312" -I -B "$APP/setup/install.py" "$STUDIO_HOME" "$@"
fi
PY="$STUDIO_HOME/runtime/bin/python"
[ -x "$PY" ] && "$PY" -I -B "$APP/setup/install.py" "$STUDIO_HOME" --check \
    || fail "Not set up yet (or setup is out of date). Run:  $0 setup"
exec "$PY" -I -B "$APP/studio/studio.py" "$@"
