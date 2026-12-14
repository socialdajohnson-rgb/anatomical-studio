# Anatomical Studio | 13 December 2026

**Destination** · Anyone can turn their own scan into interactive art with a local guide. Build first on Alex’s workstation. Optimize for other computers later.

**Phase** · 0.1 public CT pilot. M1 in progress. **0/5 milestones accepted, 0/3 cases selected, 0/6 scored runs.** No personal data. The synthetic work below gives us an early check for M2.

| Work | Status |
|---|---|
| Project home and decision record | Recorded in local Git and workstation conductor |
| Opus 5.5 | Live technical assignment returned, checked and integrated |
| Qwen 35B A3B | Two live local CPU assignments reviewed |
| Synthetic geometry | Reopened twice, three deliberate faults rejected |
| CT workflow and local patient guide | Pending |

**AS-005 preflight complete** · [Catalog evidence and workstation inventory](evidence/AS-005.md). Both public sources listed. No individual records or scans retrieved. M1 remains open.

**Next decision** · Scope metadata-only CT size screening and confirm the proposed 2 GiB transfer ceiling and separate tooling budget before acquisition or installation. Follow [case gates](plan/cases.md). Keep C reserved and calibration outside the score.

**Direction from Alex** · Manage the work, direct Opus for engineering and Qwen for worthwhile small tasks. Keep the guide local, friendly and optional to interact with. Human creative acceptance stays with Alex. One short status on active days plus milestones or blockers.

## Resume without a transcript

1. Read [AGENTS.md](AGENTS.md) and [decisions](plan/decisions.md). Use the workstation-conductor skill. In /home/alex/Projects/workstation-bridge run `.venv/bin/python conductor.py context anatomical-studio` and `.venv/bin/python conductor.py doctor`. Check the live task owner before dispatching anything. Existing unrelated warnings are described in [the kickoff record](evidence/kickoff.md).
2. In /home/alex/Projects/anatomical-studio check `git status -sb`, `git worktree list` and `bash tools/verify.sh`. The worker/AS-002-1 branch is already integrated. Never replay AS-002 through AS-004.
3. Use [the agent runbook](agents/README.md) and local skills only as needed. Read the [full pilot plan](plan/Anatomical-Studio-Plan.md) for acceptance criteria. The [roadmap](plan/Anatomical-Studio-Roadmap.pdf) is the original planning snapshot. Update this page and the ledger before handing off again.

[Calibration render](delivery/calibration/Calibration.png) · [Editable Blender copy](delivery/calibration/Calibration.blend) · [Evidence](evidence/kickoff.md)
