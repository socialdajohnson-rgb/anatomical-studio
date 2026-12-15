#!/usr/bin/env bash
set -euo pipefail
umask 077
ulimit -c 0
cd "$(dirname "$0")/.."
python3 tools/storage.py --extra-bytes 2147483648 >/dev/null
out=$(mktemp -d "$PWD/runs/slicer.XXXXXXXX")
echo "$out"
app="$PWD/private/as554/Slicer-5.12.4-linux-amd64"
sha512sum --quiet -c evidence/AS-554.sha512
sha256sum --quiet -c evidence/AS-554-deps.sha256
python3 -I checks/slicer_tree.py | cmp - evidence/AS-554-tree.txt
test -x "$app/Slicer"
mkdir "$out/inputs"
python3 -I - "$out/inputs" <<'PY'
import sys,hashlib,json
from pathlib import Path
for record,folder,items in [
    ('AS-478-source','labels.7gI2QZZj',['labels.npy']),
    ('AS-552','editable.0NOFkmM9',['Calibration.seg.nrrd','Edited.seg.nrrd','Overlap.seg.nrrd'])]:
    meta=json.loads(Path('evidence',record+'.json').read_bytes())
    for item in items:
        data=Path('runs',folder,item).read_bytes()
        assert hashlib.sha256(data).hexdigest()==(meta['mask'] if item=='labels.npy' else meta['files'][item]['sha256'])
        Path(sys.argv[1],item).write_bytes(data)
PY
mkdir "$out/result"
for mode in INPUT REOPEN; do
    log="$out/$mode.log"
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
      --ro-bind "$app" /app --ro-bind "$PWD/checks/slicer_masks.py" /check.py \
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
    grep -F "AS554 $mode PASS" "$log"
done
test -s "$out/result/report.json"
