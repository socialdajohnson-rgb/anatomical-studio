# Anatomical Studio

Turn a CT scan into an interactive 3D model you can explore on your own computer.

From one CT series (a folder of DICOM files, for example copied from a hospital CD) Anatomical
Studio builds:

- **An offline 3D viewer**: one HTML file that opens in Chrome, Edge, Firefox or Safari. Each
  segmented structure (organs, bones, vessels, muscles) can be shown, hidden or made see-through,
  by body system or one at a time. Three section planes cut through the model and show the CT
  itself on the cut face. Click a structure to name it, or a cut face to read its tissue.
- **An editable Blender scene** (optional, needs [Blender](https://www.blender.org) 4.2 or newer;
  tested with 5.3): every structure as its own named, selectable object in true patient position
  and scale (1 Blender unit = 1 m; X = patient right, Y = anterior, Z = superior), the raw voxel
  surfaces kept as hidden reference copies, three sliding section planes showing the CT, studio
  lights and cameras. Use it for renders, animation, 3D printing preparation or teaching.
- **A report** (`report.json`): what was built, what failed, timings. It holds no names, IDs or dates
  from the scan.

Anything in the body can be modelled. The segmentation model
([TotalSegmentator](https://github.com/wasserth/TotalSegmentator) v2, 117 structures) covers the
head, neck, chest, abdomen, pelvis and limbs. Bone and dense tissue it has no name for are kept as
one extra "unlabelled bone" object, and the skin outline is built for every scan.

> **Not a medical device.** The shapes are automatic estimates. They can miss structures, mislabel
> them or include things that are not there. Never use them for diagnosis or any medical decision;
> ask your clinician about your scan.

## Privacy

- Everything runs on your computer. After setup, no stage can use the network: each stage that
  reads the scan runs in its own sandbox with networking removed (bubblewrap on Linux,
  `sandbox-exec` on macOS) and refuses to start if it can still see a network.
- Stages can write only inside a private temporary workspace, which is deleted after each build
  (unless you pass `--keep-work`). Your scan folder is only read.
- Results go to one private folder per build (readable only by you). **They contain your scan.**
  Keep them private, and remember that a browser may keep history of files you open.
- There is no telemetry, no account and no upload. The viewer page forbids all network requests
  (Content-Security-Policy `connect-src 'none'`).
- Names, IDs, dates and other header fields are never copied to the results. Faces are not
  removed: it is your own scan, for your own use.

This is a hobby project, designed for privacy but not an audited security system: read
[PRIVACY.md](PRIVACY.md) for what it does and doesn't protect.

New to all this? The plain-language guide, including how to let an AI assistant (Claude or
Codex) do the setup, is at
<https://github.com/socialdajohnson-rgb/anatomical-studio/blob/main/GETTING-STARTED.md>.

## Requirements

| | Linux (tested) | macOS (preview, see below) |
|---|---|---|
| System | x86_64, Ubuntu 24.04 or similar, bubblewrap (`bwrap`) | Apple silicon, macOS 14 or later |
| Python | 3.12 with venv (`sudo apt install python3.12 python3.12-venv bubblewrap`) | downloaded by setup |
| Memory | 16 GB minimum; 32 GB or more for long scans (legs, whole body) | same |
| Disk | about 8 GB for setup, 12 GB free while building | 25 GB |
| Time | 5 to 45 minutes per scan on the CPU (no GPU needed); long scans take longest | Varies with scan size and device |
| Blender | optional, 4.2 or newer (tested 5.3) | optional |

## Setup (once)

Linux:

```bash
./studio.sh setup
```

This downloads about 2.3 GB: 114 pinned Python packages from PyPI and the PyTorch CPU index, and
the six TotalSegmentator model archives from its GitHub release. Every file is checked against a
SHA-256 hash in `locks/` before use. Offline install from local copies:
`./studio.sh setup --wheels DIR --models-from WEIGHTS_DIR`.

macOS: see **[INSTALL-MAC.md](INSTALL-MAC.md)**. Download the named ZIP from **Assets** on the
[official Releases page](https://github.com/socialdajohnson-rgb/anatomical-studio/releases).
Double-click `Start.command` to set up in Finder, or run `./Start.command setup` in Terminal.

Check the result with `./studio.sh doctor` on Linux or `./Start.command doctor` on macOS.

## Use

On Linux:

```bash
./studio.sh demo                      # fabricated test scan, real model: checks everything works
./studio.sh list ~/CT/disc            # CT series in a folder (subfolders included)
./studio.sh build ~/CT/disc --series 3 --name Chest
```

On macOS, double-click `Start.command` for dialogs or use `./Start.command` in place of
`./studio.sh` in these commands. See the [Mac guide](INSTALL-MAC.md#for-terminal-users) for
the optional Metal GPU setting.

Results appear in `~/Documents/Anatomical Studio/<name>-<date>/` on Linux and in
`~/Anatomical Studio/<name>-<date>/` on macOS, away from iCloud-synced Documents (change with `--out`):

```
Chest viewer.html     open in your browser
Chest.blend           open in Blender (if Blender was found)
renders/              preview images (with --render)
report.json           what was built
```

Useful options: `--no-blender` (viewer only), `--blender PATH`, `--render` (preview images,
a few minutes), `--threads N`, `--keep-work` then `./studio.sh rebuild WORK_DIR` (rebuild surfaces
and scene without segmenting again).

### Viewer controls

Drag to rotate, right-drag or Shift-drag to pan, wheel to zoom. View buttons set standard
directions; **Whole view** removes all cuts; **Reset** restores everything. Under *Section planes*
choose which side of each plane to remove. Under the body systems, untick a box to hide a system,
or open it to set single structures. *Cross-section look* sets the CT window (Soft tissue, Lung,
Bone presets). **Save image** saves a PNG.

## Supported scans

- CT, uncompressed DICOM (Implicit or Explicit VR Little Endian), one image per file, 16-bit.
- A straight, evenly spaced stack of 3 to 2,000 axial slices with no gaps (oblique or tilted
  stacks are held). Thick slices (up to about 5 mm) are interpolated between slices.
- `list` explains every series it holds back: for example a scout image, a gap between slices,
  tilted slices or a compressed transfer syntax.
- Notes (not refusals): missing age, and missing or positive "burned-in annotation" flags. A
  recorded age under 18 is held unless you pass `--allow-minor`, because the model was trained
  on adult scans.
- Compressed DICOM (JPEG, JPEG 2000, RLE): convert to uncompressed first, for example with
  `gdcmconv --raw` or `dcmdjpeg`.

## Troubleshooting

| Message | What to do |
|---|---|
| `No network isolation is available` | Linux: `sudo apt install bubblewrap`. Some systems block unprivileged user namespaces; see your distribution's notes for bubblewrap. |
| `Several series can be built` | Run `list`, then add `--series N` (the series with the most slices and thin slices is usually best). |
| `held: …` | The series cannot be built as is; the reason names the problem. |
| `Stopped while segmenting` | Usually memory. Close other programs, or use `--threads 4`. Long scans (whole legs) need 32 GB. |
| `The Blender scene could not be finished` | The viewer is still complete. Check the Blender version (`doctor`). |
| Viewer page is blank | Use a current browser with WebGL 2 enabled (hardware acceleration on). |

## Platform status (0.9.1)

- **Linux x86_64**: 0.9.0 was tested end to end on nine public CT scans and fabricated data.
  Those tests used an offline setup with the same pinned download hashes.
- **macOS arm64**: the 0.9.1 installer and fabricated-scan demo were tested on an Apple M5 running
  macOS 27.2.1. Support remains a preview.

## Help, feedback and ideas

Input and collaboration are very welcome, from patients, carers, clinicians, artists and
developers alike: <https://github.com/socialdajohnson-rgb/anatomical-studio/issues>. GitHub is
public, so never post your scan, screenshots of it or health details.

## Credits and licences

See `NOTICE.md`. Anatomical Studio uses TotalSegmentator (Apache-2.0; Wasserthal et al.,
Radiology: AI 2023), PyTorch, nnU-Net, pydicom, NumPy, SciPy, scikit-image and nibabel, and
optionally Blender (GPL; run as a separate program).
