# Isolated tool setup | Metadata environment verified

Drafted by Claude Code on 13 December 2026 for Codex review. Storage approved on 14 December. [AS-125](../evidence/AS-125.md) staged the IDC index and pydicom wheels. Recheck their hashes before reuse. AS-126 installed the local metadata readers. AS-231 added NumPy for local decoding and three-plane display. The segmentation and viewer steps still need technical review. Facts cite TotalSegmentator v2.18.0 source as read on 13 December 2026.

## Order of work

1. **Metadata readers installed** · Python 3.12 with pydicom 3.0.2, DuckDB 2.0.1 and NumPy 2.2.6. See [AS-126](../evidence/AS-126.md) and the offline rebuild instructions below.
2. **Segmentation venv** · `.venv/seg`. Use the [CPU candidates](cpu-candidates.lock) and [exact source list](../evidence/AS-276.json) for bounded staging. Verify all wheels before installation. The original estimates were about 2.6 GiB for CPU or 5.2 GiB for GPU. Verify sizes before transfer. Use only the verified local wheel set with `--no-index --only-binary=:all: --require-hashes`. Install no source distributions without review, because building them runs their code.
3. **3D Slicer 5.12.4** · Download the Linux archive (498,717,156 bytes) and check the published SHA-512 before extracting into its own application directory beside Blender. Confirm from Slicer's documentation how to keep its settings and database private before first launch. That option is not verified here.

Use the [AS-276 cumulative charge](../evidence/AS-276.md) of 143,095,076 bytes, including the AS-236 baseline. Reuse the verified wheel and metadata in private/as237. Add later setup metadata, downloads and failed attempts to the byte log before estimating new work. Count identical, consistently declared software content once per planned fetch and enforce one fetch per digest. tools/transfer_guard.py holds scan limits only. Keep software counts separately.

## TotalSegmentator, private and offline

- `TOTALSEG_HOME_DIR=<project>/private/totalseg` and `TOTALSEG_WEIGHTS_PATH=<project>/private/totalseg/weights` on every call. The defaults otherwise go to `~/.totalsegmentator`. (config.py `get_totalseg_dir`, `get_weights_dir`)
- **Before first use**, create `private/totalseg/config.json` with `"send_usage_stats": false`. `setup_totalseg` keeps an existing file and creates one with stats **on** only when none exists. When on, each prediction posts the task, options, platform, Python version, a random ID and the counter to stats.totalsegmentator.com. (config.py `setup_totalseg`, `send_usage_stats`)
- **Weights** · Download the five zips (291–295) and crop model 298 from the v2.0.0-weights GitHub release yourselves. Record each sha256, because the release publishes none, then unzip into the weights path. The built-in downloader runs only when a weights folder is missing, and it deletes the zip after extracting, so letting it fetch would leave nothing to hash. (libs.py `download_pretrained_weights`, `download_url_and_unpack`)
- Use only the open `total` task. Commercial tasks call a licence server. Keep `body_seg` off, which is the default, so model 300 is not fetched.
- **Offline check** · After weights are in place, run one synthetic or A/B case with networking unavailable to the process, if an unprivileged method works on this workstation. Otherwise watch for outbound connections during the run. Record which method was used.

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
