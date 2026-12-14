# Anatomical Studio | 13 December 2026

[Open the agent dashboard](delivery/dashboard/index.html) · [Activity and verification](evidence/AS-006.md)

**Destination** · Anyone can turn their own scan into interactive art with a local guide. Build first on Alex’s workstation. Optimize for other computers later.

**Phase** · 0.1 public CT pilot. M1 in progress. **0/5 milestones accepted, 0/3 cases selected, 0/6 scored runs.** No personal data. The synthetic work below gives us an early check for M2.

| Work | Status |
|---|---|
| Project home and decision record | Recorded in local Git and workstation conductor |
| Opus 5.5 | Two technical assignments reviewed and integrated |
| Qwen 35B A3B | Three local CPU assignments reviewed |
| Claude Code session | Closed out AS-006 and did AS-008 to AS-011 while Codex was away. Awaiting Codex review |
| Synthetic geometry | Reopened twice, three deliberate faults rejected |
| CT workflow and local patient guide | Pending |

**AS-005 preflight complete** · [Catalog evidence and workstation inventory](evidence/AS-005.md). Both public sources listed. No individual records or scans retrieved. M1 remains open.

**AS-008 size check complete** · [CT sizes and budget proposal](evidence/AS-008.md). Three scans need at most 1.7 GiB, or 1 GiB with per-scan limits. Software and model weights are about 5 GiB. No scans downloaded.

**Ready for the first download** · [Scan order set in advance](evidence/AS-009.md), with 80 candidates for A and B and 764 for C. [Download safety meter](evidence/AS-010.md) and [scan file checks](evidence/AS-011.md) tested offline. A [draft setup runbook](plan/setup.md) is ready for the software allowance. Nothing has been downloaded or installed.

**Next decision** · Approve the 2 GiB scan download cap with per-scan limits and a 6 GiB software allowance at no cost before downloading scans or installing tools.

Follow [case gates](plan/cases.md). Keep C reserved and calibration outside the score.

**Direction from Alex** · Manage the work, direct Opus for engineering and Qwen for worthwhile small tasks. Keep the guide local, friendly and optional to interact with. Human creative acceptance stays with Alex. One short status on active days plus milestones or blockers.

## Resume without a transcript

1. Read [AGENTS.md](AGENTS.md) and [decisions](plan/decisions.md). Use the workstation-conductor skill. In /home/alex/Projects/workstation-bridge run `.venv/bin/python conductor.py context anatomical-studio` and `.venv/bin/python conductor.py doctor`. Check the live task owner before dispatching anything. Existing unrelated warnings are described in [the kickoff record](evidence/kickoff.md).
2. In /home/alex/Projects/anatomical-studio check `git status -sb`, `git worktree list` and `bash tools/verify.sh`. Both Opus branches (AS-002 and AS-006) are integrated. All worker assignments through AS-007 are reviewed. Do not replay them. AS-006 is committed with evidence, but its ledger entry still waits for Codex to close it. Review notes and a tested patch in private/as006/ move Claude Code ledger tasks from the Codex card to the Opus card. It changes protected checks, so Codex should review it before applying. AS-008 to AS-011 and plan/setup.md are Claude Code work committed on main without Codex review. Their test suites (tools/*_test.py) are not yet in tools/verify.sh. Adding them is Codex's call.
3. Use [the agent runbook](agents/README.md) and local skills only as needed. Read the [full pilot plan](plan/Anatomical-Studio-Plan.md) for acceptance criteria. The [roadmap](plan/Anatomical-Studio-Roadmap.pdf) is the original planning snapshot. Update this page and the ledger before handing off again.

[Calibration render](delivery/calibration/Calibration.png) · [Editable Blender copy](delivery/calibration/Calibration.blend) · [Evidence](evidence/kickoff.md)
