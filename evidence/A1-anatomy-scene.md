# A1 · Full-anatomy Blender scene with sliding section planes · 15 December 2026

Unscored development output on the public A1 scan. Source: TCIA Pancreas-CT v2, CC BY 3.0. The scan is contrast-enhanced abdominal CT in the portal-venous phase, about 70 s after injection, with 1.5–2.5 mm slices. The collection comprises 17 healthy kidney donors scanned before surgery and 65 patients selected for having no major abdominal disease. Cite: Roth H., Farag A., Turkbey E. B., Lu L., Liu J., Summers R. M. (2016) *Data From Pancreas-CT (Version 2)*, The Cancer Imaging Archive, doi:10.7937/K9/TCIA.2016.tNB1kqBU. Everything ran offline from the verified local copy. Outputs stay in Git-ignored `runs/`. No images or measurements are recorded here. No medical interpretation.

## Rerun

```bash
bash tools/run_anatomy.sh A1
```

The command takes about 13 minutes on CPU (segmentation 434 s, meshing 57 s, Blender build 90 s, reopen check 31 s, four preview renders 178 s) and writes `runs/anatomy.A1.*/06-scene/Anatomy-A1.blend`. `bash tools/run_anatomy.sh S1` runs the same path on the synthetic case in about a minute.

## What the scene holds (run anatomy.A1.0gxXBL, commit 1b33981)

- **60 objects, 3.6 M faces, 113 MB.** Each structure TotalSegmentator found is its own object, grouped by system (skeleton 28, digestive 9, heart and lungs 6, veins 5, muscles 4, arteries 3, glands 2, kidney 1, spinal cord 1). The body outline is the 60th object: the largest region above −500 HU, with holes filled, meshed every second voxel.
- **Unmodified geometry.** Each object's mesh is exactly its OBJ: the reopen check matched every vertex and face (winding included). Smoothing is a Laplacian modifier, so colour, smoothing and cuts are all reversible styling.
- **Flags on objects.** 34 structures run off the scan edge (for example the lungs, heart, aorta, iliac vessels and several vertebrae). They are closed flat where the scan ends and carry `flag_clipped`. 4 enclose a void kept as an inner surface (`flag_voids`). None failed to mesh.
- **Not found.** 58 of the 117 classes are absent, mostly outside this abdominal field of view. The right kidney is also absent, consistent with [the A1 runs](A1-dev-run.md) and pending the owner check. `scene['not_found']` lists all 58.
- **Tissue classes.** TotalSegmentator's tissue_types task (fat, skeletal muscle) needs a commercial licence and was not used. The section planes show all tissue directly from the CT.

## Using the section planes

Use **Material Preview** or **Rendered** shading; Solid ignores the cut shader.

- `Slice X (sagittal)`, `Slice Y (coronal)` and `Slice Z (axial)` move only along their own axis, limited to the scan. Drag one, or type its location.
- Each plane's `cut` property controls what is removed. `1` removes the + side (patient right, front or top), `-1` removes the − side, `0` removes nothing.
- The plane shows the CT at its position (window W500/L50), with segmented structures tinted in their object colour. It is clear outside the body.
- The file opens with the axial plane cutting away everything above mid-scan. The other two planes are hidden: unhide them with Alt+H or the outliner.
- `Controls` object: `smoothing` (0 shows raw voxel surfaces), `label_tint`, `skin_opacity`. These work through drivers that are not Python, so they run with auto-run scripts disabled.
- The world is in metres with X = patient right, Y = anterior, Z = superior. `Scan frame` carries the voxel-to-world transform. A `READ ME` text block repeats these notes and the source citation.

## Checks and limits

- The section-plane shader was verified visually on synthetic S1 (cuts on all three axes, CT and tint at the right place, clear outside the body). On A1 only structural checks ran: the image atlases (8192 px, 251 slices), plane axis locks, drivers and the scan frame matrix. The A1 previews in `06-scene/verification/` were rendered but not viewed by the agent; Alex is the first to look.
- The atlas samples the nearest voxel, so coronal and sagittal planes show the scan's slice steps.
- Smoothing moves surfaces by up to about a voxel, so smoothed surfaces and the CT on a plane can differ slightly at edges; set `smoothing` to 0 for exact surfaces.
- Shapes are automatic, unreviewed estimates. Missing anatomy is not added.
