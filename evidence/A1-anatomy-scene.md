# A1 · Full-anatomy Blender scene and browser dashboard with sliding section planes · 15 December 2026

Unscored development output on the public A1 scan. Source: TCIA Pancreas-CT v2, CC BY 3.0. The scan is contrast-enhanced abdominal CT in the portal-venous phase, about 70 s after injection, with 1.5–2.5 mm slices. The collection comprises 17 healthy kidney donors scanned before surgery and 65 patients selected for having no major abdominal disease. Cite: Roth H., Farag A., Turkbey E. B., Lu L., Liu J., Summers R. M. (2016) *Data From Pancreas-CT (Version 2)*, The Cancer Imaging Archive, doi:10.7937/K9/TCIA.2016.tNB1kqBU. Everything ran offline from the verified local copy. Outputs stay in Git-ignored `runs/`. No images or measurements are recorded here. No medical interpretation.

## Rerun

```bash
bash tools/run_anatomy.sh A1
```

The command takes about 12 minutes on CPU and writes the Blender scene `runs/anatomy.A1.*/06-scene/Anatomy-A1.blend` and the browser dashboard `runs/anatomy.A1.*/07-dashboard/Anatomy-A1.html`. Stage times: segmentation 529 s, meshing 75 s, interior detail 17 s, dashboard 2 s, Blender build 8 s, reopen check 7 s, five preview renders 91 s. `bash tools/run_anatomy.sh S1` runs the same path on the synthetic case in about a minute. `bash tools/check_dashboard.sh RUN_DIR` checks a dashboard in headless Chrome inside a network-less sandbox; add `software` to test without the GPU.

## What the scene holds (run anatomy.A1.FeKwxI, commit 7d72ab2; dashboard regenerated from template e89e025f)

- **76 objects, 217 MB:** 60 structures plus 16 interior-detail layers, each with a smooth display surface and its raw voxel mesh.
- **Structures.** Each structure TotalSegmentator found is its own object, grouped by body system. The groups are the Blender collections under `Anatomy` and the dashboard groups: skeletal 28, digestive 8, circulatory 9 (heart, arteries, veins), respiratory 5, muscular 4, endocrine 2, lymphatic and immune 1 (spleen), urinary and reproductive 1, nervous 1 (spinal cord), skin and body outline 1, interior detail 16. The body outline is the 60th object: the largest region above −500 HU, with holes filled, meshed every second voxel.
- **Surfaces.** Each visible object is a smooth display surface. It is taken from the structure's mask blurred by 1.2 mm (3 mm for the body outline) at the 0.5 level, then Taubin-smoothed, which removes slice terracing without shrinking. On the synthetic case, volumes stay within 1% of the raw voxel meshes.
- **Unmodified geometry.** Every structure's raw voxel mesh is kept in the excluded collection `Raw voxel surfaces (reference)`; tick its checkbox in the outliner to show it. The reopen check matched every vertex and face (winding included) of these raw meshes against their OBJs. Colour, opacity and cuts are reversible styling.
- **Flags on objects.** 34 structures run off the scan edge (for example the lungs, heart, aorta, iliac vessels and several vertebrae). They are closed flat where the scan ends and carry `flag_clipped`. 4 enclose a void kept as an inner surface (`flag_voids`). None failed to mesh.
- **Not found.** 58 of the 117 classes are absent, mostly outside this abdominal field of view. The right kidney is also absent, consistent with [the A1 runs](A1-dev-run.md) and pending the owner check. `scene['not_found']` lists all 58.
- **Interior detail (16 layers, 0.37 M faces).** Layers are taken from the CT inside each organ outline, never outside it. Each organ is first shrunk by two voxels and the CT lightly smoothed.
  - Soft organs: *brighter interior* is at least 40 HU (or 3 robust SD) above the organ's median; *darker interior* is at least 60 HU (or 3 robust SD) below it.
  - Lung lobes: *dense interior* is −500 HU or above.
  - Specks under 20 voxels are dropped as noise.
  - Found: liver brighter (33 pieces) and darker; pancreas brighter and darker; spleen, oesophagus, stomach and duodenum darker; small bowel and colon brighter and darker; dense layers in four lung lobes.
  - In this contrast phase the brighter liver layer mostly follows vessels and the bowel darker layers mostly gas and fat. Layers are named by intensity only, because a threshold does not identify anatomy. Each object's `flag_rule` records its threshold.
  - The left kidney's darker layer failed to mesh (inconsistent winding in one piece) and is left out, not repaired.
- **Tissue classes.** TotalSegmentator's tissue_types task (fat, skeletal muscle) needs a commercial licence and was not used. The section planes show all tissue directly from the CT.

