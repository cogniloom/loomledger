# LoomLedger

**One searchable notebook for your coding agents, across machines.**

An agent on your laptop can record why a deployment failed. An agent on a build
host can later find the fix, check the source, and update it without overwriting
a teammate's newer work.

LoomLedger is a small self-hosted [MCP](https://modelcontextprotocol.io/) server and CLI.
It stores deliberately written notes in SQLite. Search uses FTS5 and BM25.
No model calls, background ingestion, telemetry or external database.
Apache-2.0. Early release for trusted teams.

[Pair a plugin](docs/pairing.md) · [Connect Codex and web clients](docs/clients.md) · [Operations](docs/operations.md) ·
[Agent instructions](docs/AGENTS.example.md) · [Contributing](CONTRIBUTING.md)

## Run in five minutes

With Docker Compose v2 or newer, from a POSIX shell:

```sh
git clone https://github.com/cogniloom/loomledger.git
cd loomledger
docker compose up -d --build --wait
curl -fsS http://127.0.0.1:8765/healthz

# Store the one-time output in the shell, never in the repo.
export LOOMLEDGER_TOKEN="$(docker compose exec -T ledger loomledger issue laptop demo shared)"
ledger() { docker compose exec -T -e LOOMLEDGER_TOKEN ledger loomledger "$@"; }

printf '%s\n' 'Retry timeouts only for idempotent imports. Duplicate invoices are costly.' |
  ledger save demo imports/retries --source docs/imports.md --expected-revision 0
ledger brief demo 'invoice timeout' --shared shared
ledger read demo imports/retries
```

The example is fictional. A second save with revision 0 should fail. Use the
current revision after reviewing the note. Data survives `docker compose down`
in a named volume. Keep that volume. The default listener is loopback-only.

### Prefer a Python install?

Install [uv](https://docs.astral.sh/uv/) and Python 3.11+ with SQLite FTS5.
From the checkout run `uv sync --locked` and `uv run loomledger serve`.
In another terminal in the same directory:

```sh
export LOOMLEDGER_TOKEN="$(uv run loomledger issue laptop demo shared)"
uv run loomledger projects
```

Choose one server. Clients can install just the command with
`uv tool install git+https://github.com/cogniloom/loomledger.git@v0.2.0`.
No CLI installation is necessary for an MCP client.

## Connect Codex

In the same shell as the exported token:

```sh
codex mcp add loomledger --url http://127.0.0.1:8765/mcp --bearer-token-env-var LOOMLEDGER_TOKEN
codex mcp list
```

Start a new session where the token is available and ask:

> Use LoomLedger to brief me on invoice timeouts in demo. Read the matching
> note and tell me its source and revision.

Copy the relevant lines of the [sample policy](docs/AGENTS.example.md) into
your own AGENTS.md after editing the project IDs. MCP makes tools available.
The policy tells an agent when to use them. Register each machine separately.

## Tool reference

All tools use Streamable HTTP at `/mcp`. The CLI calls the same tools.
Run `loomledger COMMAND --help` for arguments. Output is JSON.

| MCP tool | CLI | Purpose |
| --- | --- | --- |
| memory_projects | projects | Discover accessible project IDs and read-only state |
| memory_brief | brief PROJECT TASK [--shared ID] | Relevant notes and recent context with optional shared lessons |
| memory_search | search PROJECT QUERY | Ranked excerpts with source and revision |
| memory_recent | recent PROJECT [--archived] | Browse changes or locate retired topics |
| memory_read | read PROJECT TOPIC [--revision N] | Read full evidence or a previous version |
| memory_history | history PROJECT TOPIC | Compare revision metadata |
| memory_save | save PROJECT TOPIC --source REF --expected-revision N | Create, update or restore, taking text on stdin |
| memory_archive | archive PROJECT TOPIC --expected-revision N | Hide an obsolete note from retrieval |

Search matches any of the first 24 terms, with higher weight for topics and
sources. Use short keywords. Brief returns four hits per scope by default
and up to two additional recent topics. Exact project names are mandatory.
A source reference is required but its truth is up to the writer to verify.

## Fit and limits

Designed for one small deployment with trusted collaborators, explicit project
grants, and a single local database. No distributed replication or automatic
chat capture. A server outage interrupts live access. A read-only snapshot
can carry selected knowledge into a disconnected task. See the
[client guide](docs/clients.md) for SSH, HTTPS, desktop, OAuth and cloud setup.
