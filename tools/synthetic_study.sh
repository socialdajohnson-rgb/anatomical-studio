#!/usr/bin/env bash
# AS-233 one local synthetic build. Fresh destination for every run.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
python3 tools/storage.py --extra-bytes 1200000000 >/dev/null
dir=$(mktemp -d "$PWD/runs/study.XXXXXX")
echo "$dir"
export CUDA_VISIBLE_DEVICES=''
.venv/meta/bin/python -I tools/synthetic_study.py "$dir"
blender=(/home/alex/Applications/blender-5.3.0-linux-x64/blender -b --factory-startup --disable-autoexec --offline-mode -t 6)
for job in build verify render; do
    inputs=()
    if [ "$job" != build ]; then inputs+=("$dir/Synthetic-Study.blend"); fi
    timeout 160 "${blender[@]}" "${inputs[@]}" --python-exit-code 1 --python tools/study_scene.py -- "$job" "$dir" > "$dir/$job.log" 2>&1 || { tail -15 "$dir/$job.log"; exit 1; }
done
test -s "$dir/reopen.json"
test -s "$dir/Synthetic-Study.png"
echo "PASS | Synthetic scene built, reopened, checked and rendered"
