# Isolated tool setup | Technical review pending

Drafted by Claude Code on 13 December 2026 for Codex review. Storage approved on 14 December. [AS-125](../evidence/AS-125.md) staged the IDC index and pydicom wheels. Recheck their hashes before reuse. No install has run. Review dependencies, isolation and task scope before execution. Facts cite TotalSegmentator v2.18.0 source as read on 13 December 2026.

## Order of work

1. **Header venv first** · `.venv/meta`, Python 3.12, pydicom 3.0.2 only (2.3 MiB). It is enough to feed the AS-011 header gates (tools/series_gate.py) on A and B: age, spacing, gaps and position order. Pin with `--require-hashes`.
2. **Segmentation venv** · `.venv/seg`. Choose the CPU route (about 2.6 GiB) or the GPU route (about 5.2 GiB) first. Resolve once, save the full requirements with hashes, then install only with `--require-hashes`. Install no source distributions without review, because building them runs their code.
3. **3D Slicer 5.12.4** · Download the Linux archive (498,717,156 bytes) and check the published SHA-512 before extracting into its own application directory beside Blender. Confirm from Slicer's documentation how to keep its settings and database private before first launch. That option is not verified here.

Meter every download against the software allowance and keep a byte log. tools/transfer_guard.py holds scan limits only. Keep software counts separately.

## TotalSegmentator, private and offline

- `TOTALSEG_HOME_DIR=<project>/private/totalseg` and `TOTALSEG_WEIGHTS_PATH=<project>/private/totalseg/weights` on every call. The defaults otherwise go to `~/.totalsegmentator`. (config.py `get_totalseg_dir`, `get_weights_dir`)
- **Before first use**, create `private/totalseg/config.json` with `"send_usage_stats": false`. `setup_totalseg` keeps an existing file and creates one with stats **on** only when none exists. When on, each prediction posts the task, options, platform, Python version, a random ID and the counter to stats.totalsegmentator.com. (config.py `setup_totalseg`, `send_usage_stats`)
- **Weights** · Download the five zips (291–295) and crop model 298 from the v2.0.0-weights GitHub release yourselves. Record each sha256, because the release publishes none, then unzip into the weights path. The built-in downloader runs only when a weights folder is missing, and it deletes the zip after extracting, so letting it fetch would leave nothing to hash. (libs.py `download_pretrained_weights`, `download_url_and_unpack`)
- Use only the open `total` task. Commercial tasks call a licence server. Keep `body_seg` off, which is the default, so model 300 is not fetched.
- **Offline check** · After weights are in place, run one synthetic or A/B case with networking unavailable to the process, if an unprivileged method works on this workstation. Otherwise watch for outbound connections during the run. Record which method was used.

## Exit criteria for setup

Versions, the hashed requirements file, weight and archive digests, total downloaded bytes against the allowance, an offline synthetic run, peak RAM, VRAM and disk, and the confirmation that stats are disabled. Keep `bash tools/verify.sh` passing. No services and no system changes.
