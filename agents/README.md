# Running bounded work orders

Read the project charter and current assignment. These launchers are supervised one-shot processes. No resident service, API key, shared model chat or watcher is required.

1. Check the ledger, open branches, processes and outstanding attempts. Give one new ID to a reviewed task. Save a compact text packet under tasks/AS-NNN.txt, beginning with exactly `Worker: opus` or `Worker: qwen` on its own line. Commit that packet. The earlier AS-002 and AS-003 predate this header and are closed.
2. Include purpose, permitted synthetic inputs, interface, acceptance, exclusions and return format. Include only needed knowledge from skills/. Keep private files, personal information, credentials, filenames, other repositories and conversation histories out. Check the text yourself before calling a model.
3. From the repo, invoke either `python3 agents/opus.py AS-NNN` or `python3 agents/qwen.py AS-NNN`, replacing NNN with the actual number. The current role must match the committed packet. Read runs/AS-NNN/dispatch.json, the attempt's receipt.json and response.txt. A receipt marked review means output awaits verification. A local CLI banner or truncated echo may precede a Qwen response. Check content, not exit code alone.
4. An interrupted launch leaves a record. Locate the manager PID, boot identity, child process and branch. Check for work already returned. Never remove a record to force a retry. If retry is warranted, link a new order to the original with the remaining time limit. Codex enforces the task-wide limit across IDs.
5. Review any implementation as untrusted source. Place only reviewed files on a separate worker branch and attached checkout under ~/.codex/worktrees. Keep protected checks in the main checkout. Compare response hash, test the submitted commit, integrate and retest. Save condensed evidence under evidence/ and update the conductor once.

## Routing and controls

- Opus uses the locally installed Claude Code CLI. Restricted, no tools or MCP, single prompt over stdin, no saved conversational session. It returns source text and cannot commit the candidate. The manager handles Git. The CLI checks first-party subscription status before dispatch and records the model. A reported API-equivalent estimate is not an invoice. The launcher cannot enforce account overage settings. No purchasing extra credits or switching to paid APIs. If subscription eligibility is unclear, pause that call. One launcher call has a 240-second response timeout.
- Qwen runs the existing H03 GGUF with a pinned llama-cli, one task, offline CPU-only, six threads and no listener. It neither uses nor reconfigures Ollama or AQL. It takes a local-cpu lease. The first CPU tests showed a CUDA initialization warning with CUDA intentionally hidden. Include the roughly 11-second weight check in planning. Batch similar tasks. This is a separate inference profile from AQL’s mixed GPU tests.
- A cooperative process lock protects both roles and a persistent folder prevents replay. This is project coordination, not an OS sandbox. The manager reviews content, checks spend, and approves writes. The first assignment has a 45-minute, two-attempt management ceiling. Stop repeating unsuccessful work.
- The tested Opus response predates the shared lock. The final guard was exercised with a live Qwen call and local replay, identity and interruption tests. Verify the next live Opus packet before extending automation.

## What Alex sees

In dashboard/labels.json add a work entry for each ledger task keyed by the ledger ID with `["AS-NNN", "Short title", "Short summary"]`. Add a worker entry keyed by the work order AS-NNN with `["opus" or "qwen", "Short title", "Short summary"]`. Use distinct worker IDs. Keep titles understandable on their own. Unknown jobs have generic titles.

The guarded launchers publish local status at start, every ten seconds while running and when the worker returns. Verify the exact response hash against the receipt and review the work. After review, record any rejections or corrections in the summary and evidence and copy the unchanged matching receipt to `evidence/AS-NNN-ROLE.json`. Run `python3 tools/studio.py refresh`. Reviewed means the PM checked the result. Creative acceptance and pilot milestones are tracked separately.
