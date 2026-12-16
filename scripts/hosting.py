"""Private operator commands for separate Compose installations."""

import argparse
import hashlib
import json
import os
import re
import secrets
import sqlite3
import subprocess
import sys
import tempfile
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

ROOT = Path(__file__).resolve().parents[1]
STREAM = """
import sys, tempfile, shutil
from pathlib import Path
from loomledger.store import Store
with tempfile.TemporaryDirectory(dir="/data") as tmp:
    path=Path(tmp)/'snapshot'
    if not Path('/data/memory.db').is_file(): raise ValueError('Database missing')
    Store('/data/memory.db').backup(path)
    with path.open('rb') as f: shutil.copyfileobj(f,sys.stdout.buffer)
"""


def registry(home):
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    if home.stat().st_mode & 0o077:
        raise ValueError("Use a private state directory (0700)")
    db = sqlite3.connect(home / "registry.sqlite", timeout=10)
    db.row_factory = sqlite3.Row
    db.executescript("""
    CREATE TABLE IF NOT EXISTS tenants(name TEXT PRIMARY KEY, host TEXT UNIQUE, port INTEGER UNIQUE);
    CREATE TABLE IF NOT EXISTS invites(digest TEXT PRIMARY KEY,tenant TEXT, grant BLOB,expires INTEGER);
    """)
    return db


def reserve(db, name, host, port):
    if not re.fullmatch("[a-z][a-z0-9-]{0,40}", name) or not 1024 <= port <= 65535:
        raise ValueError("Invalid tenant slug or loopback port")
    if (
        len(host) > 253
        or "." not in host
        or not all(
            re.fullmatch("[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
            for label in host.split(".")
        )
    ):
        raise ValueError("Expected a lowercase DNS name")
    with db:
        db.execute("INSERT INTO tenants VALUES(?,?,?)", (name, host, port))


def compose(tenant, *args, stdout=subprocess.PIPE):
    return subprocess.run(
        [
            "docker",
            "compose",
            "-p",
            "loom-" + tenant["name"],
            "-f",
            str(ROOT / "compose.yaml"),
            "-f",
            str(ROOT / "deploy/tenant.yaml"),
            *args,
        ],
        env=dict(
            os.environ, LEDGER_HOST=tenant["host"], TENANT_PORT=str(tenant["port"])
        ),
        stdout=stdout,
        check=True,
    ).stdout


def invite(db, tenant):
    key = Fernet.generate_key()
    token = (
        compose(
            tenant,
            "exec",
            "-T",
            "ledger",
            "loomledger",
            "admin",
            "owner-" + secrets.token_hex(4),
        )
        .decode()
        .strip()
    )
    if not token or len(token.split()) != 1:
        raise ValueError("Unexpected admin command output")
    payload = json.dumps(
        dict(url="https://" + tenant["host"] + "/", token=token)
    ).encode()
    with db:
        db.execute("DELETE FROM invites WHERE expires<=?", (time.time(),))
        db.execute(
            "INSERT INTO invites VALUES(?,?,?,?)",
            (
                hashlib.sha256(key).digest(),
                tenant["name"],
                Fernet(key).encrypt(payload),
                int(time.time()) + 86400,
            ),
        )
    return key.decode()


def redeem(db, code):
    key = code.encode()
    with db:
        row = db.execute(
            "DELETE FROM invites WHERE digest=? AND expires>? RETURNING grant",
            (hashlib.sha256(key).digest(), time.time()),
        ).fetchone()
        if not row:
            raise ValueError("Invalid invitation")
        return Fernet(key).decrypt(row[0])


class Activation(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        if (
            self.path != "/activate"
            or self.headers.get("Content-Type") != "application/json"
        ):
            return self.send_error(404)
        self.connection.settimeout(5)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 256:
                raise ValueError()
            code = json.loads(self.rfile.read(size))["code"]
            db = registry(self.server.home)
            try:
                payload = redeem(db, code)
            finally:
                db.close()
        except (ValueError, TypeError, KeyError, AttributeError, InvalidToken):
            return self.send_error(400, "Invalid or expired invitation")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


def snapshots(home, tenant):
    return sorted((home / "backups" / tenant["name"]).glob("*.db"))


def verify(path):
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    try:
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("Backup integrity failed")
        return db.execute("SELECT count(*) FROM notes").fetchone()[0]
    finally:
        db.close()


def backup(home, tenant):
    dest = home / "backups" / tenant["name"]
    dest.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=dest) as out:
        compose(tenant, "exec", "-T", "ledger", "python", "-c", STREAM, stdout=out)
        out.flush()
        os.fsync(out.fileno())
        verify(Path(out.name))
        path = dest / f"{time.time_ns()}.db"
        os.link(out.name, path)
    return path


def drill(path):
    expected = verify(path)
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "restored"
        subprocess.run(
            ["loomledger", "--data", str(target), "restore", str(path)], check=True
        )
        if verify(target / "memory.db") != expected:
            raise ValueError("Restored note count mismatch")
    return expected


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("--state", type=Path, default=Path.home() / ".loom-host")
    commands = parser.add_subparsers(dest="action", required=True)
    for name in (
        "provision",
        "start",
        "stop",
        "invite",
        "cancel",
        "backup",
        "status",
        "drill",
    ):
        cmd = commands.add_parser(name)
        cmd.add_argument(
            "tenant", nargs="?" if name in ("backup", "status", "drill") else None
        )
        if name == "provision":
            cmd.add_argument("host")
            cmd.add_argument("port", type=int)
    commands.add_parser("activation").add_argument("--port", type=int, default=8877)
    args = parser.parse_args()
    home = args.state.resolve()
    db = registry(home)
    if args.action == "activation":
        db.close()
        with ThreadingHTTPServer(("127.0.0.1", args.port), Activation) as server:
            server.home = home
            server.serve_forever()
        return
    if args.action == "provision":
        reserve(db, args.tenant, args.host, args.port)
    rows = db.execute(
        "SELECT * FROM tenants WHERE ? IS NULL OR name=?", (args.tenant, args.tenant)
    ).fetchall()
    if not rows:
        raise SystemExit("No matching installation")
    failed = False
    for tenant in rows:
        try:
            if args.action in ("provision", "start"):
                compose(
                    tenant,
                    "up",
                    "-d",
                    "--build",
                    "--wait",
                    "--wait-timeout",
                    "120",
                    stdout=None,
                )
            elif args.action == "stop":
                compose(tenant, "stop")
            elif args.action == "cancel":
                with db:
                    db.execute("DELETE FROM invites WHERE tenant=?", (tenant["name"],))
            elif args.action == "invite":
                print(invite(db, tenant))
            elif args.action == "backup":
                print(backup(home, tenant))
            elif args.action == "drill":
                files = snapshots(home, tenant)
                if not files:
                    raise ValueError("No backup")
                print(tenant["name"], drill(files[-1]), "notes restored")
            elif args.action == "status":
                files = snapshots(home, tenant)
                age = int(time.time() - files[-1].stat().st_mtime) if files else None
                healthy = bool(
                    compose(
                        tenant,
                        "ps",
                        "--status",
                        "running",
                        "--format",
                        "{{.Health}}",
                        "ledger",
                    ).strip()
                    == b"healthy"
                )
                print(json.dumps(dict(tenant, healthy=healthy, backup_age_seconds=age)))
                failed |= not healthy or age is None or age > 36 * 3600
        except (
            ValueError,
            OSError,
            sqlite3.Error,
            subprocess.CalledProcessError,
        ) as exc:
            print(tenant["name"], str(exc), file=sys.stderr)
            failed = True
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
