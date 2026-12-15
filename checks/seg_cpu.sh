#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
python3 tools/storage.py --extra-bytes 536870912 >/dev/null
envdir="$PWD/.venv/seg"
test -x "$envdir/bin/python"
test "$(realpath "$envdir")" = "$envdir"
timeout 90 bwrap --die-with-parent --new-session --unshare-net --unshare-ipc --unshare-pid \
  --ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/lib64 /lib64 --symlink usr/bin /bin \
  --proc /proc --dev /dev --size 536870912 --tmpfs /tmp --chdir /tmp --clearenv \
  --setenv HOME /tmp --setenv PATH /usr/bin:/bin --setenv CUDA_VISIBLE_DEVICES '' \
  --setenv OMP_NUM_THREADS 2 --setenv OPENBLAS_NUM_THREADS 2 --setenv MKL_NUM_THREADS 2 \
  --setenv TOTALSEG_HOME_DIR /tmp/seg --setenv TOTALSEG_WEIGHTS_PATH /tmp/seg/weights \
  --ro-bind "$envdir" "$envdir" --ro-bind "$PWD/plan/cpu-candidates.lock" /lock \
  --ro-bind "$PWD/checks/seg_cpu.py" /smoke.py -- "$envdir/bin/python" -I -B /smoke.py
