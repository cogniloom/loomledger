import argparse
import asyncio
import json
import os
import sqlite3
import sys
import tempfile
from contextlib import closing
from pathlib import Path
from urllib.parse import urlsplit

import httpx
import uvicorn
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from . import evidence, identity, operations
from .pairing import pair, sessions
from .server import application, issue
from .store import Store


async def call(url, token, tool, args):
    parsed = urlsplit(url)
    if parsed.scheme != "https" and not (
        parsed.scheme == "http" and parsed.hostname in ("localhost", "127.0.0.1", "::1")
    ):
        raise ValueError("Use HTTPS except on loopback")
    if not token:
        raise ValueError("Set LOOMLEDGER_TOKEN")
    async with (
        httpx.AsyncClient(
            headers={"Authorization": f"Bearer {token}"}, timeout=30
        ) as http,
        streamable_http_client(url, http_client=http) as (read, write, _),
    ):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool("memory_" + tool, args)
    if result.isError:
        raise ValueError(result.content[0].text)
    return result.structuredContent


def restore(data, source):
    """Use a fresh destination and verify before exposing the new database."""
    if data.exists():
        raise ValueError("Restore requires a new data directory")
    data.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=data.parent) as tmp:
        dest = Path(tmp) / "memory.db"
        with (
            closing(
                sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)
            ) as old,
            closing(sqlite3.connect(dest)) as db,
        ):
            if old.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ValueError("Invalid backup")
            old.execute("SELECT id,project,topic,revision FROM notes LIMIT 1")
            old.execute("SELECT revision FROM history LIMIT 1")
            old.backup(db)
        with Store(dest).connect() as db:
            count = db.execute("SELECT count(*) FROM notes").fetchone()[0]
            db.execute("INSERT INTO search(search) VALUES('integrity-check')")
        data.mkdir(mode=0o700)
        dest.rename(data / "memory.db")
        return {"notes": count, "restored": str(data)}


def client(tool, params, name=None):
    if name or not (os.getenv("LOOMLEDGER_TOKEN") or os.getenv("LOOMLEDGER_URL")):
        from .setup import personal_call

        return personal_call(tool, params, name)
    return remote(tool, **params)


def remote(tool, **kwargs):
    return asyncio.run(
        call(
            os.getenv("LOOMLEDGER_URL", "http://127.0.0.1:8765/mcp"),
            os.getenv("LOOMLEDGER_TOKEN"),
            tool,
            kwargs,
        )
    )


