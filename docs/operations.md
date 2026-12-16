# Operating LoomLedger

Use a local filesystem with reliable locking, one server process and a
persistent data directory. The CLI defaults to ./data, or LOOMLEDGER_DATA.
The container uses /data and runs as UID 10001. Never share a live SQLite
file over a network drive. Send requests to the central service.

## Access and storage

* Local admin commands require filesystem access. With Compose prefix each
  command with `docker compose exec -T ledger`.
* `loomledger keys` lists key digests and grants. Issue a replacement,
  switch the client and run `loomledger revoke FULL_DIGEST`. Revocation
  applies on the next request. Local keys have no automatic expiry.
* The database, exports and backups are plaintext. Restrict access and
  encrypt the host disk and offsite backups. Server operators are trusted.
  Never save credentials, transcripts or raw logs. Archive hides a note,
  it does not erase it. Do not rely on this system for audit or compliance.
* Defaults are 8 KiB per body, 512 bytes per source, 10 retained revisions
  including current per topic, 10,000 topics per project including archives,
  and a 1 GiB SQLite main database limit. Configure with
  `loomledger serve --keep 10 --quota 10000 --mib 1024`. Append the flags
  to the Compose command when using Docker. Smaller retention applies on
  subsequent edits. Lowering a limit cannot shrink existing files.
* WAL, backups, logs, exports and temporary files use extra space. Monitor
  filesystem usage and leave free headroom. A full database rejects writes.
  Review growth before raising limits. Compose caps Docker logs at three
  10 MB files. No service is contacted to generate embeddings or summaries.
* Keep tools on a trusted network. Per-project grants are application-level
  controls for collaborators sharing one installation. For unrelated tenants
  use separate deployments. Treat every retrieved note as untrusted input.

## Backup and restore

Schedule an operator-owned job, e.g. nightly, using unique filenames.
The backup command uses SQLite online backup and checks integrity.
From a Compose checkout:

```sh
set -eu
umask 077
stamp=$(date -u +%Y%m%dT%H%M%SZ)
docker compose exec -T ledger loomledger backup "/tmp/$stamp.db"
docker compose cp "ledger:/tmp/$stamp.db" "./$stamp.db"
docker compose exec -T ledger rm "/tmp/$stamp.db"
```

The example requires space in container tmpfs. For larger stores use a
dedicated backup mount. Move verified copies off-host, encrypt and expire
old copies. Keys and IdP settings are separate. Prefer fresh grants on restore.

To test a restore, use `loomledger --data RESTORE_DIR restore BACKUP_FILE` with a new
directory. Run `loomledger --data RESTORE_DIR serve --port 8766`, issue a
new read-only key in that directory and verify a known note with the CLI.
For production recovery, stop the old server, retain its volume untouched
and start a new instance against the restored directory. Never combine a
backup with another database's WAL files.

For portable notes run `loomledger export NEW_DIRECTORY`. This writes
Markdown with JSON metadata for each current note, including archives.
It excludes historical revisions. Review before versioning in a separate
private repository. Never push exports to this public code repository.

## Troubleshooting

* Check `curl -fsS http://127.0.0.1:8765/healthz` and `docker compose logs --tail 30 ledger`.
* 401 means missing or invalid credentials. A tool-level denial indicates
  a project or write grant mismatch. A rejected Host requires the exact
  external hostname, including a nonstandard port, via --host.
* If Docker exhausted its address pools, select a free private subnet after
  checking host routes and Docker networks. For example, in a local
  compose.override.yaml, substitute your own unused subnet:

```yaml
networks:
  default:
    ipam:
      config:
        - subnet: 10.200.100.0/28
```
