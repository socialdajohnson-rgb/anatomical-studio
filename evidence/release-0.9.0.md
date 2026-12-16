# Release 0.9.0: merged app, public-scan QA

16 December 2026. Branch `release/merge-codex`, app in `app/`, zip in Git-ignored `dist/`.

## What was built

The Claude Code pipeline and Codex's Mac preview were merged into one app (`app/`): one command
(`studio.sh list | build | demo | rebuild | doctor`), each scan stage in a network-isolated
sandbox, an offline viewer and an editable Blender scene. Review of the Codex package, and what
was adopted or changed: `app/docs/ENGINEERING.md`.

## Test: nine public CT series and the fabricated demo, through the merged app

Each series was exported from its verified private copy to a plain DICOM folder (Git-ignored
`private/studio-test/dicom`) and built with `studio.py build FOLDER --render --keep-work`, the same
route a user takes. Segmentation ran three at a time, 5 CPU threads each. After the code fixes
below, every case was rebuilt from its kept workspace (`studio.py rebuild`) and reviewed.

| Case | Region (as found) | Slices | Model time | Structures | Failed surfaces | Viewer | Blender reopen |
|---|---|---|---|---|---|---|---|
| A1 | Abdomen (contrast) | 251 | 14 min | 60 | 0 | 19 MB | ok |
| B1 | Abdomen | 247 | 9 min | 63 | 0 | 24 MB | ok |
| T1 | Chest | 214 | 8 min | 77 | 0 | 23 MB | ok |
| H1 | Chest (series filed under HEAD; not a head CT) | 118 | 4 min | 89 | 0 | 20 MB | ok |
| R1 | Chest, abdomen, pelvis, arms raised (female) | 205 | 42 min | 115 | 0 | 24 MB | ok |
| P1 | Abdomen and male pelvis | 229 | 13 min | 74 | 0 | 31 MB | ok |
| P2 | Abdomen and female pelvis, 5 mm slices | 84 | 14 min | 73 | 0 | 17 MB | ok |
| L1 | Legs and feet | 267 | 42 min | 7 + unlabelled bone | 0 | 11 MB | ok |
| U1 | Arms raised, head | 179 | 28 min | 23 | 0 | 9 MB | ok |
| Demo | Fabricated shapes, real model | 90 | 6 min | 6 | 0 | <1 MB | ok |

Blender reopen check: largest vertex displacement 0.00007 mm. Viewer check (headless Chrome,
no network): every case ready, system and structure toggles and opacity correct, no GL or page
errors. All nine series were accepted by the intake (Codex's original intake would have held all
nine for missing age or burned-in-text declarations).

## Visual QA and repairs

Claude reviewed Blender renders (assembled, three cuts, interior) and viewer screenshots (open,
front, axial cut, sagittal cut) for every case, with these pass criteria: anatomy plausible for
the region, orientation correct, no rendering artifacts, no non-anatomical objects, smooth
surfaces, sections aligned with the surfaces.

| Finding | Case | Fix |
|---|---|---|
| Model segmentation failed in the sandbox: Unix socket path too long | all | short temp alias per stage |
| Unlabelled bone failed: non-manifold piece | U1 | edge-touching voxels filled (2x2x2 closing), retry, drop and flag if still bad |
| Positioning cushion included in the skin outline | U1 | extra parts must contain model-labelled tissue; main part chosen the same way |
| Couch shell joined to the legs and filled into a slab; device parts shown as bone | L1 | in-plane 4 mm opening before choosing parts, regrow 8 mm inside the raw outline |
| Orientation labels stacked mid-screen when looking along an axis | U1 | labels along the view axis hidden |
| Credit line said "Head CT" for a chest series | H1 | credit corrected; head anatomy is covered by U1 (skull, brain) |
| "no Blender scene" printed although the scene was built | release test | message fixed, test added |

Accepted with notes: thick-slice terracing remains faintly visible on skin outlines (U1, P2);
hand bones fragment at 3 mm slices (U1); dense material at one elbow (likely contrast) appears
as unlabelled dense tissue (U1); small dense flecks near one shoulder (T1).

## Release checks

- 30 unit and end-to-end tests pass (`app/tests`, fabricated data only).
- Fresh offline install from the release zip inside a network namespace: 38 s, `doctor` all ok.
- From the extracted release: demo with Blender scene, and a full model build of P2 (9 min).
- Zip contents: code, locks, docs, tests, fabricated sample viewer. No scan data, models, paths
  or identifiers; canary strings only in the fixture and tests that define them.
- Tampering with any file stops the launcher (SHA256SUMS).

## Not tested

- macOS launcher, dialogs and sandbox profile: no Mac available.
- Online setup (downloads): same pinned hashes as the tested offline install, not run.
- Blender versions other than 5.3.

Public outputs and kept workspaces stay in Git-ignored `private/studio-test/`; they are not shared.