def run():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description="Shared memory for coding agents")
    parser.add_argument(
        "--data", type=Path, default=Path(os.getenv("LOOMLEDGER_DATA", "data"))
    )
    parser.add_argument(
        "--connection", help="Personal Codex registration for memory commands"
    )
    commands = parser.add_subparsers(dest="cmd", required=True)
    from . import drift, setup

    setup.register(commands)
    drift.register(commands)
    commands.add_parser("admin").add_argument("name")
    commands.add_parser("restore").add_argument("source", type=Path)
    commands.add_parser("devices")
    commands.add_parser("resolve").add_argument("--project")
    observe = commands.add_parser("observe")
    observe.add_argument("checks", nargs="+")
    observe.add_argument("--root", type=Path, default=Path.cwd())
    verify = commands.add_parser("check")
    verify.add_argument("project")
    verify.add_argument("topic")
    verify.add_argument("--root", type=Path, default=Path.cwd())
    verify.add_argument(
        "--publish", action="store_true", help="Report observed digests to the server"
    )
    verify.add_argument(
        "--allow",
        action="append",
        required=True,
        help="An explicitly approved assertion key, repeat per check",
    )
    bootstrap = commands.add_parser("bootstrap")
    bootstrap.add_argument("task")
    bootstrap.add_argument("--project")
    bootstrap.add_argument("--paths", nargs="+")
    bootstrap.add_argument("--scopes", nargs="+")
    bootstrap.add_argument("--mode", default="normal")
    bootstrap.add_argument("--semantic", action="store_true")
    generic = commands.add_parser(
        "call", help="Run a memory tool using a JSON object on stdin"
    )
    generic.add_argument("tool")
    serve = commands.add_parser("serve")
    serve.add_argument("--bind", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8765)
    serve.add_argument(
        "--host",
        action="append",
        default=[],
        help="Additional allowed HTTP Host (include nonstandard port)",
    )
    for option, default in [("quota", 10000), ("keep", 10), ("mib", 1024)]:
        serve.add_argument("--" + option, type=int, default=default)
    for action in ("issue", "pair"):
        key = commands.add_parser(action)
        key.add_argument("name")
        key.add_argument("projects", nargs="+")
        key.add_argument("--readonly", action="store_true")
        key.add_argument("--role", choices=["editor", "reader", "contributor"])
    commands.add_parser("sessions").add_argument("--revoke")
    commands.add_parser("keys")
    commands.add_parser("revoke").add_argument("digest")
    commands.add_parser("backup").add_argument("destination", type=Path)
    commands.add_parser("export").add_argument("destination", type=Path)
    commands.add_parser("projects")
    for name in ("brief", "search", "recent", "read", "history", "save", "archive"):
        p = commands.add_parser(name)
        p.add_argument("project")
        if name in ("brief", "search", "recent"):
            p.add_argument("--limit", type=int, default=4)
            if name == "brief":
                p.add_argument("--mode", default="normal")
            if name in ("brief", "search"):
                p.add_argument("--semantic", action="store_true")
                p.add_argument("--paths", nargs="+")
            if name == "recent":
                p.add_argument("--archived", action="store_true")
            else:
                p.add_argument("task" if name == "brief" else "query")
                if name == "brief":
                    p.add_argument("--shared")
        else:
            p.add_argument("topic")
            if name == "read":
                p.add_argument("--revision", type=int)
            if name in ("save", "archive"):
                p.add_argument("--expected-revision", type=int, required=True)
            if name == "save":
                p.add_argument("--source", required=True)
    options = vars(parser.parse_args())
    data = options.pop("data")
    cmd = options.pop("cmd")
    name = options.pop("connection")
    path = data / "memory.db"
    if cmd == "drift":
        print(json.dumps(drift.run(remote=remote, **options), indent=2))
    elif cmd == "dashboard":
        setup.dashboard(**options)
    elif cmd == "demo":
        asyncio.run(asyncio.wait_for(setup.demo(), 60))
    elif cmd in ("setup", "doctor"):
        result = (setup.run if cmd == "setup" else setup.doctor)(**options)
        print(json.dumps(result, indent=2))
        if cmd == "setup":
            print(
                f"Connected {result['name']}. Restart Codex and ask it to call memory_projects, then memory_bootstrap for {result['project']}.",
                file=sys.stderr,
            )
            print(
                "Run loomledger doctor to check the connection or loomledger demo to try a temporary decision.",
                file=sys.stderr,
            )
    elif cmd == "admin":
        print(issue(data, options["name"], [], role="admin"))
    elif cmd == "devices":
        print(json.dumps(operations.devices(data), indent=2))
    elif cmd == "restore":
        print(json.dumps(restore(data, options["source"])))
    elif cmd == "resolve":
        print(identity.local_project(options["project"]))
    elif cmd == "observe":
        print(json.dumps({"assertions": evidence.observe(**options)}, indent=2))
    elif cmd == "check":
        project, topic = options["project"], options["topic"]
        row = client("read", dict(project=project, topic=topic), name)
        assertions = row["evidence"].get("assertions", {})
        if not assertions or set(assertions) != set(options["allow"]):
            raise ValueError(
                "Select exactly the stored checks with --allow after review"
            )
        result = evidence.recheck(options["root"], assertions)
        if options["publish"]:
            result["status"] = client(
                "validate",
                dict(
                    project=project,
                    topic=topic,
                    expected_revision=row["revision"],
                    observations=result["observations"],
                ),
                name,
            )["status"]
        print(json.dumps(result, indent=2))
        if not result["matched"]:
            raise SystemExit(2)
    elif cmd == "call":
        args = json.load(sys.stdin)
        if not isinstance(args, dict):
            raise ValueError("Expected object")
        print(
            json.dumps(
                client(options["tool"].removeprefix("memory_"), args, name), indent=2
            )
        )
    elif cmd == "issue":
        if options["readonly"] and options["role"] not in (None, "reader"):
            raise ValueError("Conflicting role")
        print(issue(data, **options))
    elif cmd == "pair":
        print(pair(data, **options))
    elif cmd == "sessions":
        print(json.dumps(sessions(data, **options), indent=2))
    elif cmd == "keys":
        for key in sorted((data / "keys").glob("?" * 64)):
            print(key.name, key.read_text())
    elif cmd == "revoke":
        digest = options["digest"]
        if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
            raise ValueError("Use the full digest shown by keys")
        for folder in ("keys", "operators"):
            if (data / folder / digest).exists():
                (data / folder / digest).unlink()
                break
        else:
            raise ValueError("Unknown key")
    elif cmd == "serve":
        data.mkdir(parents=True, exist_ok=True)
        host, port, hosts = (
            options.pop("bind"),
            options.pop("port"),
            options.pop("host"),
        )
        uvicorn.run(
            application(Store(path, **options), data, hosts),
            host=host,
            port=port,
            access_log=False,
        )
    elif cmd in ("backup", "export"):
        if not path.is_file():
            raise ValueError("Database missing")
        store = Store(path)
        dest = options["destination"]
        if cmd == "backup":
            store.backup(dest)
        else:
            dest.mkdir()
            with store.connect() as db:
                for row in db.execute("SELECT * FROM notes ORDER BY id"):
                    note = store.read(row["project"], row["topic"], row["revision"])
                    body = note.pop("body")
                    (dest / f"{row['id']}.md").write_text(
                        "---\n" + json.dumps(note) + "\n---\n\n" + body + "\n",
                        encoding="utf-8",
                    )
    else:
        if cmd == "bootstrap":
            options["project"] = identity.local_project(options.get("project"))
        if cmd == "save":
            options["body"] = sys.stdin.read(8193)
        result = client(cmd, options, name)
        print(json.dumps(result, indent=2, ensure_ascii=False))


def main():
    try:
        run()
    except Exception as exc:
        while isinstance(exc, BaseExceptionGroup):
            exc = exc.exceptions[0]
        if isinstance(exc, TimeoutError):
            sys.exit(
                "LoomLedger timed out waiting for MCP. Run loomledger doctor and check that Codex can start the server."
            )
        sys.exit(f"loomledger: {exc}")
