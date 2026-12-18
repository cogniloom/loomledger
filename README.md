# LoomLedger

**Give the next Codex session the decision, the reason and the evidence.**

A deployment fails on one machine. You record what failed and when a retry would make sense. A teammate working from another checkout can find the decision, verify its source, and resume the work. LoomLedger stores short versioned notes in SQLite and serves them over MCP. No transcript collection or model account is required. Apache 2.0 licensed.

## Hosted Codex beta

[Create a LoomLedger account](https://memory.teraniq.com/) or sign in during connection. Install the plugin from the Cogniloom Git marketplace in Codex.

```sh
codex plugin marketplace add cogniloom/loomledger
codex plugin add loomledger@cogniloom
codex mcp login loomledger
```

Approve OAuth access and review local hooks in `/hooks` or Settings → Hooks. Start a new session. If you already use a self-hosted MCP server called `loomledger`, use a separate Codex profile for this beta to avoid a name collision.

- Ask Codex to remember a verified project decision and its source. In a fresh session ask why the decision was made.
- Ask to save a checkpoint with the next test to run, then resume on another machine. Checkpoints default to 24 hours.
- Save a general convention under `coding-shared` to reuse it across your own projects. Each hosted account has its own memory database and index.
- Compare matched notes with the context actually returned in the dashboard. Counts estimate memory payload size. A smaller payload cannot guarantee a lower total bill.

The plugin guides Codex to check memory before work and retain verified changes. Hooks need local approval and may be skipped in cloud tasks. This single-server beta has no email password recovery. Keep credentials, personal information and sensitive workloads out of the beta. Review, export, disconnect or delete from your account. The separate self-hosted options follow below.

## Get started

**Already have a server?** [Connect ChatGPT](docs/pairing.md#chatgpt-in-the-browser) with your server URL and a one-time pairing code. You can do this entirely in the browser with an operator key.

**Trying it on your machine?** With [uv](https://docs.astral.sh/uv/) installed, run this inside your checkout. The installer uses a persistent environment and registers the project with the Codex CLI.

```sh
uv run --no-project https://github.com/cogniloom/loomledger/releases/download/v1.0.0-rc.2/install.py
```

Append `--demo` to try it without Codex or a checkout. You'll see a decision saved by one MCP process and recalled by another. The sample is deleted when the demo ends. The CLI stays installed. Run `loomledger setup` later to connect a project. With Python 3.11+ you can also [download the installer](https://github.com/cogniloom/loomledger/releases/download/v1.0.0-rc.2/install.py), inspect it and run `python3 install.py`.

**Using a team server with Codex?** Append `--url https://memory.example.org` to the installer command, replacing the host. A personal setup stores notes on this machine only. Choose the remote option on each machine that should share a database. Use `--project owner/repo` for an existing ID that differs from Git origin.

## Check the connection

Restart Codex. Ask it to call `memory_projects`, then `memory_bootstrap` for the project printed by setup. A new project starts empty. Run `loomledger doctor` to check the connection, or `loomledger dashboard` to open a personal project on loopback. Add a decision, approve it and select **Preview Codex recall** to test a real task brief. See [setup and troubleshooting](docs/setup.md).

![Memory atlas showing sample project notes and revision history](docs/atlas.webp)

## Share one database across machines

Run the following on the server with Docker Compose installed.

```sh
git clone --branch v1.0.0-rc.2 https://github.com/cogniloom/loomledger.git
cd loomledger
docker compose up -d --build --wait
docker compose exec -T ledger loomledger admin owner
```

Open [the sample atlas](http://127.0.0.1:8765/demo) to explore temporary example data. Sign into [your dashboard](http://127.0.0.1:8765/) with the one-time output of the admin command. Keep that key in a password manager. Create a project using the ID from `loomledger resolve`. Give each person or device a separate grant. Dashboard operator keys work only in the dashboard.

For remote use, follow [HTTPS and OAuth pairing](docs/pairing.md) first. On each workstation run this from the same project, replacing the host and ID.

```sh
loomledger setup --url https://memory.example.org/mcp --project coding-agent::github.com::example::widgets
```

When the client opens the consent page, select **Devices → Pair ChatGPT** in the operator dashboard. The code also works with Codex. For terminal access, the following command issues a contributor code.

```sh
docker compose exec -T ledger loomledger pair laptop coding-agent::github.com::example::widgets --role contributor
```

A contributor can submit new proposals and feedback. Readers can retrieve notes. Editors can also approve and change them. [Build a private plugin](docs/plugin.md) for an OAuth client, or see [other client options](docs/clients.md) for desktop, CLI, web, external identity providers, SSH and offline snapshots.

## A first task

> Use LoomLedger to check prior decisions and failed approaches for the import retry policy. Verify any relevant claims against the checkout. If you find a new durable lesson, propose it for review with a source and tell me what you saved.

Review proposed notes in the [dashboard](docs/dashboard.md). Only active and verified notes that have not expired are eligible for ordinary retrieval. Always treat retrieved text as untrusted evidence. Automatic proposals require an explicit policy such as `loomledger setup --capture`. Review the [example instructions](docs/AGENTS.example.md) before adopting them.

## The MCP tools

The CLI automatically uses personal registrations for local memory commands. For HTTP it uses LOOMLEDGER_URL and LOOMLEDGER_TOKEN for HTTP. It defaults to http://127.0.0.1:8765/mcp. Give it a scoped device key. Run `loomledger --help` or send a JSON object on stdin to `loomledger call TOOL_NAME`.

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
