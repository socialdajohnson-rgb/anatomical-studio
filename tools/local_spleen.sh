#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
python3 tools/storage.py --extra-bytes 8589934592 >/dev/null
sha256sum --quiet -c evidence/AS-327-models.sha256
envdir="$PWD/.venv/seg-cpu"
test -x "$envdir/bin/python"
test "$(realpath "$envdir")" = "$envdir"
mkdir private/as366/result
timeout 1800 nice -n 10 taskset -c 0-3 bwrap --die-with-parent --new-session --unshare-net --unshare-ipc --unshare-pid \
  --ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/lib64 /lib64 --symlink usr/bin /bin \
  --proc /proc --dev /dev --size 8589934592 --tmpfs /tmp --chdir /tmp --clearenv \
  --setenv HOME /tmp --setenv PATH /usr/bin:/bin --setenv CUDA_VISIBLE_DEVICES '' \
  --setenv OMP_NUM_THREADS 2 --setenv OPENBLAS_NUM_THREADS 2 --setenv MKL_NUM_THREADS 2 \
  --setenv TOTALSEG_HOME_DIR /tmp/seg --setenv TOTALSEG_WEIGHTS_PATH /weights \
  --ro-bind "$envdir" "$envdir" \
  --ro-bind "$PWD/private/as366/source.npz" /source.npz --bind "$PWD/private/as366/result" /out \
  --setenv TORCH_FORCE_WEIGHTS_ONLY_LOAD 1 --ro-bind "$PWD/private/totalseg/weights" /weights --ro-bind "$PWD/tools/local_spleen.py" /smoke.py -- "$envdir/bin/python" -I -B /smoke.py
