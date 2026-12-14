# Anatomical Studio
Start with [the current handoff](START_HERE.md). This is the private development checkout for a recreational local CT art studio. Clinical use is excluded. See [the project decisions](plan/decisions.md) for scope.

## [Agent dashboard](delivery/dashboard/index.html)

Open the link in a local browser and bookmark the page. Select Codex, Opus or Qwen to see the assignment and review details. The activity log can be filtered by agent, result and task ID. The pilot panel shows what comes next.

The page checks its adjacent studio-feed.js every ten seconds while visible. It uses no server, browser extension or model calls. Keep the two files together. A saved copy without the feed shows the last snapshot and a warning. Direct sessions report changes through the ledger. A delegated worker without a fresh signal for 35 seconds or a claimed ledger task unchanged for 30 minutes becomes unconfirmed. It tracks this project's reported assignments only.

To rebuild the local page after a checkout, run `python3 tools/studio.py refresh` from the repository. The ledger and local run records live outside Git. On a different workstation some history may be unavailable. See [the reporting instructions](AGENTS.md).
