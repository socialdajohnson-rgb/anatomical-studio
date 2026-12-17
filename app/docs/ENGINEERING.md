# Engineering notes

## Pipeline

```
DICOM folder ──list──▶ series table ──import──▶ 01-import  scan.npy (HU, ZYX) + import.json (affine)
                                                  │
                                       segment ───▶ 02-segment model_labels.npy   TotalSegmentator 'total' (117 classes, CPU)
                                       refine ────▶ 02-segment labels.npy, body.npy, labels.json
                                                  │   body outline: in-plane 4 mm opening breaks off couch shells
                                                  │   and straps; parts kept only if they hold model-labelled tissue
                                                  │   (drops cushions, water bags); regrown 8 mm inside the raw outline
                                                  │   unlabelled bone: HU ≥ 250 inside the body, outside dilated labels, ≥ 1 ml
                                       meshes ────▶ 04-meshes  raw voxel surfaces + smooth surfaces per label
                                       interior ──▶ 04-meshes  intensity layers inside the body (by HU band)
                                       viewer ────▶ 07-dashboard  one self-contained HTML (WebGL 2)
                                       atlas ─────▶ 05-atlas   CT and label textures for Blender planes
                                       build/verify/render (Blender) ▶ 06-scene  .blend + reopen check + PNGs
```

`studio/studio.py` drives the stages. Each Python stage is `studio/worker.py JOB` in a fresh
process, wrapped by `boxed()`:

| Platform | Isolation | Writes allowed |
|---|---|---|
| Linux | `bwrap --unshare-net --unshare-ipc --unshare-pid`, root read-only | the build workspace only |
| macOS | `sandbox-exec` profile: deny networking except Unix sockets and deny file writes by default | workspace and `/dev/null` |
| Linux fallback | `unshare --user --net` | not confined (reported by `doctor`) |

The worker refuses to run if it can see any network interface but loopback (Linux) or can open a
loopback TCP connection (macOS). Errors cross the process boundary as an exception class name
only (or a fixed `Held` text), because messages can echo paths or header values. Full tracebacks
stay in the private workspace logs, which are deleted with the workspace.

Multiprocessing (nnU-Net) creates Unix sockets in `TMPDIR`; those paths must stay under 104–108
bytes, so each stage gets a short alias (`/tmp/as-XXXX/t`) that links into the workspace.

### Coordinates

Storage is ZYX; `import.json` holds `xyz_to_lps` and `xyz_to_ras` (4×4, mm). Meshes are written in
RAS mm and placed in Blender at ×0.001 (metres), X = patient right, Y = anterior, Z = superior.
RAS↔LPS conversion happens once (`FLIP`). The Blender `verify` stage reopens the saved file and
checks every vertex against the source meshes (max displacement is reported).

`refine` reads only the model labels, so `studio rebuild` reapplies outline and surface fixes
to a kept workspace without running the model again.

### Surfaces

- Masks are blurred 1.2 mm (Gaussian) then iso-surfaced at 0.5, then Taubin-smoothed.
- Thick slices (z spacing > 1.6 × in-plane): shape-based interpolation first (per-slice signed
  distance, linear in z, up to 6× upsampling), so 5 mm stacks do not show terraces.
- Raw voxel surfaces are kept as hidden reference objects in Blender. Each 6-connected piece must
  be a closed, consistently oriented surface; pieces whose voxels touch only along an edge are
  filled with a 2×2×2 closing and retried, and pieces that still fail are dropped and flagged.

### Viewer

One HTML file, no external requests (`default-src 'none'`, `connect-src 'none'`). Meshes, a
block-averaged CT volume (≤ 256 px in plane) and the label volume are embedded gzip+base64 and
decoded with `atob` + `DecompressionStream`. All page text from data is escaped. Section planes
sample the CT as a 3D texture. WebGL context loss and partial builds are reported on the page.

## What came from where (merge of release 0.9.0)

Two lines of work existed: the Claude Code pipeline (Linux, any body region, Blender scene) and
Codex's "Mac preview" package. Review of the Codex package:

| Codex component | Verdict | Change in the merge |
|---|---|---|
| `tools/scan_core.py`: header/geometry/pixel reader decoupled from the pilot | adopted | tolerances aligned with `series_gate` (orientation 1e-4, in-plane 0.5 mm); vendor warnings no longer fatal (every value is still type-checked); reason codes mapped to plain text |
| `browser/intake.py`: folder walk, series grouping, re-hash at import | adopted | own-data policy (decision 11): missing age / burned-in flags become notes; minors held unless `--allow-minor`; limits raised (2,000 slices, 1.5 GB series, 8 GB folder); unrelated or oversize files skipped instead of stopping the listing |
| `browser/fixture.py`: fabricated DICOM with canary identifiers | adopted | canaries checked in tests and in the release build |
| Dashboard hardening (CSP, `esc()`, `atob`, Whole view/Reset, focus styles, touch, context loss, GL error check, partial-build notice, camera fix) | adopted whole | synthetic/local behaviour keyed on the run's `kind`, not on fixed case names |
| `anatomy_run` checks (empty labels, frame mismatch after segmentation, one mask in memory) | adopted | ported into the region-general stage |
| `anatomy_web` checks (`allow_pickle=False`, JSON `<` escaping) | adopted | the fixed `SOURCE` allow-list replaced by a validated `case.json` (name, kind, credit), so any scan can be built |
| `mac/install.py` + `assets.json` (pinned URLs and hashes, model member hashes) | adopted | became `setup/install.py` for both platforms; Linux uses the hash-locked requirements and can install fully offline |
| `Start.command` (Apple silicon check, checksum check, runtime download) | adopted | calls the shared installer and the dialog front-end |
| `mac/studio.py` + `worker.py` (dialogs, per-stage sandboxed worker) | redesigned | the per-stage worker idea became the core of `studio.py` for every platform; Mac dialogs are now a thin layer (`mac/dialogs.py`) |
| Gaps: no Blender stage, Mac only, public data always held, fixed case list, network installer only | closed | Blender build/verify/render stages, Linux launcher, region-general pipeline, offline install |

From the Claude Code line: region-general segmentation (unlabelled bone, multi-part body outline
without the scanner table), thick-slice interpolation, the Blender scene with slice-blended
section planes and the reopen check, Cycles transparency fix, colour management, and the
headless-Chrome viewer check (`devtools/`).

## Tests

`tests/test_studio.py` (unittest, fabricated data, no network or weights):

- intake policy: clean series, missing declarations, minors, float noise, tilt, missing slice,
  compressed syntax, unrelated files, empty folder, byte-checked import that keeps no identifiers;
- surfaces: thick-slice interpolation, non-manifold pieces repaired, body outline keeps limbs
  and drops the table and a soft-tissue-density cushion;
- naming and validation of `case.json`;
- isolation: the worker refuses with network; the sandbox blocks network and outside writes;
- end to end: `demo --engine truth`, checking report, permissions, canaries and workspace cleanup;
- coordinate conversion tests from `voxel_frame`.

`devtools/check_viewer.sh` loads a viewer in headless Chrome inside a network namespace, exercises
every control and saves review screenshots.

## Known limits

- Compressed DICOM is held (convert first). Multi-frame (enhanced) CT is not read.
- Oblique / gantry-tilted stacks are held.
- CPU only. Segmentation of long scans (legs, whole body) takes 30 minutes or more and needs
  32 GB of memory or more.
- Shapes are model estimates and are not reviewed. Rare anatomy, implants and contrast can confuse
  the model.
- macOS path untested. Online setup untested for this release (offline install from the same
  hashes was tested).
