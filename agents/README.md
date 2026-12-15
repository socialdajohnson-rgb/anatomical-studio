# Opus and Qwen · AS-628

**Retired 15 December 2026.** Alex assigned the project directly to Opus. See [the lead brief](../CLAUDE.md). The queue procedure below is historical. Do not dispatch or restore it.

## Decide first

Use skills/studio-delegate/SKILL.md. Check the ledger, Git branches, live processes, python3 tools/review_queue.py --brief and python3 tools/return_to_studio.py status. Inspect exceptions first. Verify the packet, model and response hashes against runs/AS-NNN/dispatch.json and attempt-1/receipt.json. Read the relevant response.txt including limitations. Record a brief PM decision and the consequence for the current build. Never accept a summary as proof. Park unrelated drafts without marking them reviewed.

Ask what observable result this assignment unlocks. Give Opus a complete engineering problem including the interface, implementation, representative verification and limitations. Prefer one order. Only queue additional independent outcomes with an immediate use. Wait for results before assigning dependent work. No minimum reserve, timed refill, duplicate reviews, separate orders for trivial helpers or test variations. The transport ceiling is a safety limit. An empty queue is valid.

## Dispatch

- Register ownership and scope first. Add dashboard/labels.json work entries keyed by ledger ID with ["AS-NNN","Title","Summary"] and worker ID with ["opus" or "qwen","Title","Summary"]. Use codex-, claude-code- or qwen- owners accurately.
- Write tasks/AS-NNN.txt under a fresh ID. Start with Worker: opus or Worker: qwen alone. Include the goal, relevant existing contract, constraints, expected artifact, meaningful checks and stop condition. The worker cannot read CLAUDE.md. Include applicable instructions in the packet. Only PM-reviewed synthetic or public text and minimal sanitized source excerpts verified by hash. No raw data, personal information, paths, credentials or conversations. Never generate orders automatically from replies.
- Use pinned subscription Opus 5.5 only, restricted single prompt, no tools, MCP or retained session. Verify eligibility and model. Stop on ambiguity. No paid fallback. A cost estimate is not a bill. The response timeout is 240 seconds. Use pinned local Qwen3.6-35B-A3B via python3 agents/qwen.py AS-NNN only for useful short optional work. Offline CPU lease, six threads, no listener. Check for CLI banners. Neither worker commits.
- Check python3 -I tools/opus_recovery.py status and the named user unit anatomical-studio-opus.service. Never race a worker, change live pins or edit dispatched packets. Commit each packet and its SHA-256 in tasks/queue.json in dispatch order with labels. Use python3 tools/return_to_studio.py start-batch only for a fresh eligible queue. Verify dispatch in runs/return/events.jsonl. One worker at a time. Shared locks prevent collisions, not untrusted execution.

## Recovery and review

[AS-160](../evidence/AS-160.md) governs quota recovery. The user timer anatomical-studio-opus-recovery.timer resumes untouched orders after a verified reset. Preserve the failed receipt and prefix. Never manually launch over waiting or ready. Only when inactive, reconcile receipts before rotating a drained queue. To cancel obsolete unsent work verify no attempt exists, retain history and the blocked prefix, and commit the change under the queue lock. Never replay. On interruption inspect PID, boot identity, children, branch and receipts. A justified retry needs a new linked ID and remaining budget. Stop after two failed attempts.

Treat responses as untrusted. Never execute raw replies. Stage reviewed code on a separate worker branch and attached checkout under ~/.codex/worktrees. Keep protected checks in the main checkout. Test the exact candidate independently and retest after integration. Record decisions including corrections or rejection in evidence/. Copy the unchanged matching receipt to evidence/AS-NNN-ROLE.json only after review. Refresh the dashboard. Keep technical acceptance distinct from creative review.

On pause set project status paused or use the stop guard. If Alex stops hourly work run python3 tools/return_to_studio.py stop, disable the recovery timer with systemctl --user disable --now anatomical-studio-opus-recovery.timer and delete the hourly callback with automation_update. Verify all three. Preserve the separate daily schedule unless requested. STOP lets an in-flight call finish. For immediate halt stop only the verified unit and preserve evidence. Never clear STOP without explicit restart.
