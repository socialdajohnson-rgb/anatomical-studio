# A1 · First public case through the runner · 15 December 2026

Unscored development run on the public A1 candidate from its verified local copy (AS-161). No transfer, no scoring, no case acceptance, no medical interpretation. Scan data and derivatives stay in Git-ignored `runs/`. Only pass/fail facts, timings and found/not-found are recorded here. No images or measurements.

**Command** · `bash tools/run_case.sh A1 totalseg partial` on commit 71051cc. Two files were uncommitted, both outside the pipeline (AGENTS.md and agents/README.md).

**Outcome: INCOMPLETE.** TotalSegmentator found the left kidney and the spleen but not the right kidney. The scene was built from the two structures found and records `missing: kidney_right`. Nothing was filled in.

| Stage | Result | Seconds |
|---|---|---:|
| import | Every object matched its SHA-256 and MD5, the A-slot header gate passed (with the cohort's documented age waiver), and the frame is axis-aligned | 2 |
| segment | TotalSegmentator `total` with roi_subset, CPU, offline, stats off: kidney_left and spleen found, kidney_right not found | 43 |
| masks | `Segmentation.seg.nrrd` and `scan.nrrd` written and reopened identically | 2 |
| meshes | One closed piece per found structure; neither touches the scan edge | 2 |
| overlays | Three planes placed | 1 |
| build, verify | Reopened: 2 selectable objects, source meshes untouched, worst vertex displacement 0.00002 mm, planes on voxel centres within 0.00001 voxel | 6 |
| render | Front and overlay previews written locally, not viewed | 20 |

## Missing right kidney

- **Not the crop.** The full `total` task without roi_subset also found no right kidney (434 s, 4.9 GiB peak memory).
- **Not a label mix-up.** The left kidney label is a single piece on the patient's left, and the spleen is on the patient's left. The scan frame stores y toward anterior and slices descending, and the import reads both correctly.
- **Conflict to resolve.** The AS-275 owner review recorded complete coverage of both kidneys. The model's failure to find one is therefore either a model miss on this scan or a property of the scan that needs a human look. Not resolved from the model, and no anatomical conclusion is drawn.

## Pipeline changes this run forced

1. The A-slot gate needs the DuckDB-backed IDC index, so DICOM import now runs in the verified metadata environment and writes a plain array.
2. `scan.nrrd` is written beside the masks so both open together in Slicer for correction.
3. A development-only `partial` mode builds the scene from found structures, carries the missing flag into the scene and reopen report, and still exits INCOMPLETE. Default runs remain strict.

The overlay pixel-agreement check applies only to synthetic scans; on A1 only the geometric placement checks apply.
