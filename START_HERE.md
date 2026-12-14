# Anatomical Studio | 13 December 2026

[Open the agent dashboard](delivery/dashboard/index.html) · [Activity and verification](evidence/AS-006.md)

**Destination** · Anyone can turn their own scan into interactive art with a local guide. Build first on Alex’s workstation. Optimize for other computers later.

**Phase** · 0.1 public CT pilot. M1 in progress. **0/5 milestones accepted, 0/3 cases selected, 0/6 scored runs.** No personal data. The synthetic work below gives us an early check for M2.

| Work | Status |
|---|---|
| Project home and decision record | Recorded in local Git and workstation conductor |
| Opus 5.5 | Two technical assignments reviewed and integrated |
| Qwen 35B A3B | Three local CPU assignments reviewed |
| Synthetic geometry | Reopened twice, three deliberate faults rejected |
| CT workflow and local patient guide | Pending |

**AS-005 preflight complete** · [Catalog evidence and workstation inventory](evidence/AS-005.md). Both public sources listed. No individual records or scans retrieved. M1 remains open.

**Next decision** · Check published CT file sizes. Confirm the proposed 2 GiB download cap and separate software budget before downloading scans or installing tools.

Follow [case gates](plan/cases.md). Keep C reserved and calibration outside the score.

**Direction from Alex** · Manage the work, direct Opus for engineering and Qwen for worthwhile small tasks. Keep the guide local, friendly and optional to interact with. Human creative acceptance stays with Alex. One short status on active days plus milestones or blockers.

## Resume without a transcript

1. Read [AGENTS.md](AGENTS.md) and [decisions](plan/decisions.md). Use the workstation-conductor skill. In /home/alex/Projects/workstation-bridge run `.venv/bin/python conductor.py context anatomical-studio` and `.venv/bin/python conductor.py doctor`. Check the live task owner before dispatching anything. Existing unrelated warnings are described in [the kickoff record](evidence/kickoff.md).
2. In /home/alex/Projects/anatomical-studio check `git status -sb`, `git worktree list` and `bash tools/verify.sh`. Both Opus branches (AS-002 and AS-006) are integrated. All worker assignments through AS-007 are reviewed. Do not replay them.
3. Use [the agent runbook](agents/README.md) and local skills only as needed. Read the [full pilot plan](plan/Anatomical-Studio-Plan.md) for acceptance criteria. The [roadmap](plan/Anatomical-Studio-Roadmap.pdf) is the original planning snapshot. Update this page and the ledger before handing off again.

[Calibration render](delivery/calibration/Calibration.png) · [Editable Blender copy](delivery/calibration/Calibration.blend) · [Evidence](evidence/kickoff.md)
