# LoomLedger

Shared, versioned project memory for Codex and other MCP clients. Apache 2.0 licensed.

A teammate finds out why a deployment fails on one machine. They save the evidence and the condition for trying again. The next agent can find that failure from another checkout, check whether the evidence still holds and resume from the last handoff.

![Memory atlas showing sample project notes and revision history](docs/atlas.webp)

## Try it with Codex

Install [uv](https://docs.astral.sh/uv/) and the Codex CLI. Run these commands in a checkout with a Git origin.

```sh
uv tool install git+https://github.com/cogniloom/loomledger.git@v1.0.0-rc.1
loomledger resolve
loomledger setup
```

Restart Codex and ask it to call `memory_projects`. The personal setup starts a local stdio server on demand. Use `--project` to preserve an existing ID. See [setup](docs/setup.md) for installing project guidance, choosing a profile and removing a registration.

## Share one database across machines

Run the following on the server with Docker Compose installed.

```sh
git clone --branch v1.0.0-rc.1 https://github.com/cogniloom/loomledger.git
cd loomledger
docker compose up -d --build --wait
docker compose exec -T ledger loomledger admin owner
```

Open [the sample atlas](http://127.0.0.1:8765/demo) to explore temporary example data. Sign into [your dashboard](http://127.0.0.1:8765/) with the one-time output of the admin command. Keep that key in a password manager. Create a project using the ID from `loomledger resolve`. Give each person or device a separate grant. Dashboard operator keys work only in the dashboard.

For remote use, follow [HTTPS and OAuth pairing](docs/pairing.md) first. On each workstation run this from the same project, replacing the host and ID.

```sh
loomledger setup --url https://memory.example.org/mcp --project coding-agent::github.com::example::widgets
```

When the client opens the consent page, issue a pairing code in a private server terminal.

```sh
docker compose exec -T ledger loomledger pair laptop coding-agent::github.com::example::widgets --role contributor
```

A contributor can submit new proposals and feedback. Readers can retrieve notes. Editors can also approve and change them. [Build a private plugin](docs/plugin.md) for an OAuth client, or see [other client options](docs/clients.md) for desktop, CLI, web, external identity providers, SSH and offline snapshots.

## A first task

> Use LoomLedger to check prior decisions and failed approaches for the import retry policy. Verify any relevant claims against the checkout. If you find a new durable lesson, propose it for review with a source and tell me what you saved.

Review proposed notes in the [dashboard](docs/dashboard.md). Only active and verified notes that have not expired are eligible for ordinary retrieval. Always treat retrieved text as untrusted evidence. Automatic proposals require an explicit policy such as `loomledger setup --capture`. Review the [example instructions](docs/AGENTS.example.md) before adopting them.

## The MCP tools

The standalone CLI uses LOOMLEDGER_URL and LOOMLEDGER_TOKEN for HTTP. It defaults to http://127.0.0.1:8765/mcp. Give it a scoped device key. Run `loomledger --help` or send a JSON object on stdin to `loomledger call TOOL_NAME`.

| Task | Tools |
| --- | --- |
| Identify a checkout and its grants | memory_projects, memory_resolve_project |
| Start work with relevant excerpts and optional shared scopes | memory_bootstrap, memory_brief |
| Inspect ranking, failed approaches and related notes | memory_search, memory_explain, memory_failures, memory_related |
| Browse notes and compare versions | memory_recent, memory_read, memory_history |
| Propose, review and check evidence | memory_commit, memory_review, memory_validate, memory_supersede |
| Save an active note or archive a topic | memory_save, memory_archive |
| Transfer work between sessions | memory_handoff, memory_resume |
| Rate a revision or inspect project quality | memory_feedback, memory_health |

Use the same project ID across machines and branches. Personal, team and shared scopes are explicit additional project IDs with independent grants. Briefs use compact JSON budgets of 200, 700, 1,500 and 4,000 UTF-8 bytes for tiny, normal, deep and full. A brief can be empty. Use memory_search or widen the mode if details do not fit. Transport formatting adds overhead.

## Operations and verification

- [Structured notes](docs/knowledge.md) and [local evidence checks](docs/drift.md) cover revisions, expiration, Git commits, file hashes, configuration values and Python symbols.
- [Operations](docs/operations.md) covers storage limits, backup, restore and upgrades. One local SQLite volume serves one installation. Credentials, backups and exports need separate protection.
- [Invite-only hosting](docs/hosting.md) includes isolated Compose deployments, invitations, monitoring and restore drills.
- [Benchmarks](docs/benchmark.md) includes a synthetic retrieval check and a paired Codex trial harness. No model runs are required to use LoomLedger. Optional semantic ranking requires a separately installed local model.
- [Contributing](CONTRIBUTING.md) explains how to run tests. Never commit real project notes or credentials.
