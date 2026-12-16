# Check for evidence drift after a checkout

Use this opt-in command from a trusted checkout owner's workflow. It installs no Git hooks or background process. Each invocation checks the current branch, commit and working files. The same commit can have local edits. Use a clean, dedicated worktree when publishing assessments that affect teammates.

Create a private JSON file outside the repository, for example `~/.config/loomledger/drift.json`, with mode 0600. Set the absolute worktree root and exact MCP endpoint. List each approved topic and the complete set of assertion keys you reviewed. See [local verification](knowledge.md#local-verification) for check formats.

```json
{
  "root": "/home/example/work/service",
  "project": "service",
  "url": "https://memory.example.org/mcp",
  "topics": {
    "startup": ["symbol:src/server.py:start"],
    "worker-count": ["yaml:settings.yml:workers.count"]
  }
}
```

Set `LOOMLEDGER_URL` to the same endpoint and provide `LOOMLEDGER_TOKEN` through your credential manager. Keep credentials out of the config. Run a read-only assessment first.

```sh
loomledger drift --config "$HOME/.config/loomledger/drift.json"
```

To revalidate automatically after a successful branch switch, use this explicit sequence in a trusted local workflow. Run the same drift command after a merge or update. Publishing requires an editor grant.

```sh
git switch main && loomledger drift --config "$HOME/.config/loomledger/drift.json" --publish
```

The report shows the branch, commit and per-topic decisions. A changed assertion list requires fresh local approval. Checks only use locally listed keys, reject redirected paths, and never execute instructions from notes. Publishing submits observed digests, commit IDs or missing values. Use `git:HEAD` only for facts tied to one commit. A matching active note becomes verified. A mismatch marks an active or verified note stale. Unchanged verified notes retain their revision. Expired and other statuses are skipped. Review stale notes explicitly before reactivating them.

Each topic has its own optimistic revision check. If a read, assessment or update fails, earlier updates can remain committed. Review the error and rerun. The command checks branch and commit again before publishing, but cannot lock working files against concurrent edits. It reports drift in JSON, so workflows that need to block on drift should inspect the results.
