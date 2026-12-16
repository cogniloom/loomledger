# Invite-only hosting

Run one Compose project per personal or team installation. Each project has a distinct SQLite volume, network, host name and loopback port. All share the Docker daemon and host. Use separate machines when customers need a stronger isolation boundary. The root Compose workflow remains independent.

## Operator setup

Use a dedicated Linux operator account, a local Docker engine with Compose 2.24.4 or newer, and the project's synchronized virtual environment. Reserve the Compose project prefix `loom-` exclusively for this registry. Verify the host has no conflicting projects or volumes before provisioning. Keep a single private registry per machine, by default in `~/.loom-host`. Protect it and back it up separately. A custom `--state` directory must have mode 0700.

```sh
cd /opt/loomledger
source .venv/bin/activate
python scripts/hosting.py provision studio studio.example.org 19001
python scripts/hosting.py backup studio
python scripts/hosting.py status studio
```

Provision reserves the identifiers before building and waiting for Docker health. Retry a failed build using `start studio`. Use `stop studio` to suspend the service while retaining storage. Start rebuilds from the current checkout. Back up before upgrades. The overlay limits each container to one CPU, 768 MiB RAM and 128 processes. Monitor disk separately.

Route the customer DNS name through a trusted TLS reverse proxy to its assigned loopback port, preserving the Host header. Confirm HTTPS and the dashboard at the root URL before issuing access. These tools do not configure DNS, proxy settings, registration or billing.

## Account activation

Run `python scripts/hosting.py activation` only when needed. This binds 127.0.0.1:8877. Offer access over a private tunnel or a dedicated TLS gateway restricted to POST /activate. Limit request rates, body size and timeouts at the gateway and disable request/response body logging. Never expose the Docker socket. Activation performs no Docker commands.

Run `python scripts/hosting.py invite studio` in a private terminal. Deliver the printed one-time code through a secure channel. It encrypts a pre-issued full tenant administrator grant and expires in 24 hours. Treat it as a credential. The customer can redeem it independently with Python 3, replacing the example activation URL.

```python
import getpass, json, urllib.request
body = json.dumps({"code": getpass.getpass("Invitation ")}).encode()
request = urllib.request.Request("https://activate.example.org/activate", body,
                                 {"Content-Type": "application/json"})
with urllib.request.urlopen(request, timeout=15) as response:
    account = json.load(response)
print(account["url"], account["token"])
```

Use a private terminal and save the returned token to a password manager immediately. Open the returned dashboard URL and enter the token. Create projects and grant scoped device credentials for individual users. Keep owner access separate from MCP credentials. A lost response requires another invitation. `cancel studio` invalidates all unredeemed codes for that installation. Expiry and cancellation leave the underlying operator grant recorded. Revoke obsolete owner grants in the dashboard, including after a lost response. To suspend a tenant, cancel outstanding codes and stop its service.

## Monitoring and recovery

All fleet commands accept an optional tenant slug. Omitting it processes all registered installations, continuing past individual failures and reporting failure through the exit code.

* `status` emits JSON lines with the registered host and port, container health, and age of the latest snapshot. Missing backups, age over 36 hours or unhealthy services fail the check. Connect stderr and nonzero exits to your private monitoring service. Check the external TLS route separately.
* `backup` streams a consistent SQLite snapshot into private storage, verifies integrity and publishes it under `~/.loom-host/backups/TENANT/`. Allow space for an extra database copy on both source and destination. Snapshots contain customer data. Arrange encrypted off-host copies and a retention schedule. No automatic deletion is performed.
* `drill` restores the latest snapshot into a new temporary directory using the installed CLI, verifies integrity and compares note counts. The directory is discarded on exit. This tests database recovery only. Keys, pairing state, registry and infrastructure are separate.
* For actual recovery, use `loomledger --data NEW_DIRECTORY restore SNAPSHOT`. Validate that fresh installation privately, issue fresh credentials and check project access before routing traffic. Keep the original volume intact for rollback.

Adapt [the user crontab example](../deploy/hosting.cron) to the checkout path and operator account. It schedules daily backups, weekly drills and daily monitoring. Nothing is scheduled automatically. Verify the commands manually and configure delivery of failures before enabling the schedule.
