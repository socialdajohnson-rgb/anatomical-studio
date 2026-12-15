# Anatomical Studio | 15 December 2026

[Open the agent dashboard](delivery/dashboard/index.html) · [Activity and verification](evidence/AS-006.md)

**Hands-on review** · [Open the new spleen review](review/spleen-review.html) · [AS-366](evidence/AS-366.md). [Open the A1 checklist](review/first-look.html) on this workstation. [AS-275 checks](evidence/AS-275.md). [First review recorded](evidence/AS-275-review.md). Viewer easy to use. Both kidneys complete by owner review. Spleen uncertain in all three views.

**Hourly return enabled** · [Queue and verification](evidence/AS-012.md). Run `python3 tools/return_to_studio.py status` first. AS-013 and AS-014 are integrated. AS-015 failed review. AS-026 was integrated with corrections in [AS-101](evidence/AS-101.md). Check [AS-032](evidence/AS-032.md) and run `python3 tools/review_queue.py --brief`. Refill useful work before a deep review. Use the reserve procedure in agents/README.md. Do not replay returned work.

**Automatic Opus recovery enabled** · [AS-160](evidence/AS-160.md) checks every two minutes without Codex tokens. Run `python3 -I tools/opus_recovery.py status` before queue rotation or manual launch. Preserve a waiting quota receipt and let the timer resume untouched work. Shared STOP takes precedence.

**Opus availability** · Timer resumed at AS-516 after AS-515. Preserve the blocked receipt. AS-516–551 returned for review. AS-556–627 started under AS-555. Check the live manifest and receipts before dispatch.

**Standing approval** · Alex delegated project decisions to the PM. Apply the safeguards in AGENTS.md, record decisions and continue on the next independent pilot task when blocked. No repeat approval for isolated setup or checked public pilot transfers.

**Destination** · Anyone can turn their own scan into interactive art with a local guide. Build first on Alex’s workstation. Optimize for other computers later.

**Phase** · 0.1 public CT pilot. M1 in progress. **0/5 milestones accepted, 0/3 cases selected, 0/6 scored runs.** No personal data. The synthetic work below gives us an early check for M2.

| Work | Status |
|---|---|
| Project home and decision record | Recorded in local Git and workstation conductor |
| Opus 5.5 | Twenty-two technical modules or assignments integrated. Thirty-one additional regression suites checked. AS-015 returned for correction. Check the dashboard for drafts. |
| Qwen 35B A3B | Three local CPU assignments reviewed |
| Claude Code session | Helped verify the dashboard. AS-008 and AS-009 catalog work checked. AS-010 and AS-011 verified with the first public series. |
| Synthetic geometry | Reconstructed three editable figures from 112 synthetic slices. Two builds matched. |
| CT workflow and local patient guide | A1 decoded. Local interactive review ready. Coverage, modeling and guide pending. |

**Review progress** · [AS-364](evidence/AS-364.md) closed 187 drafts. 151 synthetic references including 23 corrections, 30 exclusions and 6 advisory reviews. [AS-403](evidence/AS-403.md) closed 26 more synthetic suites including one correction. [AS-476](evidence/AS-476.md) closed 72 more including two fixture corrections. [AS-477](evidence/AS-477.md) closed 25 mesh references including eight corrections. [AS-479](evidence/AS-479.md) closed 46 additional references with seven corrections. [AS-553](evidence/AS-553.md) closed 35 editable-mask references with seven corrections. Review resumes with AS-516 after recovery. AS-429 is a historical quota receipt. AS-025 cannot sign off scored runs. Preserve build, comparison and reserve history.

**Geometry and restart checks** · [AS-232](evidence/AS-232.md) closed 28 drafts. Verified coordinate conversion, grid overlap, scene comparison, restart evidence and scoring order.

**Synthetic intake** · [AS-124 checks](evidence/AS-124.md) cover selection, series identity and a lower-bound memory estimate. All 66 examples matched after review. [AS-234](evidence/AS-234.md) checked the combined handoff, including series order, navigation and per-slice scaling. AS-084 verified separate setup and scan budgets. AS-089 stays blocked.

**AS-005 preflight complete** · [Catalog evidence and workstation inventory](evidence/AS-005.md). Both public sources listed. No individual records or scans retrieved. M1 remains open.

**AS-008 initial size check** · [CT sizes and budget proposal](evidence/AS-008.md). Three scans need at most 1.7 GiB, or 1 GiB with per-scan limits. Software and model weights are estimated at about 5 GiB.

**Offline preparation** · [Scan order set in advance](evidence/AS-009.md), with 80 candidates for A and B and 764 for C. [Download safety meter](evidence/AS-010.md) and [scan file checks](evidence/AS-011.md) tested offline. [Local readers](plan/setup.md) installed and checked. [All 844 candidates matched](evidence/AS-126.md) across the two catalogs.

