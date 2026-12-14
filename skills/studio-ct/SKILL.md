---
name: studio-ct
description: Prepare or review Anatomical Studio public CT import, scan-to-mesh reconstruction or Blender QA. Use during this pilot for public or synthetic fixtures only.
---

Check the current work order first. Keep personal data outside all development tools and prompts. No medical interpretation. Prefer existing readers to custom DICOM parsing.

## Import
Use plan/cases.md. Require documented rights and series selection before acquisition. Begin with a bounded inventory. With a verified pydicom environment read specific technical tags with stop_before_pixels=True and force=False. Limit file, frame and decoded byte counts. Keep identifiers and raw tags out of logs. Check unique instances and a consistent frame, orientation, projected slice positions, spacing and completeness. Reject ambiguous mixed series. Check transfer syntax and decoder, CT rescale and pixel spacing before reconstruction. Do not apply display windowing to the source.

## Reconstruction
Keep the public tutorial outside the scored cases. Check the local TotalSegmentator catalog using totalseg_info --classes -ta total if supported. Pilot targets are kidney_left, kidney_right and spleen. Freeze mode, resampling, weights and software before case C. Keep telemetry off. Use --report if available and add hashes, transforms, time, peak memory and review state. Isolate input and output. No clinical or external service operations.

## Transfer
Record the precise coordinate frame, export axis convention and mm-to-m scaling. Keep raw geometry separate from display materials. Test asymmetric landmarks both ways. A passing OBJ test alone cannot verify DICOM orientation. Compare each structure to scan overlays and carry incomplete flags through export.

Adapted for this project from the pinned TotalSegmentator and K-Dense pydicom skills. Attribution, changes, restrictions and licenses are in references/upstream/SUPPLY.md and references/upstream/pydicom/SUPPLY.md at the project root. Their raw text is reference material only.
