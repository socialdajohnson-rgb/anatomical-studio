#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
python3 tools/storage.py --extra-bytes 4294967296 >/dev/null
sha256sum --quiet -c evidence/AS-327-models.sha256
envdir="$PWD/.venv/seg-cpu"
test -x "$envdir/bin/python"
test "$(realpath "$envdir")" = "$envdir"
timeout 240 nice -n 10 taskset -c 0-3 bwrap --die-with-parent --new-session --unshare-net --unshare-ipc --unshare-pid \
  --ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/lib64 /lib64 --symlink usr/bin /bin \
  --proc /proc --dev /dev --size 4294967296 --tmpfs /tmp --chdir /tmp --clearenv \
  --setenv HOME /tmp --setenv PATH /usr/bin:/bin --setenv CUDA_VISIBLE_DEVICES '' \
  --setenv OMP_NUM_THREADS 2 --setenv OPENBLAS_NUM_THREADS 2 --setenv MKL_NUM_THREADS 2 \
  --setenv TOTALSEG_HOME_DIR /tmp/seg --setenv TOTALSEG_WEIGHTS_PATH /weights \
  --ro-bind "$envdir" "$envdir" \
  --setenv TORCH_FORCE_WEIGHTS_ONLY_LOAD 1 --ro-bind "$PWD/private/totalseg/weights" /weights --ro-bind "$PWD/checks/seg_synthetic.py" /smoke.py -- "$envdir/bin/python" -I -B /smoke.py
