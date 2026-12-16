# S1 · One command from DICOM series to an editable Blender scene · 15 December 2026

![Synthetic case S1 after reopening: front view and scan-plane overlays](S1-preview.png)

`bash tools/run_case.sh S1` runs the whole path in about 22 seconds, with each stage in a fresh, network-isolated process and a fresh `runs/case.S1.*` folder. Synthetic only. The three solids occupy the kidney and spleen slots so the real path runs unchanged. They are not anatomy.

| Stage | What it does | Reuses |
|---|---|---|
| source | Fabricates a shuffled 90-slice axial DICOM series plus expectations computed on an independent 0.5 mm grid | [synthetic_abdomen.py](../pipeline/synthetic_abdomen.py) |
| import | Series gate, slice ordering, pixel decoding, voxel to LPS affine, scan NIfTI | series_gate, local_planes, voxel_frame |
| segment | `truth` engine for S1; `totalseg` engine runs TotalSegmentator offline on CPU | AS-326/327 environment and weights |
| masks | Editable `Segmentation.seg.nrrd`, reopened and compared voxel by voxel | [slicer_seg.py](../pipeline/slicer_seg.py), AS-554 format |
| meshes | Reads the `.seg.nrrd` back so Slicer edits flow through; one OBJ per piece in RAS mm | [mask_adapter.py](../pipeline/mask_adapter.py), label_surface |
| overlays | Axial, coronal and sagittal scan planes at their physical position | |
| build, verify, render | Blender scene, then a separate reopen check and two preview renders | [case_scene.py](../tools/case_scene.py) |

**Scene.** Collections: Structures (display copies, one selectable object per piece, own mesh and material, review status `pending`), Source meshes (raw imports, hidden, no material), Scan overlays, Scan frame (an empty carrying the voxel-to-world matrix and both affines), Studio. Styling lives only on display copies.

## Results on commit 62204b0

- **Two clean runs** (`case.S1.6bTZac`, `case.S1.tvRXRg`) passed. `tools/case_compare.py` found Dice 1.0 for all three structures, identical mesh hashes and 0.0 mm bounding-face difference.
- **Reopen verification.** All four objects (kidney_left, kidney_right, spleen_1, spleen_2) are selectable and hide independently. Every vertex and face, winding included, matches its OBJ, with a worst displacement of 0.00001 mm. Meshes are closed and point outward. The source meshes are untouched. Placement against the independent expectations is within 0.04 mm (centroid) and 0.25% (volume). The left kidney lies on the patient's left.
- **Overlays.** Each plane is read back from Blender and mapped to scan voxels. Labels and pixels agree on 100% of pixels. A horizontal flip, a vertical flip and a one-voxel shift each drop agreement below 0.999, so the check can see those faults.
- **Planted faults.** A left-right reflection written into the `.seg.nrrd` frame is now refused at the mesh stage. Before that check was added, it reached Blender and failed verification as `left/right swap`. A tightly cropped `.seg.nrrd`, as Slicer may save after edits, produces byte-identical meshes.
- **Real model on the synthetic scan.** `bash tools/run_case.sh S1 totalseg` ran TotalSegmentator end to end offline. It labelled 2,424 voxels as left kidney and found nothing else, and the runner stopped with `empty segmentation for ['kidney_right', 'spleen']`. This shows the wiring and the fail-closed rule, not model accuracy.

## Limits

- Synthetic case only. A1 is refused by the runner until the spleen review is recorded.
- Raw meshes show voxel stair-steps (2.5 mm slices). Smoothing belongs on display copies as reversible styling. Not done.
- The `.seg.nrrd` was not reopened in Slicer during this run; the format is the one AS-554 round-tripped.
- Overlapping labels are refused. Foreground on the scan edge fails in the adapter rather than being capped. Hollow structures fail in `surface()`.
- No turntable yet. Preview lighting and camera are plain engineering defaults.