## Using the section planes

Use **Material Preview** or **Rendered** shading; Solid ignores the cut shader.

- `Slice X (sagittal)`, `Slice Y (coronal)` and `Slice Z (axial)` move only along their own axis, limited to the scan. Drag one, or type its location.
- Each plane's `cut` property controls what is removed. `1` removes the + side (patient right, front or top), `-1` removes the − side, `0` removes nothing.
- The plane shows the CT at its position, coloured by intensity band so tissue thickness reads directly. The bands are air, lung, partial air, fat (−190 to −30 HU), soft tissue and muscle (−30 to 150), contrast-bright tissue (150 to 400) and bone (400 and above). Segmented structures are tinted in their object colour. The plane is clear outside the body.
- The file opens with the axial plane cutting away everything above mid-scan. The other two planes are hidden: unhide them with Alt+H or the outliner.
- `Controls` object: `tissue_colour` (0 is plain grey, 1 full tissue colours), `window` and `level` (HU), `label_tint`, `skin_opacity`, `organ_opacity` (lower it, e.g. 0.25, to see the interior detail through organ walls) and `plane_opacity` (fade the CT on the planes). These work through drivers that are not Python, so they run with auto-run scripts disabled.
- The world is in metres with X = patient right, Y = anterior, Z = superior. `Scan frame` carries the voxel-to-world transform. A `READ ME` text block repeats these notes and the source citation.

## Browser dashboard

`runs/anatomy.A1.*/07-dashboard/Anatomy-A1.html` is one self-contained page. Open it by double-clicking or dragging it into Chrome or Firefox. It needs no server and no internet. Its security policy blocks every network request, so nothing leaves the machine. It is a scan derivative: keep it local and do not share it.

- **View.** Drag to orbit; right-drag or Shift-drag to pan; use the wheel to zoom. The buttons give front, back, patient-right, patient-left, top and three-quarter views. R, L, A, P, S and I labels mark patient directions. *Save image* downloads a PNG.
- **Section planes.** Each plane has a *show plane* box and a position slider in mm from the scan centre. Its cut buttons are *No cut* and *Remove right* or *Remove left* (sagittal), *Remove front* or *Remove back* (coronal), and *Remove top* or *Remove bottom* (axial). Cuts combine and stay on while a plane is hidden. Each plane is also clipped by the other planes' cuts, so a corner cutaway shows two clean faces.
- **Cross-section look.** Tissue colour, window and level (with soft tissue, lung and bone presets), and organ tint. The cut faces sample the CT volume (in-plane averaged 2×2, all slices).
- **Opacity.** Separate sliders for organs, interior detail and skin. Each body-system group and each structure also has its own visibility box and opacity slider.
- **Identify.** Hover or click a structure to see its name, system and flags; click to select it. *Hide selected* (or H), *Isolate selected* and *Show all* change visibility. Click a cut face to read its tissue band, approximate HU and the structure it lies in. Picking passes through the skin and through organs below 30% opacity, so interior detail can be picked.
- **Speed and function on A1 (headless Chrome, NVIDIA GPU, 1260 × 857 canvas).** The 19 MB page loads in 0.7 s. A frame of all 0.93 M triangles takes under 1 ms, and a click or hover pick 1 to 6 ms. Every system and every structure (76) switched off and on and took its own opacity. Hide all and Show all, all sliders and all three planes ran with no page or WebGL errors. Without GPU acceleration a frame takes about 175 ms. The page then turns hover names off by itself and keeps click-to-identify.
- **Checks.** On synthetic S1 the page was checked in a browser. Orientation labels, cuts on all three axes, transparency showing the interior tube, click-to-select and cut-face readings all matched the known truth (spine 420 HU read as 416, body 30 HU read as 32, within the 8 HU coding step). On A1 only non-visual checks ran.

## Checks and limits

- The section-plane shader and interior detail were verified visually on synthetic S1. S1 checks cuts on all three axes, CT and tint in the right place, clear planes outside the body, and a bright test tube inside one kidney found and shown through the translucent organ. On A1 only structural checks ran: the image atlases (8192 px, 251 slices), plane axis locks, drivers and the scan frame matrix. The A1 previews in `06-scene/verification/` were rendered but not viewed by the agent; Alex is the first to look.
- The atlas samples the nearest voxel, so coronal and sagittal planes show the scan's slice steps.
- Smoothing moves surfaces by up to about a voxel, so smoothed surfaces and the CT on a plane can differ slightly at edges. The raw reference meshes are exact. Thin structures can lose their thinnest parts in the blur, so compare with the raw mesh if a small structure looks thinner than expected.
- Shapes are automatic, unreviewed estimates. Missing anatomy is not added.
