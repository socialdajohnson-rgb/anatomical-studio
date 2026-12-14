#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/.."
dir=$(mktemp -d "$PWD/runs/display.XXXXXX")
echo "$dir"
CUDA_VISIBLE_DEVICES='' timeout 110 /home/alex/Applications/blender-5.3.0-linux-x64/blender -b --factory-startup --disable-autoexec --offline-mode -t 6 runs/AS-002/integrated/phantom.blend --python-exit-code 1 --python tools/style.py -- "$dir" >"$dir.log" 2>&1 || { tail -20 "$dir.log"; exit 1; }
ls -lh "$dir"
