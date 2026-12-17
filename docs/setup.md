# Connect a checkout to Codex

Install the [Codex CLI](https://developers.openai.com/codex/cli/) and [uv](https://docs.astral.sh/uv/). In the checkout run the [installer](../install.py). It installs the versioned GitHub wheel with uv tool install and invokes the installed executable even when the tools directory is outside PATH. No repository clone of LoomLedger is needed.

```sh
uv run --no-project https://github.com/cogniloom/loomledger/releases/download/v1.0.0-rc.2/install.py
```

Alternatively download the installer and run it with Python 3.11+ and venv support. Without uv it uses a private virtual environment under ~/.local/share/loomledger/cli. It prints the executable path. Add its bin directory (Scripts on Windows) to PATH if needed. The first install downloads dependencies. The installer accepts setup arguments. Use --demo alone to see an isolated two-process recall test without changing your Codex configuration.

Already installed? Run the following in a checkout.

```sh
loomledger setup
```

The default derives the project from Git origin. Use `--project owner/repo` for an existing identifier or a directory without a remote. The installer checks a real MCP handshake, tool discovery and the project grant before registering a personal stdio server with Codex. Codex launches it on demand using the installing Python interpreter. Keep that environment installed. SQLite data persists in `~/.local/share/loomledger/memory.db`. To change that location pass `--home` with a private directory outside the checkout. No listener or API key is needed. The local OS account has editor access.

Codex registrations apply across workspaces. Only connect projects you trust this profile to access. Use separate CODEX_HOME profiles for isolation. Repeat the command with the same options to recheck. A second personal checkout with a different project ID gets a separate stable registration when the default name belongs to an existing personal setup. For an explicit name use `--name`. To disconnect, run `codex mcp remove loomledger` with the actual registration name. Removal leaves the database in place.

## Verify and use your project

- Run `loomledger doctor` to check the registration and read an MCP brief. Repeat explicit --name and --project overrides from setup when needed. A check counts as a brief.
- Personal setups support `loomledger projects`, `loomledger bootstrap "import retries"` and other memory commands without a token. An explicit LOOMLEDGER_URL or LOOMLEDGER_TOKEN selects HTTP. Use `loomledger --connection NAME projects` to explicitly choose a personal registration. The CLI never extracts Codex OAuth credentials. For standalone HTTP commands use a separate device key. The drift command requires explicit HTTP configuration.
- Run `loomledger dashboard` for a personal registration. Open the loopback URL and enter the temporary project key shown in your private terminal. Ctrl+C ends the session. For remote deployments open the server website.
- If Git origin is missing, interactive setup asks for an ID. For repeatability use --project on every checkout without a canonical origin. Never use a credential-bearing URL as a project ID.
- `loomledger demo` tests the installed code in an isolated database. It cannot verify your own project's credentials, data or ranking.
- To remove an installation, disconnect the MCP registration first. Use `uv tool uninstall loomledger` for a uv install. For the Python fallback remove only the cli virtual environment. Keep the parent directory and its memory.db.

## Optional guidance

`--agents` manages a marked block in the checkout's AGENTS.md. `--hook` adds a project SessionStart command to .codex/hooks.json. It prints static guidance for selective retrieval and never reads chat input or writes a log. The hook includes a machine-specific interpreter path. Keep it local, review hook changes in Codex and trust only known workspaces. Remove the marked block and the corresponding SessionStart entry to uninstall guidance. Neither option is enabled by default.

## Remote OAuth

```sh
loomledger setup --url https://memory.example.org/mcp --project owner/repo --agents
```

Use a trusted OAuth-enabled endpoint. A bare HTTPS origin expands to /mcp. Choose Devices → Pair ChatGPT in the operator dashboard to issue a short-lived code for Codex. Follow the Codex login prompt. Codex owns credential storage. Setup opens a temporary Codex app-server thread, checks memory_projects and makes a tiny memory_brief request for the word setup. It sends no model turn. The client may initialize other configured MCP servers and network connections. If verification fails, check your grant, Codex version and `codex mcp get loomledger`. The registration can remain after login failure. Correct the problem and rerun. To disconnect use `codex mcp logout loomledger` and `codex mcp remove loomledger`.

Restart Codex after setup and ask it to list authorized projects using memory_projects.

## Selective proposals

Use `--capture` in place of `--agents` to add explicit opt-in to the project's managed AGENTS.md block. It authorizes the task lead to propose new verified findings via memory_commit for review. It does not record sessions or run an extraction service. Use a contributor grant to enforce proposal-only note access. Repeat the setup with `--agents` and omit `--capture` to remove that opt-in. Other instructions outside the managed block are preserved.
