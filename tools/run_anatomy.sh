#!/usr/bin/env bash
# Full-anatomy scene for one case: every segmented structure as its own object, the body
# outline, and three sliding section planes showing the CT inside.
# Usage: bash tools/run_anatomy.sh CASE    (S1 synthetic; A1 and the fetch_series.py cases public)
#        FROM_RUN=runs/anatomy.CASE.xxxx bash tools/run_anatomy.sh CASE   (reuse import + segmentation)
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
case_id=${1:?usage: run_anatomy.sh CASE}
case "$case_id" in
    S1) engine=truth ;;
    A1|B1|T1|H1|R1|P1|P2|L1|U1) engine=totalseg ;;   # all but A1: unscored development runs (fetch_series.py)
    *) echo "case $case_id is not enabled" >&2; exit 2 ;;
esac
python3 tools/storage.py --extra-bytes 17179869184 >/dev/null
out=$(mktemp -d "$PWD/runs/anatomy.$case_id.XXXXXX")
echo "$out"
envdir="$PWD/.venv/seg-cpu"
blender=/home/alex/Applications/blender-5.3.0-linux-x64
box=(timeout 3600 nice -n 10 bwrap --die-with-parent --new-session --unshare-net --unshare-ipc --unshare-pid
 --ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/lib64 /lib64 --symlink usr/bin /bin
 --proc /proc --dev /dev --size 8589934592 --tmpfs /tmp --chdir /tmp --clearenv
 --setenv HOME /tmp --setenv PATH /usr/bin:/bin --setenv CUDA_VISIBLE_DEVICES ''
 --setenv OMP_NUM_THREADS 8 --setenv OPENBLAS_NUM_THREADS 8 --setenv MKL_NUM_THREADS 8
 --ro-bind "$PWD" "$PWD" --bind "$out" "$out")
seg=()
if [[ $engine == totalseg ]]; then
    sha256sum --quiet -c evidence/AS-327-models.sha256
    seg=(--setenv TOTALSEG_HOME_DIR /tmp/seg --setenv TOTALSEG_WEIGHTS_PATH /weights
         --setenv TORCH_FORCE_WEIGHTS_ONLY_LOAD 1 --ro-bind "$PWD/private/totalseg/weights" /weights)
fi
printf '{"case": "%s", "engine": "%s", "commit": "%s", "uncommitted_files": %s, "started": "%s"}\n' \
    "$case_id" "$engine" "$(git rev-parse HEAD)" "$(git status --porcelain | wc -l)" "$(date -Is)" > "$out/run.json"
step() {
    local t0=$SECONDS
    if ! "$@" >>"$out/stages.log" 2>&1; then
        echo "FAIL | $case_id | stage $name | see $out/stages.log" >&2
        tail -4 "$out/stages.log" >&2
        exit 1
    fi
    echo "  $name $((SECONDS - t0))s"
}
py=("$envdir/bin/python" -I -B)
if [[ $case_id == S1 ]]; then
    name=source; step "${box[@]}" -- "${py[@]}" "$PWD/tools/case_run.py" source "$out"
fi
if [[ -n ${FROM_RUN:-} ]]; then
    # Rebuild surfaces, viewer and scene from an earlier run's import and segmentation.
    [[ -f $FROM_RUN/02-segment/labels.json && $(basename "$FROM_RUN") == anatomy.$case_id.* ]] \
        || { echo "FROM_RUN must be a finished anatomy.$case_id run" >&2; exit 2; }
    cp -a "$FROM_RUN/01-import" "$FROM_RUN/02-segment" "$out/"
    echo "  reused import and segmentation from $(basename "$FROM_RUN")"
else
    name=import; step "${box[@]}" -- "$PWD/.venv/meta/bin/python" -I -B "$PWD/tools/case_run.py" import "$out"
    name=segment; step "${box[@]}" "${seg[@]}" -- "${py[@]}" "$PWD/tools/anatomy_run.py" segment "$out" "$engine"
fi
for name in meshes interior atlas; do
    step "${box[@]}" -- "${py[@]}" "$PWD/tools/anatomy_run.py" "$name" "$out"
done
name=dashboard; step "${box[@]}" -- "${py[@]}" "$PWD/tools/anatomy_web.py" "$out"
bl=("${box[@]}" --ro-bind "$blender" /blender --ro-bind /etc/fonts /etc/fonts -- /blender/blender -b
    --factory-startup --disable-autoexec --offline-mode -t 8)
name=build; step "${bl[@]}" --python-exit-code 1 --python "$PWD/tools/anatomy_scene.py" -- build "$out"
for name in verify render; do
    step "${bl[@]}" "$out/06-scene/Anatomy-$case_id.blend" --python-exit-code 1 --python "$PWD/tools/anatomy_scene.py" -- "$name" "$out"
done
echo "DONE | $case_id | $out/06-scene/Anatomy-$case_id.blend | $out/07-dashboard/Anatomy-$case_id.html"
