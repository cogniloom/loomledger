import argparse
import asyncio
import json
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

import httpx
import uvicorn
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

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


def run():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description="Shared memory for coding agents")
    parser.add_argument(
        "--data", type=Path, default=Path(os.getenv("LOOMLEDGER_DATA", "data"))
    )
    commands = parser.add_subparsers(dest="cmd", required=True)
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
    path = data / "memory.db"
    if cmd == "issue":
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
        (data / "keys" / digest).unlink()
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
                    note = dict(row)
                    body = note.pop("body")
                    (dest / f"{row['id']}.md").write_text(
                        "---\n" + json.dumps(note) + "\n---\n\n" + body + "\n",
                        encoding="utf-8",
                    )
    else:
        if cmd == "save":
            options["body"] = sys.stdin.read(8193)
        result = asyncio.run(
            call(
                os.getenv("LOOMLEDGER_URL", "http://127.0.0.1:8765/mcp"),
                os.getenv("LOOMLEDGER_TOKEN"),
                cmd,
                options,
            )
        )
        print(json.dumps(result, indent=2, ensure_ascii=False))


def main():
    try:
        run()
    except Exception as exc:
        while isinstance(exc, BaseExceptionGroup):
            exc = exc.exceptions[0]
        sys.exit(f"loomledger: {exc}")
