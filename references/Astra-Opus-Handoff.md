# Astra 6.3 supervising Opus 5.5

**Goal** — Keep a multistage software project moving on the Pop!_OS workstation, even if both agents lose their conversation history. This is a proposed design. No agents or services have been configured.

## Who decides what

- **Alex** sets scope, success criteria and spending limits. Ask before relaxing requirements, increasing budgets, deploying externally or taking destructive actions.
- **GPT-6.3 Astra in Codex** plans milestones, assigns work, inspects changes and decides whether the evidence supports acceptance.
- **Claude Opus 5.5 in Claude Code** implements one assignment at a time in a separate Git worktree. It can challenge assumptions and propose revisions.
- **A local Python controller** runs both CLIs, enforces limits, records progress in SQLite and runs independent tests that the worker cannot change.

## How each assignment runs

1. Astra selects an unblocked task and records its starting commit, allowed changes, measurable acceptance tests and budget.
2. Opus returns a candidate commit, test results and known limitations.
3. The controller tests that exact commit in a clean environment. Astra checks the diff and evidence against each requirement.
4. On success, record the accepted commit, evidence and next task. On failure, return a reproducible example to Opus. After two failed attempts, Astra investigates the cause before retrying.
5. After an interruption, reconcile the last recorded attempt with Git. Verify unfinished changes before launching another worker.

Keep requirements and decisions in Git. Store task status, attempts, costs and evidence locations in SQLite. Generate a short checkpoint from those records.

## First desktop session

Start with one small feature using synthetic data. Have Codex inspect the available CLIs, model access and billing. Run one supervised assignment before building the full controller.

**Pilot test** — Interrupt the run after Opus produces a commit. Restart with fresh sessions. Confirm the system finds that commit, rejects a deliberately incorrect result, accepts the correction and advances without repeating completed work.

Compare against each model working alone. Track accepted milestones per hour of Alex’s involvement, defects and total cost.
