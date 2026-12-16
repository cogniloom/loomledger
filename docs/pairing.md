# Connect a plugin with server-approved OAuth

For small self-hosted deployments, an operator can grant access without
running a separate identity provider. The operator must control the server.
For organizational single sign-on use [external OAuth](clients.md) instead.
Choose one method per instance.

## Operator setup

Use a dedicated HTTPS origin. Set the following in a local
`compose.override.yaml` and replace both occurrences of memory.example.org:

```yaml
services:
  ledger:
    environment:
      LOOMLEDGER_ORIGIN: https://memory.example.org
    command: ["serve", "--bind", "0.0.0.0", "--host", "memory.example.org"]
```

Run `docker compose up -d --build --wait`. Route the following paths through
a TLS reverse proxy to port 8765, preserving Host and forwarding Authorization.
Keep health checks internal. Apply rate limits, especially on /register.
Do not log query strings, cookies, headers or request bodies.

* /mcp
* /.well-known/oauth-protected-resource and /.well-known/oauth-protected-resource/mcp
* /.well-known/oauth-authorization-server
* /register, /authorize, /pair, /token, /revoke

Verify the discovery JSON and check that an unauthenticated POST to /mcp
returns 401 with a resource_metadata challenge.

## Connect

1. In the plugin builder, add a remote Streamable HTTP MCP server with URL
   `https://memory.example.org/mcp`. Select OAuth with dynamic client
   registration (DCR). Leave manual client credentials blank. If prompted
   for scopes use `memory.read memory.write`, or just `memory.read`.
2. Begin connecting. Confirm that your browser is on your own HTTPS host,
   the displayed callback is the intended client, and you initiated the flow.
   Never approve someone else's link.
3. In the server checkout, generate a one-time code scoped to exactly the
   desired projects. The following example permits reading only.

   ```sh
   docker compose exec -T ledger loomledger pair my-plugin demo shared --readonly
   ```

   Omit --readonly only when the agent should write. Enter the code in the
   pairing page within five minutes. Never paste the code into chat.
4. Approve. In the connected client ask it to call memory_projects. Confirm
   the project list and access level before using real notes.

For Codex CLI use `codex mcp add loomledger --url https://memory.example.org/mcp`
then `codex mcp login loomledger`. Remove any old static-token config first.
Allowed redirects are ChatGPT's connector callbacks and localhost or
127.0.0.1 callback URLs with explicit ports. Custom clients need separate
review. The SDK requires registration with authorization_code and refresh_token.

## Lifecycle

Use `docker compose exec -T ledger loomledger sessions` to see grants and
`docker compose exec -T ledger loomledger sessions --revoke GRANT_ID`
to disconnect one. Grants expire after 30 days. Access tokens last 15 minutes.
Refresh rotates the token within the original grant lifetime. Registration
alone grants no access. Each pairing authorizes one connection. If read-only
was selected, requesting a write scope cannot override it.

The separate pairing.db contains sensitive OAuth state including registered
client information. Protect the volume like a secret. The note backup excludes
it. After losing this file, re-register clients and pair again. Registration
is capped at 2,000 clients, retained for one year. The local pairing feature
is intended for small installations, with an operator managing every grant.

For proposals and feedback, use `--role contributor` when issuing a code. The default without flags is editor. To make the dashboard and demo available on that host also route the exact paths `/` and `/demo` and the prefixes `/static/` and `/ui/`. The demo and static assets are public. Dashboard data requires an access key.
