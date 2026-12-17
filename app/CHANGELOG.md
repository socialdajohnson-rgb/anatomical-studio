# Changelog

## 0.9.1

- Clarify which release ZIP to download and how to open the Mac launcher.
- Add `./Start.command setup` for Terminal installation and show clearer setup errors.
- Retry interrupted downloads and reuse verified packages and model archives on retry.
- Correct the macOS sandbox so scan workers can write only to their workspace, apart from `/dev/null`.
- Allow Apple silicon users to opt in to Metal segmentation. CPU remains the default.

## 0.9.0 (16 December 2026)

First combined release.

- One command for any CT folder: `studio.sh list | build | demo | rebuild | doctor`.
- macOS (Apple silicon, preview): double-click `Start.command`; step-by-step guide in
  `INSTALL-MAC.md`. Results go to `~/Anatomical Studio`, outside iCloud-synced Documents.
- Any body region: 117 TotalSegmentator structures, plus unlabelled bone and a skin outline that
  keeps separate limbs and drops the scanner table.
- Offline 3D viewer (single HTML file) with body-system and per-structure visibility and opacity,
  three section planes showing the CT, tissue readout, Whole view and Reset.
- Editable Blender scene (optional): named objects in true position and scale, raw reference
  surfaces, sliding CT section planes, studio lighting, reopen check, optional preview renders.
- Thin-slice and thick-slice scans: shape-based interpolation removes terracing on 5 mm stacks.
- Privacy: every scan stage runs without network access and writes only to a private workspace;
  results carry no header identifiers; no telemetry.
- Setup with pinned hashes for every package and model file; offline install supported (Linux).
- macOS launcher and dialogs included as an untested preview.
