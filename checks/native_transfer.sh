#!/usr/bin/env bash
set -euo pipefail
umask 077
ulimit -c 0
cd "$(dirname "$0")/.."
python3 tools/storage.py --extra-bytes 2147483648 >/dev/null
out=$(mktemp -d "$PWD/runs/native.XXXXXXXX")
echo "$out"
app="$PWD/private/as554/Slicer-5.12.4-linux-amd64"
sha512sum --quiet -c evidence/AS-554.sha512
sha256sum --quiet -c evidence/AS-554-deps.sha256
python3 -I checks/slicer_tree.py | cmp - evidence/AS-554-tree.txt
test -x "$app/Slicer"
mkdir "$out/inputs" "$out/result"
python3 -I - "$out/inputs" <<'PY'
from pathlib import Path
import hashlib,json,sys
data=Path('runs/slicer.GiGI2jw8/result/Native.seg.nrrd').read_bytes()
assert hashlib.sha256(data).hexdigest()==json.loads(Path('evidence/AS-554.json').read_text())['native_sha256']
Path(sys.argv[1],'Native.seg.nrrd').write_bytes(data)
PY
log="$out/EXPORT.log"
timeout 120 bwrap --new-session --die-with-parent --unshare-net --unshare-pid --unshare-ipc \
  --ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/lib64 /lib64 --symlink usr/bin /bin \
  --ro-bind /etc/fonts /etc/fonts --proc /proc --dev /dev --size 2147483648 --tmpfs /tmp \
  --dir /tmp/home --dir /tmp/runtime --chdir /tmp/home --clearenv --setenv PATH /usr/bin:/bin \
  --setenv HOME /tmp/home --setenv USER studio --setenv LANG C.UTF-8 --setenv XDG_RUNTIME_DIR /tmp/runtime \
  --setenv XDG_CONFIG_HOME /tmp/home/.config --setenv XDG_DATA_HOME /tmp/home/.local/share \
  --dir /tmp/.X11-unix --setenv __EGL_VENDOR_LIBRARY_FILENAMES /usr/share/glvnd/egl_vendor.d/50_mesa.json --setenv __GLX_VENDOR_LIBRARY_NAME mesa \
  --setenv QT_QPA_PLATFORM xcb --setenv DISPLAY :91 --setenv QT_OPENGL software --setenv LIBGL_ALWAYS_SOFTWARE 1 \
  --setenv OMP_NUM_THREADS 2 --setenv OPENBLAS_NUM_THREADS 2 --setenv ITK_GLOBAL_DEFAULT_NUMBER_OF_THREADS 2 \
  --ro-bind "$PWD/private/as554/libs/usr/lib/x86_64-linux-gnu" /support --setenv LD_LIBRARY_PATH /support \
  --ro-bind "$app" /app --ro-bind "$PWD/checks/native_export.py" /check.py \
  --ro-bind "$out/inputs" /input --bind "$out/result" /out \
  --ro-bind "$PWD/private/as554/libs/usr/bin/Xvfb" /xvfb -- /bin/bash -ec '
    /xvfb :91 -nolisten tcp -screen 0 1280x900x24 -noreset &
    pid=$!
    trap "kill $pid 2>/dev/null || true" EXIT
    for i in {1..100}; do
        [[ -S /tmp/.X11-unix/X91 ]] && break
        sleep .05
    done
    test -S /tmp/.X11-unix/X91
    /app/Slicer --no-splash --no-main-window --disable-cli-modules --modules-to-ignore DICOM \
    --python-script /check.py
  ' >"$log" 2>&1 || { tail -10 "$log" | cut -c1-200;exit 1; }
grep -F "AS555 EXPORT PASS" "$log"
out="$out/result"
envdir="$PWD/.venv/seg-cpu"
blender=/home/alex/Applications/blender-5.3.0-linux-x64
box=(timeout 120 bwrap --die-with-parent --new-session --unshare-net --unshare-ipc --unshare-pid
 --ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/lib64 /lib64 --symlink usr/bin /bin
 --proc /proc --dev /dev --size 1073741824 --tmpfs /tmp --chdir /tmp --clearenv
 --setenv HOME /tmp --setenv PATH /usr/bin:/bin --setenv CUDA_VISIBLE_DEVICES ''
 --setenv OMP_NUM_THREADS 2 --setenv OPENBLAS_NUM_THREADS 2)
"${box[@]}" --bind "$out" /out --ro-bind "$envdir" "$envdir" --ro-bind "$PWD/pipeline/label_surface.py" /code/label_surface.py \
  --ro-bind "$PWD/runs/labels.7gI2QZZj/labels.npy" /labels.npy --ro-bind "$PWD/evidence/AS-478-source.json" /source.json \
  --ro-bind "$PWD/checks/native_reference.py" /ref.py -- "$envdir/bin/python" -I -B /ref.py
for job in build reopen; do
    args=()
    mount=(--bind "$out" /out)
    if [[ $job == reopen ]]; then
        args=(/out/Calibration.blend)
        mkdir "$out/verification"
        mount=(--ro-bind "$out" /out --bind "$out/verification" /verification)
    fi
    "${box[@]}" "${mount[@]}" --ro-bind "$blender" /blender --ro-bind /etc/fonts /etc/fonts \
      --ro-bind "$PWD/checks/native_scene.py" /scene.py -- /blender/blender -b --factory-startup \
      --disable-autoexec --offline-mode -t 2 "${args[@]}" --python-exit-code 1 --python /scene.py -- "$job" \
      >"$out/$job.log" 2>&1 || { tail -12 "$out/$job.log"; exit 1; }
done
cmp "$out/build.json" "$out/verification/reopen.json"
echo 'PASS | Reopened all three synthetic label meshes'
"${box[@]}" --ro-bind "$out" /out --bind "$out/verification" /verification \
  --ro-bind "$blender" /blender --ro-bind /etc/fonts /etc/fonts \
  --ro-bind "$PWD/checks/native_preview.py" /preview.py -- /blender/blender -b --factory-startup \
  --disable-autoexec --offline-mode -t 2 /out/Calibration.blend --python-exit-code 1 --python /preview.py \
  >"$out/preview.log" 2>&1 || { tail -15 "$out/preview.log"; exit 1; }
grep -F 'PASS | Framed preview' "$out/preview.log"
