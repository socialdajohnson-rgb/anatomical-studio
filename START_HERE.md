# Anatomical Studio | 16 December 2026

[Dashboard](delivery/dashboard/index.html) · [Original plan](plan/Anatomical-Studio-Plan.md) · [Decisions](plan/decisions.md) · [Case rules](plan/cases.md)

**Destination** · A local, guided path from a scan to editable, interactive art. Prove the pipeline on three public cases before personal use.

**Phase** · M1 public CT pilot. **0/5 milestones accepted, 0/3 cases selected, 0/6 scored runs.**

**Next action** · Release 0.9.0 is built: one app (`app/`, merged into `main`) merging the Claude Code pipeline with Codex's Mac preview. `app/studio.sh build FOLDER` turns any CT DICOM folder into an offline viewer and an editable Blender scene, each stage without network access. Nine public scans across chest, breast, abdomen, both pelvises, arms and legs passed visual QA after four fixes ([release evidence](evidence/release-0.9.0.md), [engineering notes](app/docs/ENGINEERING.md)). The zip is in Git-ignored `dist/`. Alex to test-drive the nine scans, try the Mac install ([guide](app/INSTALL-MAC.md)) Licensed Apache-2.0 for publication on GitHub. The Mac path and online setup are untested. The older pilot steps below still stand: A1 right kidney check, then the three spleen views.

## Case gate

[Open spleen review](review/spleen-review.html) · [Original checklist](review/first-look.html) · [Owner observations](evidence/AS-275-review.md)

A1 is already [verified locally](evidence/AS-161.md). No repeat download. Both kidneys passed owner review. Preserve those answers while the viewer is unchanged. Recheck receipts before recording the three remaining observations. The [A1 overlay](evidence/AS-366.md) cannot decide coverage. Hold B until A is accepted. Keep C reserved. Follow selection, freeze and [scoring limits](evidence/AS-479.md).

## Reuse

[Interface](tasks/AS-629.txt) · [Mask adapter](pipeline/mask_adapter.py) · [Case runner](tools/run_case.sh) · [Anatomy scene](tools/run_anatomy.sh) · [Blender check](evidence/AS-630.md) · [Setup](plan/setup.md) · [Synthetic inference](evidence/AS-365.md) · [Editable masks](evidence/AS-554.md) · [Blender render](evidence/AS-555.md)
