# Anatomical Studio

Turn a CT scan into an interactive 3D model you can explore on your own computer: an offline
browser viewer and an editable Blender scene, built locally with no network access while your
scan is processed.

> **Not a medical device.** The shapes are automatic estimates made by a segmentation model. They
> can miss or mislabel structures. Never use them for diagnosis or any medical decision.

## Use it

The app lives in **[`app/`](app/)**.

- **Linux:** [app/README.md](app/README.md) (setup, commands, supported scans, troubleshooting)
- **macOS (Apple silicon, preview):** [app/INSTALL-MAC.md](app/INSTALL-MAC.md)

```bash
cd app
./studio.sh setup          # once: pinned, hash-checked packages and models
./studio.sh demo           # fabricated test scan, checks everything works
./studio.sh build ~/CT/disc --series 3 --name Chest
```

Each build gives `<name> viewer.html` (open in a browser), `<name>.blend` (open in Blender, if
installed) and `report.json`. A sample viewer with fabricated shapes is in the release zip under
`examples/`.

## What it does

1. Reads one CT series from a folder of DICOM files and checks its geometry.
2. Segments up to 117 structures with [TotalSegmentator](https://github.com/wasserth/TotalSegmentator)
   on the CPU, plus a skin outline and unlabelled bone.
3. Builds smooth surfaces in true patient position and scale, intensity layers and CT section planes.
4. Writes a single-file offline viewer and a Blender scene, then reopens the scene to verify it.

Every stage that touches the scan runs in a sandbox without network access (bubblewrap on Linux,
`sandbox-exec` on macOS) and refuses to run if it can still reach a network. No names, IDs or dates
from the scan are copied to the outputs. Tested on nine public CT scans covering chest, breast,
abdomen, both pelvises, arms with head, and legs: see [evidence/release-0.9.0.md](evidence/release-0.9.0.md)
and [app/docs/ENGINEERING.md](app/docs/ENGINEERING.md).

## Repository layout

| Path | Contents |
|---|---|
| `app/` | The application: code, installer, locks, tests, docs |
| `evidence/` | Test and review records for each piece of work |
| `plan/` | Plan, decisions and case-selection rules |
| `tasks/`, `checks/`, `tools/`, `pipeline/` | Development history: work orders, checks and earlier pipeline tools |
| `agents/`, `skills/`, `ops/` | The AI-agent workflow used to build it (Codex, Claude Code) |

This project was planned, built and tested by AI coding agents (OpenAI Codex and Anthropic Claude
Code) under the direction of the project owner. The commit history records that process.
[START_HERE.md](START_HERE.md) is the working status page.

No scan data, model weights or scan-derived files are stored in this repository.

## Licence and credits

Apache License 2.0: see [LICENSE](LICENSE). Third-party software keeps its own licence: see
[app/NOTICE.md](app/NOTICE.md). Segmentation by TotalSegmentator (Apache-2.0; Wasserthal et al.,
*Radiology: Artificial Intelligence* 2023). Public test scans came from
[The Cancer Imaging Archive](https://www.cancerimagingarchive.net) (CC BY 3.0 / 4.0); citations are
in `tools/anatomy_palette.py`. Blender is a separate program under the GPL.
