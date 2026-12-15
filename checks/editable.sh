#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
python3 tools/storage.py --extra-bytes 1073741824 >/dev/null
out=$(mktemp -d "$PWD/runs/editable.XXXXXXXX")
echo "$out"
envdir="$PWD/.venv/seg-cpu"
for mode in write edit verify; do
    timeout 90 bwrap --die-with-parent --new-session --unshare-net --unshare-ipc --unshare-pid \
    --ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/lib64 /lib64 --symlink usr/bin /bin \
    --proc /proc --dev /dev --size 536870912 --tmpfs /tmp --chdir /tmp --clearenv \
    --setenv HOME /tmp --setenv PATH /usr/bin:/bin --setenv CUDA_VISIBLE_DEVICES '' \
    --setenv OMP_NUM_THREADS 2 --setenv OPENBLAS_NUM_THREADS 2 --setenv ITK_GLOBAL_DEFAULT_NUMBER_OF_THREADS 2 \
    --ro-bind "$envdir" "$envdir" --ro-bind "$PWD/pipeline/synthetic_segments.py" /code/synthetic_segments.py \
    --ro-bind "$PWD/pipeline/label_surface.py" /code/label_surface.py \
    --ro-bind "$PWD/runs/labels.7gI2QZZj/labels.npy" /labels.npy \
    --ro-bind "$PWD/evidence/AS-478-source.json" /source.json --bind "$out" /out \
    --ro-bind "$PWD/checks/editable.py" /check.py -- "$envdir/bin/python" -I -B /check.py "$mode"
done