**Editable masks** · [AS-552](evidence/AS-552.md) verified a synthetic edit and overlap through SimpleITK and raw NRRD checks. [AS-554](evidence/AS-554.md) verified scripted edits and native saves in 3D Slicer and reopened both edited and overlapping labels in a fresh process. Interactive review remains untested. [AS-555](evidence/AS-555.md) verified native export through Blender reopening and rendering. Winding correction is limited to known synthetic solids.

**Synthetic mesh transfer** · [AS-478](evidence/AS-478.md) verified three separate label meshes through OBJ export and a fresh Blender reopen. Synthetic only.

**Full-resolution check** · [AS-365](evidence/AS-365.md) passed CPU prediction and exact grid restoration on synthetic data. Separate label controls passed. AS-366 produced a nonempty unscored A1 spleen estimate. Human coverage remains pending.

**Setup capacity** · [AS-326](evidence/AS-326.md) installed 114 verified packages. [AS-327](evidence/AS-327.md) corrected torchvision, staged six model archives and passed isolated synthetic empty-crop inference. Use .venv/seg-cpu. Setup allowance remaining at least 3,368,525,399 bytes after AS-554.

**Storage** · Alex approved 1 TB of local project space at PM discretion. See [limits, staged files and verification](evidence/AS-125.md).

**First public series received** · [AS-161](evidence/AS-161.md) verified 251 objects totaling 131,902,788 bytes. Integrity, identity and geometry checks passed. Visual coverage pending. Use the existing local bytes only. Do not repeat the acquisition.

**Synthetic scan to editable model** · [Preview](delivery/synthetic-study/Synthetic-Study.png) · [Blender file](delivery/synthetic-study/Synthetic-Study.blend) · [Rebuild and checks](evidence/AS-233.md). No patient data or scored results.

**Three-plane viewer ready** · [Verification](evidence/AS-231.md) · Open [A1 local review](private/pilot/A1-review.html) only on this workstation. The private HTML contains scan data. Keep it out of chat, agents and Git. Do not upload or redistribute.

**Next action** · Resolve spleen coverage in all three views before accepting A1. Preserve prior kidney observations while the viewer is unchanged. Keep C reserved. Recheck receipts before recording new observations. B preflight correctly refuses an empty selection history. Keep B on hold until A is accepted. Preserve the recovery timer. Review AS-516–551 against independent local workflow tests, then check native surface winding on paired axis orientations before generalizing the importer. Keep the AS-479 scoring limitations in force.

Follow [case gates](plan/cases.md). Keep C reserved and calibration outside the score.

**Direction from Alex** · Manage the work, direct Opus for engineering and Qwen for worthwhile small tasks. Keep the guide local, friendly and optional to interact with. Human creative acceptance stays with Alex. One short status on active days plus milestones or blockers.

## Resume without a transcript

1. Read [AGENTS.md](AGENTS.md) and [decisions](plan/decisions.md). Use the workstation-conductor skill. In /home/alex/Projects/workstation-bridge run `.venv/bin/python conductor.py context anatomical-studio` and `.venv/bin/python conductor.py doctor`. Check the live task owner before dispatching anything. Existing unrelated warnings are described in [the kickoff record](evidence/kickoff.md).
2. In /home/alex/Projects/anatomical-studio check `git status -sb`, `git worktree list` and `bash tools/verify.sh`. Opus work AS-002, AS-006, AS-013, AS-014, AS-016 through AS-018 and AS-026 is integrated with PM corrections. All worker assignments through AS-007 are reviewed. Do not replay them. Codex verified AS-006 including the direct Claude Code attribution fix. See [dashboard checks](evidence/AS-006.md). AS-008 and AS-009 metadata and candidate order checked in AS-126. AS-010 and AS-011 reviewed in AS-127. Run `.venv/meta/bin/python -I tools/first_series.py` offline to verify A1. Run `bash checks/seg_cpu.sh` for the isolated CPU smoke test before weight setup. The offline verification suite now includes the pinned readers and candidate list. Apply the storage preflight and working transfer limits in AS-125. Reuse verified archives.
3. Use [the agent runbook](agents/README.md) and local skills only as needed. Read the [full pilot plan](plan/Anatomical-Studio-Plan.md) for acceptance criteria. The [roadmap](plan/Anatomical-Studio-Roadmap.pdf) is the original planning snapshot. Update this page and the ledger before handing off again.

[Calibration render](delivery/calibration/Calibration.png) · [Editable Blender copy](delivery/calibration/Calibration.blend) · [Evidence](evidence/kickoff.md)
