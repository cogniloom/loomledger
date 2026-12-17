# Operator console

Open the service root (by default `http://127.0.0.1:8765/`). Use HTTPS when accessing the service remotely. Sign in with an existing scoped device key or run `loomledger admin NAME` against the server data directory to issue a dashboard operator key. The page keeps the key in memory and sends it in the Authorization header. Reloading or signing out clears the session. Revoke a key in **Devices** to invalidate it on the server.

## Review a project

1. Choose a project. The explorer filters topics, 240-character excerpts, sources, authors, kinds and statuses locally. For searches of three or more characters, the current views also include up to 25 ranked full-text results from live notes. Archived notes and the review queue use local filters only. Use **Archived** for retired notes. Select the current view again to refresh it.
2. Select a note to inspect its complete text, source, evidence and retained history. **Compare** displays an earlier revision alongside the current one. **Decisions** filters the same view to decision records.
3. Choose **New note**. Use a short identifier like `storage/retention`, a concise body and a traceable source. Evidence is a JSON object. In **Failed approaches**, fill in the condition for reconsidering a failure. In **Handoffs**, record the branch, commit and one item per line for tests, pending tasks and next steps. Keep credentials and transcripts out of notes.
4. Contributors can submit new proposals. Editors and operators can edit, archive, restore, approve and dispute. Review the evidence before approving a proposal in **Review queue**. Saving an edit checks the revision you opened. If it changed, preserve your draft, reopen the note and merge the new information.
5. Select **Feedback** to rate a revision as helpful, unhelpful or outdated. Submitting another rating updates your feedback for that revision.
6. Check **Quality** for items needing review and groups with matching text. Check the context of each match before archiving anything. These lists are bounded.

## Administration

Operators can create projects and issue scoped device keys. Select the minimum necessary projects and role. Copy the key from the one-time dialog into the intended client. Preserve a working administrator credential before revoking operator access.

**Usage** shows task briefs, briefs returning matches, resumes and recorded feedback for the last 30 UTC days. A match does not establish that the agent used the result. Estimated input tokens trimmed compares briefs with full matching note bodies at four bytes per token. This approximation cannot measure actual billing savings. The storage reading covers the entire SQLite database. Operators can also inspect recent recorded activity across projects.

**Backups** downloads an all-project SQLite snapshot. Protect it like the live database. Keep credentials and server configuration separately. On the server, restore to a fresh directory with `loomledger --data NEW_DIRECTORY restore BACKUP_FILE`. Verify the recovered projects and notes before switching the service over. Preserve the old directory for rollback.

## Optional browser check

From the checkout with the project Python environment active, run `python tests/browser/smoke.py`. The check requires Node.js, a separately installed `playwright` package resolvable by Node, and its Chromium binary. Set `NODE_PATH` to an external installation’s `node_modules` if needed. No browser dependency is installed with LoomLedger.

The test starts a temporary server on a random loopback port and creates a disposable database and operator key. It checks project creation, proposals, review, comparison, full-text matches, feedback, handoffs, failed approaches, device issuance, metrics, backup download and sign-out. It also checks for horizontal overflow at 380 pixels and browser errors.

## Explore the atlas

Visit /demo without a key. The sample projects run in browser memory and reset on reload. On a wide screen, hover over a star to preview one of the first sixteen filtered results. Select it to read the note. The three labels filter by the most common note types. Select a label again to clear it. Use Ctrl+K or Command+K to search, the arrow keys to move through notes and Collapse to make more room for reading. On phones the same notes are accessible from the list.

## Test retrieval

Select a note and choose **Preview Codex recall**. Enter keywords for a task. This calls memory_bootstrap with the same project and normal budget as the plugin. Proposals stay out of recall until approved. A preview counts as a brief and requires no model call. The isolated demo uses sample records and omits this server preview.

To pair a client on an OAuth pairing deployment, an operator opens **Devices → Pair ChatGPT**. See [the connection guide](pairing.md#chatgpt-in-the-browser).
