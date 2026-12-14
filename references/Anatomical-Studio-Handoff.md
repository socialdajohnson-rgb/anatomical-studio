# Anatomical Studio | LLM handoff | 2026-12-13

Resume the existing project. Build a local, reproducible workflow that lets people explore their own scans as 3D models. Start with CT. Educational and creative use only. No diagnosis, tumor identification or treatment claims.

## Current state

This conversation selected a proposed stack and first experiment. It established no installation, dataset acquisition, successful run or benchmark. Inspect the actual workspace before reporting progress. Target workstation is Pop!_OS 24.04, Ryzen 7 7800X3D, RTX 4070 SUPER 12 GB, 128 GB RAM and 4 TB Linux NVMe. No hardware purchase planned.

## Start here

1. Locate the project and read PROJECT_CHARTER.md, CODEX_MODEL_QUALIFICATION.md and MATERIAL_COLLECTION_HANDOFF.md if available. Reconcile existing work with COLLECTION_MANIFEST.yaml and ASSET_RECORD.schema.json. Report missing context. Check free space, installed versions, existing assets and active GPU jobs. Respect the separate AQL model tests and resource limits.
2. First experiment, when resources permit, is a public sample through Blender. Follow the [Slicer extension tutorial](https://github.com/lassoan/SlicerTotalSegmentator#tutorial). In 3D Slicer load CTA Abdomen (Panoramix), choose Panoramix-cropped and run TotalSegmentator in Normal mode. Record source, checksum, model version, settings, runtime and peak VRAM.
3. Preserve the source volume and editable .seg.nrrd masks. Review overlays in all three planes for missing anatomy, boundary errors and left/right mistakes. Record corrections separately. If human review is pending, label outputs provisional.
4. Export reviewed structures as separate OBJ meshes in one coordinate frame. Preserve raw meshes and document units and transforms. Verify dimensions, orientation and relative placement after Blender import. Apply materials to display copies and render one full rotation.
5. Automate the successful path in Python. Repeat on the same input, compare geometry and performance, and retain human review. Deliver scripts, run commands, masks, meshes, Blender scene, turntable and a short QA report.

## Evidence and boundaries

- Panoramix tests integration only. Separately test DICOM ingestion on a complete public chest/abdomen/pelvis series. Use asymmetric synthetic phantoms for geometry and independent annotated cases for segmentation. Check training overlap before claiming independent performance.
- Use public or synthetic inputs now. Before personal data, disable [TotalSegmentator](https://github.com/wasserth/TotalSegmentator) usage statistics, verify offline operation and check exports for identifiers. Keep scans out of cloud prompts.
- Keep measured data, predicted masks and artistic edits distinct. Never generate missing anatomy. Later evaluate MRI separately with total_mr. Defer MONAI customization, GLB/STL, interactive viewing and optional local LLM controls until CT works.

At the end of each run, record what actually passed, evidence paths, failures, pending reviews and the exact next command or action. If blocked, continue independent checks and identify the specific dependency.
