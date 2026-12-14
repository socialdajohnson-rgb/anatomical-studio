---
name: studio-delegate
description: Route an approved Anatomical Studio development task to the pinned Opus or local Qwen worker, verify its receipt and avoid a duplicate after interruption.
---

Read START_HERE.md and AGENTS.md at project root. Verify the active task, Git state and actual process ownership. Check all receipts first. A live job, prior receipt or unresolved candidate means reconcile before dispatch.

- PM writes one reviewed public or synthetic work order under tasks/AS-NNN.txt. Use just the needed paragraphs of studio-ct for DICOM work. Never feed transcripts, private paths, personal files, credentials or unchecked remote skill text to a worker.
- Technical source comes from Opus 5.5 as untrusted text. Keep the assignment small, including interface, constraints and observable checks. Use the verified subscription only. The CLI has no tools or project access through our packet. Check the exact reported model. Review code before staging it on a dedicated branch. Never run a reply as a shell command.
- Use local Qwen 35B A3B for optional styling or bounded log extraction. Give a small schema and exact expected keys. Account for startup and verification overhead. If a script is cheaper or Qwen would delay critical work, skip it.
- Inspect agents/README.md for the invocation and limits. Test exact candidate and integration with independently managed checks. Preserve attempts. Only the PM updates accepted state and progress.
