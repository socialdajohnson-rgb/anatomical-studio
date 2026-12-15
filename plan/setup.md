# Isolated tool setup | Offline CPU model checks

Drafted by Claude Code on 13 December 2026 for Codex review. Storage approved on 14 December. [AS-125](../evidence/AS-125.md) staged the IDC index and pydicom wheels. Recheck their hashes before reuse. AS-126 installed the local metadata readers. AS-231 added NumPy for local decoding and three-plane display. AS-326 installed and tested the CPU environment in isolation. AS-327 staged the six model archives and corrected the CPU vision package. Facts cite TotalSegmentator v2.18.0 source as read on 13 December 2026.

## Order of work

1. **Metadata readers installed** · Python 3.12 with pydicom 3.0.2, DuckDB 2.0.1 and NumPy 2.2.6. See [AS-126](../evidence/AS-126.md) and the offline rebuild instructions below.
2. **CPU environment installed** · [AS-326](../evidence/AS-326.md) verified all 114 pinned wheels and tested imports in .venv/seg. Use .venv/seg-cpu and plan/seg-cpu.lock for inference after the [AS-327](../evidence/AS-327.md) correction. Use `bash checks/seg_cpu.sh` for network-isolated checks. Keep reporting disabled in every sandbox.
3. **3D Slicer 5.12.4 installed** · [AS-554](../evidence/AS-554.md) verified the official Linux archive and tested native synthetic segmentation edits and reopening. Use `bash checks/slicer_masks.sh` for the isolated test. Keep this project-local app and its helpers inside the sandbox. Interactive use and DICOM ingestion are untested.

Use the [AS-554 conservative cumulative charge](../evidence/AS-554.md) of 3,073,925,545 bytes, including the AS-236 baseline. Reuse the verified wheel and metadata in private/as237. Add later setup metadata, downloads and failed attempts to the byte log before estimating new work. Count identical, consistently declared software content once per planned fetch and enforce one fetch per digest. tools/transfer_guard.py holds scan limits only. Keep software counts separately.

## TotalSegmentator, private and offline

- `TOTALSEG_HOME_DIR=<project>/private/totalseg` and `TOTALSEG_WEIGHTS_PATH=<project>/private/totalseg/weights` on every call. The defaults otherwise go to `~/.totalsegmentator`. (config.py `get_totalseg_dir`, `get_weights_dir`)
- **Before first use**, create `private/totalseg/config.json` with `"send_usage_stats": false`. `setup_totalseg` keeps an existing file and creates one with stats **on** only when none exists. When on, each prediction posts the task, options, platform, Python version, a random ID and the counter to stats.totalsegmentator.com. (config.py `setup_totalseg`, `send_usage_stats`)
- **Weights staged** · Verify with `sha256sum -c evidence/AS-327-models.sha256`. Only to rebuild missing private/totalseg from the local archives, preflight 2 GiB extra space and run `python3 -I checks/stage_weights.py` then verify again. Keep archive pins and never download automatically. The synthetic sandbox mounts just the weights read-only at /weights and creates a fresh offline config in /tmp/seg.
- Use only the open `total` task. Commercial tasks call a licence server. Keep `body_seg` off, which is the default, so model 300 is not fetched.
- **Offline check** · Run `bash checks/seg_cpu.sh` then `bash checks/seg_synthetic.sh`. Keep forced weights-only loading and network isolation on subsequent runs. No public case in either test.

## Exit criteria for setup

Versions, the hashed requirements file, weight and archive digests, total downloaded bytes against the allowance, an offline synthetic run, peak RAM, VRAM and disk, and the confirmation that stats are disabled. Keep `bash tools/verify.sh` passing. No services and no system changes.

## Metadata reader rebuild

Only when rebuilding a missing private environment from the existing checked assets, run the following in the project root. Keep the fixed index file in private/as126. It is the idc_index_data/idc_index.parquet member of the verified AS-125 wheel.

```bash
set -eu
umask 077
sha256sum -c evidence/AS-125.sha256
sha256sum -c evidence/AS-126.sha256
sha256sum -c evidence/AS-231.sha256
python3 tools/storage.py --extra-bytes 1073741824
test ! -e .venv/meta
python3 -m venv --without-pip .venv/meta
PIP_CONFIG_FILE=/dev/null TMPDIR="$PWD/private/as126" python3 -I -m pip --isolated --disable-pip-version-check --no-cache-dir --python .venv/meta install --no-index --no-deps --only-binary=:all: --require-hashes --find-links private/as125 --find-links private/as126 --find-links private/as231 -r plan/readers.lock
.venv/meta/bin/python -I checks/public_readers.py
```
