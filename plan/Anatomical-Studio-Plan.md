# Anatomical Studio | Product vision and delivery plan

**13 December 2026 · Direction agreed · Engineering pilot in planning**

Anatomical Studio will help someone turn their own CT scan into an interactive work of art on their computer. A local guide will walk them through choosing files, making a model, exploring it and saving a render. A person should be able to enjoy the result without learning Blender, reading a scan or writing a prompt.

**The creative standard.** Preserve the proportions, orientation and relationships of the shapes estimated from the scan. Spend our creative effort on lighting, materials, color, composition, motion and smooth interaction. Every style is reversible. Show limitations in plain language. The product is for recreation. It offers no medical interpretation, health assessment or clinical measurements.

**Project decision.** The on-device language model and interactive viewer are required for the finished experience. The first engineering pilot remains three public cases run twice each. A successful pilot gives us a working engine. The product is ready only when a first-time user can also complete the creative journey privately.

## The experience we are designing

| Step | What the person sees | What the studio does |
|---|---|---|
| 1. Start | **Try a sample** or **Choose a folder on this device** | Offer a practice run. Explain local processing, what gets saved and how to clear it. Leave original files untouched. |
| 2. Choose | “I found two sets of images. Here are previews.” | Group compatible files locally. Show clear choices and a recommended technical match where unambiguous. Never mix people or series. Offer a way back. |
| 3. Create | **Make my model** with a progress display and **Cancel** | Build a first view with sensible defaults. Report actual processing stages. If interrupted, offer to resume from a verified local checkpoint. |
| 4. Play | “Try turning the model. You can also ask me to show just the kidneys.” | Let people rotate, zoom, isolate, hide and reset. Provide visible controls alongside conversation. Start with a gentle illustrated view. |
| 5. Style | “Make it look like sea glass and turn it slowly.” | Preview color, translucency, lighting and camera motion on a display copy. Offer **Keep**, **Undo** and **Original view**. |
| 6. Save | **Save picture**, **Save turntable** or **Save project** | Preview the result and local destination. Explain which files allow later editing. Keep sharing outside the workflow. Offer to clear temporary work. |

**When something goes wrong.** A failed reconstruction should never sound like a finding about the person. For example, “I couldn’t draw that part from this set of images. We can keep the current view or try a different folder.” Avoid guessing why anatomy is absent. If someone asks whether a scan looks normal, the guide explains that it can help with the artwork and cannot assess health.

## Two different jobs for local AI

**During development** Codex manages the work. Opus 5.5 implements technical assignments. Local Qwen 35B A3B helps with selected, verified tasks when it saves time. Only public or synthetic examples enter the development process.

**In the finished studio** the local language model is the guide. It receives the user’s request, the current step, available view controls and plain status codes. The application keeps the scan itself, file paths, identifying tags, screenshots and raw logs out of the guide’s routine context. It runs the reconstruction and rendering tools locally. The guide may request only actions the app exposes, such as showing a structure or previewing a material. The app validates each request against the current project. Saving or clearing files requires an explicit user action.

The 35B development model is one candidate for the guide. Compare it with a smaller local model on representative hardware before choosing. Test response times while making a model and rendering. Keep controls responsive when the guide is busy. If it fails, offer built-in step-by-step help, preserve the project and never switch to a remote model.

## Release sequence

| Stage | Deliverable | Evidence required to move on |
|---|---|---|
| **0.1 · Reliable reconstruction** | Public CT files to editable scenes | Three cases, two runs each, same locked workflow. Document the local processing steps, available actions and recoverable errors for the future guide. |
| **0.2 · Guided creative experience** | An integrated local guide and interactive 3D studio using public samples | A person can go from folder to saved artwork using conversation or visible controls. Demonstrate undo, an incomplete input, recovery and loss of the guide. |
| **0.3 · Privacy and ease of use** | Offline application on the intended device class | Pass the privacy and usability checks below with public and synthetic data. Review results with Alex before personal data is introduced. |
| **1.0 · Personal studio** | Guided, recreational use of supported personal CT files | After separate authorization, verify a private local session, reopen a saved project, confirm storage controls and obtain Alex’s creative acceptance. |

