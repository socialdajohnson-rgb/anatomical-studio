#!/usr/bin/env bash
# One command per case: DICOM series -> scan -> labels -> Slicer masks -> raw meshes ->
# editable Blender scene with overlays -> reopen verification -> preview renders.
# Usage: bash tools/run_case.sh CASE [ENGINE [partial]]     e.g. bash tools/run_case.sh S1
# 'partial' (development only) builds the scene from the structures found, records the
# missing ones, and still ends INCOMPLETE with exit status 3.
# Every run gets a fresh runs/case.CASE.XXXXXX folder and fresh, network-isolated processes.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
case_id=${1:?usage: run_case.sh CASE [ENGINE]}
case "$case_id" in
    S1) engine=${2:-truth} ;;  # synthetic; 'truth' stands in for model output
    A1) engine=${2:-totalseg} ;;  # public, local verified copy; development runs are unscored
    *) echo "case $case_id is not enabled" >&2; exit 2 ;;
esac
python3 tools/storage.py --extra-bytes 8589934592 >/dev/null
out=$(mktemp -d "$PWD/runs/case.$case_id.XXXXXX")
echo "$out"
envdir="$PWD/.venv/seg-cpu"
blender=/home/alex/Applications/blender-5.3.0-linux-x64
box=(timeout 900 nice -n 10 bwrap --die-with-parent --new-session --unshare-net --unshare-ipc --unshare-pid
 --ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/lib64 /lib64 --symlink usr/bin /bin
 --proc /proc --dev /dev --size 8589934592 --tmpfs /tmp --chdir /tmp --clearenv
 --setenv HOME /tmp --setenv PATH /usr/bin:/bin --setenv CUDA_VISIBLE_DEVICES ''
 --setenv OMP_NUM_THREADS 4 --setenv OPENBLAS_NUM_THREADS 4 --setenv MKL_NUM_THREADS 4
 --ro-bind "$PWD" "$PWD" --bind "$out" "$out")
seg=()
if [[ $engine == totalseg ]]; then
    sha256sum --quiet -c evidence/AS-327-models.sha256
    seg=(--setenv TOTALSEG_HOME_DIR /tmp/seg --setenv TOTALSEG_WEIGHTS_PATH /weights
         --setenv TORCH_FORCE_WEIGHTS_ONLY_LOAD 1 --ro-bind "$PWD/private/totalseg/weights" /weights)
fi
{
    printf '{"case": "%s", "engine": "%s", "commit": "%s", "uncommitted_files": %s, "blender": "%s",\n' \
        "$case_id" "$engine" "$(git rev-parse HEAD)" "$(git status --porcelain | wc -l)" \
        "$("$blender/blender" -v 2>/dev/null | head -1)"
    printf ' "python": "%s", "started": "%s"}\n' "$("$envdir/bin/python" -V)" "$(date -Is)"
} > "$out/run.json"
step() {  # step NAME CMD...
    local t0=$SECONDS
    if ! "$@" >>"$out/stages.log" 2>&1; then
        echo "FAIL | $case_id | stage $name | see $out/stages.log" >&2
        tail -6 "$out/stages.log" >&2
        exit 1
    fi
    echo "  $name $((SECONDS - t0))s"
}
py=("$envdir/bin/python" -I -B "$PWD/tools/case_run.py")
stages=(source import segment masks meshes overlays)
[[ $case_id == A1 ]] && stages=("${stages[@]:1}")  # A1 is read from its verified local copy
for name in "${stages[@]}"; do
    extra=(); args=()
    [[ $name == segment ]] && { extra=("${seg[@]}"); args=("$engine" ${3:+"$3"}); }
    run=("${py[@]}")
    # DICOM reading uses the verified metadata env (pydicom, DuckDB index), as AS-126 set up.
    [[ $name == import ]] && run=("$PWD/.venv/meta/bin/python" -I -B "$PWD/tools/case_run.py")
    step "${box[@]}" "${extra[@]}" -- "${run[@]}" "$name" "$out" "${args[@]}"
done
bl=("${box[@]}" --ro-bind "$blender" /blender --ro-bind /etc/fonts /etc/fonts -- /blender/blender -b
    --factory-startup --disable-autoexec --offline-mode -t 4)
name=build;  step "${bl[@]}" --python-exit-code 1 --python "$PWD/tools/case_scene.py" -- build "$out"
for name in verify render; do
    step "${bl[@]}" "$out/06-scene/Case-$case_id.blend" --python-exit-code 1 --python "$PWD/tools/case_scene.py" -- "$name" "$out"
done
missing=$(python3 -c "import json,sys; print(', '.join(json.load(open(sys.argv[1]))['missing']))" "$out/02-segment/segment.json")
if [[ -n $missing ]]; then
    echo "INCOMPLETE | $case_id | not found by segmentation: $missing | scene built for inspection only | $out/06-scene"
    exit 3
fi
echo "PASS | $case_id | editable scene built, reopened, verified and rendered | $out/06-scene"
