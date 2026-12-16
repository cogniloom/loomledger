# Connect a checkout to Codex

Install LoomLedger in a persistent Python environment and put the Codex CLI on PATH. Run in the checkout.

```sh
loomledger setup
```

The default derives the project from Git origin. Use `--project owner/repo` for an existing identifier or a directory without a remote. The installer checks a real MCP handshake, tool discovery and the project grant before registering a personal stdio server with Codex. Codex launches it on demand using the installing Python interpreter. Keep that environment installed. SQLite data persists in `~/.local/share/loomledger/memory.db`. To change that location pass `--home` with a private directory outside the checkout. No listener or API key is needed. The local OS account has editor access.

Codex registrations apply across workspaces. Only connect projects you trust this profile to access. Use separate CODEX_HOME profiles for isolation. Repeat the command with the same options to recheck. Pick another name with `--name` for another local project or run `codex mcp remove loomledger` before replacing a registration. Removal leaves the database in place.

## Optional guidance

`--agents` manages a marked block in the checkout's AGENTS.md. `--hook` adds a project SessionStart command to .codex/hooks.json. It prints static guidance for selective retrieval and never reads chat input or writes a log. The hook includes a machine-specific interpreter path. Keep it local, review hook changes in Codex and trust only known workspaces. Remove the marked block and the corresponding SessionStart entry to uninstall guidance. Neither option is enabled by default.

## Remote OAuth

```sh
loomledger setup --url https://memory.example.org/mcp --project owner/repo --agents
```

Use a trusted OAuth-enabled endpoint with the full MCP path. Follow the Codex login prompt. Codex owns credential storage. Setup opens a temporary Codex app-server thread, checks memory_projects and makes a tiny memory_brief request for the word setup. It sends no model turn. The client may initialize other configured MCP servers and network connections. If verification fails, check your grant, Codex version and `codex mcp get loomledger`. The registration can remain after login failure. Correct the problem and rerun. To disconnect use `codex mcp logout loomledger` and `codex mcp remove loomledger`.

Restart Codex after setup and ask it to list authorized projects using memory_projects.

## Selective proposals

Use `--capture` in place of `--agents` to add explicit opt-in to the project's managed AGENTS.md block. It authorizes the task lead to propose new verified findings via memory_commit for review. It does not record sessions or run an extraction service. Use a contributor grant to enforce proposal-only note access. Repeat the setup with `--agents` and omit `--capture` to remove that opt-in. Other instructions outside the managed block are preserved.
