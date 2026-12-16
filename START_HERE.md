# Anatomical Studio | 15 December 2026

[Dashboard](delivery/dashboard/index.html) · [Original plan](plan/Anatomical-Studio-Plan.md) · [Decisions](plan/decisions.md) · [Case rules](plan/cases.md)

**Destination** · A local, guided path from a scan to editable, interactive art. Prove the pipeline on three public cases before personal use.

**Phase** · M1 public CT pilot. **0/5 milestones accepted, 0/3 cases selected, 0/6 scored runs.**

**Next action** · Opus owns delivery. The runner works on synthetic S1 ([evidence](evidence/S1-case-runner.md)). The first public A1 development run is INCOMPLETE: the model found the left kidney and spleen but not the right kidney ([A1 run](evidence/A1-dev-run.md)). Alex to look at the A1 scene and overlays for the right kidney, then record the three spleen views. See [Opus handoff](CLAUDE.md).

## Case gate

[Open spleen review](review/spleen-review.html) · [Original checklist](review/first-look.html) · [Owner observations](evidence/AS-275-review.md)

A1 is already [verified locally](evidence/AS-161.md). No repeat download. Both kidneys passed owner review. Preserve those answers while the viewer is unchanged. Recheck receipts before recording the three remaining observations. The [A1 overlay](evidence/AS-366.md) cannot decide coverage. Hold B until A is accepted. Keep C reserved. Follow selection, freeze and [scoring limits](evidence/AS-479.md).

## Reuse

[Interface](tasks/AS-629.txt) · [Mask adapter](pipeline/mask_adapter.py) · [Case runner](tools/run_case.sh) · [Blender check](evidence/AS-630.md) · [Setup](plan/setup.md) · [Synthetic inference](evidence/AS-365.md) · [Editable masks](evidence/AS-554.md) · [Blender render](evidence/AS-555.md)