### How we will know the studio is ready

- **Private by design.** Package required models and assets before import. Require no external account or network connection for a session. Keep patient data and derived work out of development agents, cloud inference, feedback systems, telemetry and project-management records. Use an app-controlled local workspace outside synced folders. Explain the destination before exporting.
- **Test the whole application.** Using synthetic identifiers, run offline from import through export and reopening. Also monitor for attempted external connections during processing, errors and restart. Check local databases, caches, logs, crash reports, output names, embedded metadata and visible text. Test cleanup after cancellation and crashes, including preservation of originals. A failed check blocks personal import.
- **Easy on the first try.** Proposed test with five first-time users on public samples. Aim for at least four to reach a saved render without coaching, and all five to understand where their work is saved. Record points of confusion and time to first interactive view. Treat this as a small usability test.
- **Faithful and beautiful.** Compare the scan-derived scene and the styled result. Verify orientation, placement, scale and unchanged underlying geometry. Flag incomplete shapes, never invent missing anatomy and allow a one-click reset. Alex judges artistic quality, fluid interaction and ease of use. Keep clinical scoring outside the product goal.

The privacy checks cover how [3D Slicer stores imported files and metadata](https://slicer.readthedocs.io/en/latest/user_guide/modules/dicom.html), [TotalSegmentator usage statistics](https://github.com/wasserth/TotalSegmentator#other) and [identifying text embedded in image pixels](https://dicom.nema.org/medical/dicom/current/output/chtml/part15/sect_E.3.html). These are design requirements. No patient workflow has been tested.

---

## 0.1 | Public engineering pilot

**What we are proving.** One command with a different case ID should produce an editable Blender scene for each public case. The pilot exposes development tools to the team. The finished studio keeps those tools behind simple controls.

**Finish line.** Three public scans from different people. Two clean runs of each scan. One fixed workflow, three separately selectable structures per case and no hand repairs used to make a scored run pass. Development runs do not count. The pilot tests repeatability on this workstation. Technical tolerances apply to the reconstruction and file transfer.

### The project at a glance

| Milestone | What Alex gets to see | What closes it | Status |
|---|---|---|---|
| 1. Confirm pilot readiness | A short scope, case list and limits | One project home, verified Opus access, three eligible cases, written checks and a resource budget. Qwen support for development is optional | Proposed |
| 2. Prove we can restart | A known test object in Blender | Recover the Opus change exactly once, pass correct geometry, reject bad geometry and missing evidence | Waiting for 1 |
| 3. Build on A and B | Two development scenes with scan overlays | One command works for both. Record the exact versions, settings and checks before using C. List the stages, controls and errors the guide will need | Waiting for 2 |
| 4. Repeat all three | A comparison report with six run records | A, B and C each pass twice on the same frozen version. All nine structure comparisons pass | Waiting for 3 |
| 5. Inspect the results | Three editable scenes, one turntable, overlays and rerun guide | Reopen all six scenes, verify the delivery and record Alex’s usability decision and any pending anatomy reviews | Waiting for 4 |

**How the scan becomes a scene.** 3D Slicer loads one CT series. TotalSegmentator predicts the outlines of each structure. The workflow saves editable masks in `.seg.nrrd` format and separate OBJ meshes in the same physical frame. Blender creates an editable scene with materials on display copies. Python repeats these steps. I will keep any manual corrections outside the scored workflow.

**Next action for Codex at kickoff.** Confirm the existing project location and ownership before creating anything. Reconcile the two handoffs and any current charter, material records and prior runs. Identify the first real access, cost or data constraint. Return a scoped work order.

### Case tracker

| Case | Purpose | Run 1 | Run 2 | Comparison | Human review |
|---|---|---|---|---|---|
| A | Develop the simplest complete case | Pending | Pending | Pending | Pending |
| B | Check a different acquisition or slice spacing | Pending | Pending | Pending | Pending |
| C | First processed after the workflow is locked | Pending | Pending | Pending | Pending |

Deliver the first verified scene from each pair with the matching overlays and keep both original runs for inspection. The single turntable will show case A.

The starting count is **0/5 milestones, 0/3 reproduced cases, 0/6 verified runs**. A case counts once both clean runs and their comparison pass. This table is a proposal. During execution I will generate the current view from the project records so Alex never needs to maintain it.

## Development team

| Owner | Assignment | Authority |
|---|---|---|
| Alex | Decide what matters, set limits and judge the delivered experience | Approve scope changes, spending, private data, external release and destructive actions |
| Codex, project manager | Plan, issue work, check results, integrate changes, manage resources and report progress | Own the queue and technical acceptance against the agreed checks. Escalate decisions that change the agreement |
| Opus 5.5 in Claude Code | Build and debug ingestion, segmentation automation, mesh export, Blender assembly and rerun scripts | Work on one bounded change per attempt. Challenge flawed assumptions with evidence. Return the commit and results |
| Local Qwen 35B A3B | Propose display material settings from a supplied palette or extract likely failure lines from a short, sanitized test log | Supply a small, checkable draft. No authority over code integration, task state, anatomy or final review |
| Local scripts | Run checks, calculate measurements, hash files and assemble the status view | Apply fixed rules. Report missing information explicitly |

**How I will use Qwen.** I propose the Qwen3.6-35B-A3B profile tested as H03 in your Agent Qualification Lab (AQL). In the local P4 report it passed three repeats each of a synthetic log task and a material task. All three evidence-handoff attempts were blocked. Those repeats covered one variant per task. I will keep handoffs and acceptance with Codex.

Use a script for exact transformations. I will use a local runner to give Qwen only the relevant palette or sanitized log excerpts, then check its reply against the source. Send Qwen a small batch only if its output is easy to verify, the GPU is free and the main job can continue without it. Compare the first three useful batches with doing the same work directly. Include load time, review and repairs. Drop a use case if it saves no time or delays a required job. Skip Qwen if it is offline. Keep AQL experiments, rendering, CT processing and local inference from competing for the same GPU.

## The project tree

This is a proposed layout within the existing project. Map it to files already in place. Keep large scan data outside source control. Patient sessions stay on the user’s device, separate from this development tree and ledger.

```text
Anatomical Studio
├── START_HERE.md            Current goal, verified progress, blocker and next action
├── plan/
│   ├── scope.md             Deliverables, acceptance rules and limits
│   ├── decisions.md         What changed, who agreed and why
│   └── later.md             Ideas outside this release
├── cases/                   Public source references, rights and checksums
├── pipeline/                Import → masks → meshes → Blender
├── studio/                  Planned local interface for release 0.2
│   ├── guide/               Local conversation and approved actions
│   ├── viewer/              Explore, style, undo and render
│   └── sessions/            Storage controls and recovery logic
├── checks/                  Geometry, privacy, recovery and usability tests
├── runs/<case>/<run>/       Public pilot logs, settings, results and comparisons
├── reviews/                 Per-structure observations and separate corrections
└── delivery/                Scenes, previews, short QA report and rerun guide
```

**What survives a lost conversation.** Git stores the agreed plan, decisions, code and test versions. The existing workstation conductor records the current task, owner, attempts, budget references and evidence locations. A small per-attempt record holds details the ledger lacks. Each run folder keeps original outputs with checksums. Codex generates the front page from those records after each accepted change or interruption. A separate verified backup would be needed for disk loss.

### The handoff that proves it works

1. **Assign.** I record a task ID, attempt ID, branch, starting commit, allowed files, inputs, time and cost limits, tests, owner and stop rule before dispatch. A fresh agent receives that brief and the relevant evidence. Alex does not relay messages between agents.
2. **Build.** I use a supervised Claude Code invocation for the requested Opus version in a separate working copy. I verify model identity and billing first. I check access restrictions separately from Git isolation. The worker must be unable to rewrite the acceptance tests or official results. It returns the commit, commands, changed files, observed failures and limitations.
3. **Check.** I inspect the diff and run protected checks against the exact candidate in a clean copy. If integration changes the tested tree, I rerun the checks. After a failure I return the smallest reproducible example. After two failed attempts I stop retries and investigate before spending more.
4. **Record.** I link the accepted revision, evidence, measured cost or unknowns, pending reviews and exact next action. A stale checkpoint or missing file blocks acceptance. I preserve prior attempts.
5. **Resume.** With an empty conversation, I read the scope and latest record, compare Git and the run folder, verify the evidence and check for a live worker before dispatch. If a worker is still active, I observe it. If the commit exists, I check it before starting more work. I preserve unfinished edits and investigate uncertain ownership.

**First technical work order for Opus.** Build the export and Blender import path for an asymmetric synthetic object with labeled left and right landmarks in known millimetres. Return one commit, a scene and measured coordinates. I will withhold a mirrored copy and a wrong-scale copy from the worker’s test set. I will interrupt the handoff after the commit but before the ledger update, resume with a clean conversation and verify that both defects and a missing evidence file prevent acceptance. The correct change must advance the queue exactly once.

**Continuity in stages.** Start with supervised work and a tested restart. Consider a small local runner only after the manual handoff works. Before unattended use, prove single-worker enforcement, timeouts, cancellation, quota handling, recovery and a hard stop at the agreed boundary. Without an active session or a separately enabled runner, saved state waits for the next session.

## What qualifies as a pass

### Select the cases before development

- Select three distinct, de-identified public CT studies in DICOM, the scan format the workflow needs to ingest. Require full coverage of both kidneys and the spleen in every case. Include at least one complete chest, abdomen and pelvis series. Confirm coverage, series integrity, usage terms and source checksums before locking the list. Record any exclusion before development. Do not substitute an easier case after a failure.
- A candidate source for abdominal cases is [TCIA C4KC-KiTS](https://www.cancerimagingarchive.net/collection/c4kc-kits/). Verify the exact series and avoid previously used development subjects. Its published annotations do not establish accuracy for all three structures. The complete chest, abdomen and pelvis series still needs selection.
- Use the [Slicer Panoramix tutorial](https://github.com/lassoan/SlicerTotalSegmentator#tutorial) to check integration only. Keep personal scans and their derivatives out of the pilot and all cloud prompts. Keep the prior AQL kidney trial and all synthetic controls separate from the six scored runs. C is reserved from our development work. Any overlap with a model’s training data remains a separate concern.

### Use the same checks on every case

| Check | Proposed rule |
|---|---|
| Inputs | Same source checksum within each pair. Same code revision, software, weights, device settings and processing options across the six runs. Use a new process and empty output folder each time. No reuse of previous masks or meshes. |
| Source to model | Record the scan coordinate frame, units and transforms. Verify the intended series, left and right labels, three nonempty masks and three separately selectable meshes. Reject mixed or incomplete series. |
| Transfer into Blender | Compare the known test landmarks and raw mesh bounds before and after import in a common physical frame. Maximum displacement of each test landmark and each bounding face is 0.5 mm. Reject any side swap or reflection. |
| Repeatability | For each structure, compare masks on the same scan grid. Use at least 0.999 Dice overlap, where 1 is identical. Require all six bounding faces of each raw mesh to agree within 0.5 mm across its two runs. Report the worst difference and keep raw values. |
| Inspection | Preserve the scan, editable masks, three-plane overlays, raw meshes and transforms. Reopen each scene and confirm names, visibility controls and placement. Record elapsed time, peak GPU memory, versions, warnings and manual steps. |
| Human review | For each case and structure, record pending, reviewed or correction needed. Flag clipping, missing anatomy and uncertain boundaries. Save corrections separately. Keep unreviewed outputs provisional. Never fill missing anatomy with an invented surface. |

The proposed tolerances measure engineering consistency. Comparing a prediction with itself cannot establish whether its anatomy is correct. Agree the limits before scored runs. A reproducible defect is still a defect and must appear in the report. A known geometry error blocks release.

If code or settings change after the freeze, retain the failed attempt and repeat the six runs under a new version. If C influenced a repair, mark it as exposed and report that an additional fresh case would be needed for a new unseen-case claim. Any extra case goes through scope review.

## How we stay on course

**One active milestone, one primary implementation task, one next action.** I keep a dated list of new ideas. If a request would change the current release, I explain its value, cost and which existing commitment would move. Alex chooses whether to trade scope, extend the budget or defer it.

**Daily during active work.** Plan one brief update in this chat at 5 p.m. Pacific on active days, with immediate updates for milestones and material blockers. An active day includes work on a task, a run or a review. If work starts after 5 p.m., send the summary at session close. A milestone message covering the daily summary counts for that day. Stop daily reports when paused or delivered. This is a proposed cadence. No reminder or background worker is enabled by this plan.

> **Goal** · Reproduce three public CT cases twice each.  
> **Position** · Planning, 0/5 milestones, 0/3 cases, 0/6 runs.  
> **Evidence** · No scored runs. Anatomical review pending.  
> **Next** · Confirm the existing project home, access and case eligibility.  
> **Decision** · Product direction agreed. No creative decision needed for the first check.  

At every session boundary I refresh the same status and record the next step. Each milestone includes a link to the evidence, a preview when available, remaining risks, resource use and an updated forecast. A blocker report names the impact, what can still proceed and my recommended decision. I track Alex’s time, cost, retries and time saved by delegation.

**Proposed first work limit.** Use existing subscriptions only, with zero additional paid usage and no paid fallback. Verify billing before agent calls. Time-box the first Opus assignment to 45 minutes total across at most two attempts. Set storage, download and GPU limits at kickoff. Reforecast after the first handoff and the first measured case. If a required dependency is unavailable, keep independent work moving and report what cannot proceed.

**Outside the present scope.** MRI, model training, wider scan coverage and unattended development each require a separate decision. Medical analysis and clinical claims are excluded. Use annotated cases where useful to catch visual errors. Keep the focus on a faithful, enjoyable and private artistic experience.

## Planning evidence

- The earlier Blender Qwen prototype tested previewing an edit, waiting for approval and rejecting an unsupported action. Reuse that interaction pattern where helpful. Its saved test is development evidence only. The new patient experience still needs its own privacy, interaction and recovery tests.

- The workstation conductor’s local documentation and a read-only snapshot confirm an existing task ledger. Anatomical Studio had no registration under that name. The snapshot passed database integrity and reported older asset, task and GPU lease warnings. Confirm current ownership before using shared resources. Leave unrelated records alone.
- The local AQL profile record (`evidence/p3/shortlist-lock.json`) and P4 qualification report (`reports/p4/qualification.md`) identify the proposed Qwen model and its limited task evidence. Claude Code and the local model file were present. Authenticated Opus 5.5 access, billing, local inference readiness and the combined workflow have yet to be tested.
- [Claude Code CLI reference](https://code.claude.com/docs/en/cli-reference) describes model selection and structured responses. [Slicer coordinates](https://slicer.readthedocs.io/en/latest/user_guide/coordinate_systems.html) explain the scan conventions to check during export. [TotalSegmentator documentation](https://github.com/wasserth/TotalSegmentator) describes the segmentation tasks and usage statistics setting.
