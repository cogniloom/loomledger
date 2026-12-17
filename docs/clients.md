# Connecting agents

Run one server. Pick a stable project ID such as
`coding-agent::github.com::example::widgets` and reuse it across machines.
Use separate read-only keys for untrusted environments. Keys can access the
entire history of their listed projects. Grant only what the client needs.

## Codex desktop, CLI and IDE

On the server, from the Compose checkout, issue a separate key per device.
The key is printed only once. Store it in the device's secret manager.

```sh
docker compose exec -T ledger loomledger issue workstation demo shared
```

For remote machines, keep the default loopback binding and use an SSH tunnel
to an account you control. Keep the tunnel running.

```sh
ssh -N -L 127.0.0.1:8765:127.0.0.1:8765 user@server
```

Set LOOMLEDGER_TOKEN in the environment of the client that starts Codex.
For a terminal session, Bash can prompt without recording the token in history:

```bash
read -rsp 'LoomLedger token: ' LOOMLEDGER_TOKEN
export LOOMLEDGER_TOKEN
```

Add this once in `~/.codex/config.toml`, or use the setup guide.

```toml
[mcp_servers.loomledger]
url = "http://127.0.0.1:8765/mcp"
bearer_token_env_var = "LOOMLEDGER_TOKEN"
```

A desktop launched from the dock may have a different environment. Launch
from a configured environment or use OAuth below. Restart the client, check
the MCP tools list and ask it to call memory_projects. A configuration
listing alone does not establish connectivity. Other MCP clients can use
the same Streamable HTTP URL with an Authorization Bearer header.
For the standalone CLI, set LOOMLEDGER_URL to the full /mcp URL if remote.

## Web tools and organizational OAuth

For a self-hosted plugin without an external identity provider, use [server-approved pairing](pairing.md). The following instructions cover external OAuth only.

Web clients cannot reach a laptop's loopback address. For a live web plugin,
use an HTTPS reverse proxy and an external OAuth authorization server.
LoomLedger is the resource server only. Check your workspace's tool policies
and the host's supported authentication methods before deployment.

1. Choose a dedicated origin, e.g. memory.example.org. Set
   `LEDGER_HOST=memory.example.org` in the Compose .env file and recreate
   the service with `docker compose up -d`. Preserve Host, proxy /mcp and
   /.well-known/oauth-protected-resource (including the /mcp suffix) to
   127.0.0.1:8765, disable buffering, enforce TLS and rate limits. Keep
   /healthz private. Do not log request bodies or Authorization headers.
2. Configure your identity provider for authorization code with PKCE,
   OAuth discovery and client registration supported by the host. Register
   the client's exact redirect URI. Issue short-lived RS256 JWT access tokens
   with the MCP URL as audience, issuer, subject, expiry and space-separated
   scope. Reserve this audience exclusively for this API. Require memory.read
   and optionally grant memory.write. Do not use ID tokens.
3. Put your issuer's **public** RSA signing key (PEM, 2048+ bits) in
   issuer.pem and a mapping like this in oauth.json. Replace all examples.

```json
{
  "issuer": "https://id.example.org/",
  "resource": "https://memory.example.org/mcp",
  "subjects": {
    "stable-user-id": {"name": "alice", "projects": ["demo"], "write": true},
    "second-user-id": {"name": "reviewer", "projects": ["demo"]}
  }
}
```

4. Install both files in the server data directory and restart. For Compose:

```sh
docker compose exec -T ledger sh -c 'cat > /data/issuer.pem' < issuer.pem
docker compose exec -T ledger sh -c 'cat > /data/oauth.json' < oauth.json
docker compose restart ledger
curl -fsS https://memory.example.org/.well-known/oauth-protected-resource
```

5. Register `https://memory.example.org/mcp` as a remote OAuth MCP server
   in your web plugin builder. For local Codex OAuth, omit bearer_token_env_var,
   set the HTTPS URL and run `codex mcp login loomledger`. Verify
   memory_projects and a read with a limited account before allowing writes.

The public key is pinned. Coordinate signing key rotation and restart after
mapping changes. Access requires an exact subject grant. Writes require both
write permission and memory.write. Local keys continue to work. A custom
plugin may require admin approval. No plugin is preinstalled or published
in any directory. Live OAuth compatibility depends on your IdP and client.

## Codex Cloud environments

For tasks without a live MCP connection, prepare a bounded read-only snapshot.
Create a dedicated key with `loomledger issue cloud demo --readonly`.
In the cloud environment set LOOMLEDGER_URL to an accessible HTTPS MCP URL
and register LOOMLEDGER_TOKEN as a **setup secret**. In the setup script,
using a trusted installation of uv:

```sh
set -eu
umask 077
uv tool install git+https://github.com/cogniloom/loomledger.git@v1.0.0-rc.2
"$(uv tool dir --bin)/loomledger" recent demo --limit 12 > /tmp/ledger.snapshot.json
```

Use a maintenance script to refresh cached environments when the secret is
available. The file contains excerpts visible to task code. Only include
knowledge that is safe for that environment. Keep it outside the checkout.
The agent can read this snapshot and propose a change for a trusted writer
to review. Setup secrets are removed before the agent phase. Do not copy
them into the snapshot. Live writes require an authenticated live integration.

References: [OpenAI MCP](https://developers.openai.com/codex/mcp),
[OAuth setup](https://developers.openai.com/apps-sdk/build/auth/),
[Cloud environments](https://developers.openai.com/codex/cloud/environments/).
