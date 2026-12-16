# Build the private LoomLedger plugin

Use a deployed LoomLedger server that supports Streamable HTTP, OAuth discovery and dynamic client registration. Confirm that the intended client can reach the HTTPS endpoint. Replace the illustrative host below with the server's real hostname. Run from the repository root with Python 3.11 or later.

```sh
python plugin/build.py https://memory.example.org/mcp dist/loomledger.zip
python -m zipfile -l dist/loomledger.zip
```

The offline builder replaces the destination archive. It includes a portable Agent Plugins 1.0 manifest, generated mcp.json, the project-memory skill and its square icon. The endpoint is visible inside the archive. Keep endpoint-specific builds out of version control. The build performs no upload, login or deployment.

Import the ZIP through a compatible private plugin installer. Sign in through the host's OAuth prompt. The connection requests memory.read and memory.write by default. Server-side grants still restrict each person's access. Confirm the project-memory skill is present, call memory_projects to check your grant, then try memory_bootstrap with a known project and task. No sample write is required.

## Project policy

The skill defaults to read-only behavior unless a write is requested. An owner who wants automatic proposals can add the following paragraph to AGENTS.md after replacing the project ID.

> Use LoomLedger project owner/repository. I authorize the task lead to automatically propose new, verified, reusable findings for this project only. Keep proposals pending for human review. Ask before changing an existing note, approving a proposal, saving a handoff, recording feedback or sharing across projects.

This instruction controls agent behavior. Enforce limited access with server roles as well. A contributor can submit new proposals and feedback. A reader cannot write. Remove the opt-in to stop automatic proposals. No background collection or session hook is included.

To verify a change to the package, run `python -m pytest -q tests/test_plugin.py` in the project development environment. The tests inspect a temporary ZIP built for an example endpoint. They do not authenticate with a live server.
