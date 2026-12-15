#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
python3 tools/storage.py --extra-bytes 2147483648 >/dev/null
out=$(mktemp -d "$PWD/runs/labels.XXXXXXXX")
echo "$out"
envdir="$PWD/.venv/seg-cpu"
blender=/home/alex/Applications/blender-5.3.0-linux-x64
box=(timeout 120 bwrap --die-with-parent --new-session --unshare-net --unshare-ipc --unshare-pid
 --ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/lib64 /lib64 --symlink usr/bin /bin
 --proc /proc --dev /dev --size 1073741824 --tmpfs /tmp --chdir /tmp --clearenv
 --setenv HOME /tmp --setenv PATH /usr/bin:/bin --setenv CUDA_VISIBLE_DEVICES ''
 --setenv OMP_NUM_THREADS 2 --setenv OPENBLAS_NUM_THREADS 2)
"${box[@]}" --bind "$out" /out --ro-bind "$envdir" "$envdir" --ro-bind "$PWD/pipeline/label_surface.py" /code/label_surface.py \
 --ro-bind "$PWD/checks/label_fixture.py" /fixture.py -- "$envdir/bin/python" -I -B /fixture.py
for job in build reopen; do
    args=()
    mount=(--bind "$out" /out)
    if [[ $job == reopen ]]; then
        args=(/out/Calibration.blend)
        mkdir "$out/verification"
        mount=(--ro-bind "$out" /out --bind "$out/verification" /verification)
    fi
    "${box[@]}" "${mount[@]}" --ro-bind "$blender" /blender --ro-bind /etc/fonts /etc/fonts \
      --ro-bind "$PWD/checks/label_scene.py" /scene.py -- /blender/blender -b --factory-startup \
      --disable-autoexec --offline-mode -t 2 "${args[@]}" --python-exit-code 1 --python /scene.py -- "$job" \
      >"$out/$job.log" 2>&1 || { tail -12 "$out/$job.log"; exit 1; }
done
cmp "$out/build.json" "$out/verification/reopen.json"
echo 'PASS | Reopened all three synthetic label meshes'
