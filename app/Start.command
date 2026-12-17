#!/bin/bash
set -euo pipefail
umask 077
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
cd "$(dirname "$0")"
APP="$PWD"
echo 'Anatomical Studio'
fail() { printf '\n%s\n' "$1" >&2; exit 1; }
[ "$(uname -s)" = Darwin ] && [ "$(uname -m)" = arm64 ] || fail 'This preview needs an Apple silicon Mac running natively.'
[ "$(sw_vers -productVersion | cut -d. -f1)" -ge 14 ] || fail 'This preview needs macOS 14 or later.'
[ -x /usr/bin/sandbox-exec ] || fail 'The required Mac network isolation tool is unavailable.'
[ -f SHA256SUMS ] || fail "This is a source checkout or source ZIP. Download the packaged AnatomicalStudio-$(cat VERSION).zip from the project's GitHub Releases page."
shasum --algorithm 256 --check --quiet --strict SHA256SUMS || fail 'Incomplete or changed download. Unzip a fresh copy of the release ZIP.'
if [ "${1:-}" = setup ] && [ "$#" -ne 1 ]; then
  fail 'Usage: ./Start.command setup'
fi
ROOT="${STUDIO_HOME:-$HOME/Library/Application Support/Anatomical Studio}"
[ ! -L "$ROOT" ] || fail 'Choose a local installation.'
mkdir -p "$ROOT"
[ -O "$ROOT" ] || fail 'Cannot confirm the local app folder owner.'
chmod 700 "$ROOT"
cd "$ROOT"
ROOT="$PWD"

export PYTHONNOUSERSITE=1
unset PYTHONHOME PYTHONPATH
export PYTHONUTF8=1
RUNTIME="$ROOT/cpython-3.12.16"
PY="$RUNTIME/python/bin/python3.12"
if ! { [ -x "$PY" ] && "$PY" -I -B "$APP/setup/install.py" "$ROOT" --check; }; then
  if [ "$#" -eq 0 ]; then
    if ! reply=$(/usr/bin/osascript -e 'display dialog "Install the local 3D preview? Setup downloads about 1.8 GB of software and models from GitHub and PyPI, each checked against a pinned hash. Keep 25 GB free for setup and temporary work. No scan folder is needed during setup." buttons {"Cancel", "Install"} default button "Install" cancel button "Cancel" with title "Anatomical Studio"' 2>&1); then
      case "$reply" in *'(-128)'*) exit 0 ;; esac
      fail 'Could not open the setup dialog. In Terminal, run ./Start.command setup.'
    fi
  elif [ "$1" != setup ]; then
    fail 'Setup is required. Run ./Start.command setup, then try this command again.'
  fi
  FREE=$(df -Pk "$ROOT" | awk 'END {print $4}')
  [ "$FREE" -ge 24414063 ] || fail 'Please free up 25 GB and try again.'
  if [ ! -x "$PY" ]; then
    [ ! -e "$RUNTIME" ] || fail 'An incomplete Python runtime exists. See INSTALL-MAC.md for reset steps.'
    STAGE=$(mktemp -d "$ROOT/.python.XXXXXXXX")
    trap 'rm -rf -- "$STAGE"' EXIT
    echo 'Preparing the local Python runtime…'
    curl -q --fail --location --proto '=https' --proto-redir '=https' --connect-timeout 30 --max-time 600 --max-filesize 22885300 --retry 2 --retry-all-errors -o "$STAGE/runtime.tar.gz" 'https://github.com/astral-sh/python-build-standalone/releases/download/20261215/cpython-3.12.16%2B20261215-aarch64-apple-darwin-install_only.tar.gz' \
      || fail 'Could not download the private Python runtime. Check your connection, then start setup again.'
    echo "8f49cf65aeaf5f9e412ba809c8fd298bdd062e51995dcbe68fc566d70495ead4  $STAGE/runtime.tar.gz" | shasum -a 256 -c - >/dev/null || fail 'Runtime checksum mismatch.'
    tar -xzf "$STAGE/runtime.tar.gz" -C "$STAGE"
    rm "$STAGE/runtime.tar.gz"
    mv "$STAGE" "$RUNTIME"
    trap - EXIT
  fi
  "$PY" -I -B "$APP/setup/install.py" "$ROOT" || fail 'Setup could not finish. Start setup again to retry; verified downloads are kept.'
elif [ "${1:-}" = setup ]; then
  echo 'Setup is already complete.'
fi
[ "${1:-}" != setup ] || exit 0
export STUDIO_HOME="$ROOT"
if [ "$#" -gt 0 ]; then
  exec "$PY" -I -B "$APP/studio/studio.py" "$@"
fi
exec "$PY" -I -B "$APP/mac/dialogs.py"
