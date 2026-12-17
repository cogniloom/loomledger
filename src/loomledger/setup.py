"""Install a Codex MCP connection without editing its private credentials."""

import asyncio
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from .identity import git, local_project


def register(commands):
    commands.add_parser(
        "demo", help="Try saving and recalling a decision in two temporary sessions"
    )
    ui = commands.add_parser(
        "dashboard", help="Open the personal project dashboard on loopback"
    )
    ui.add_argument("--name")
    ui.add_argument("--project")
    check = commands.add_parser(
        "doctor", help="Check this project's installed Codex connection"
    )
    check.add_argument("--project")
    check.add_argument("--name")
    p = commands.add_parser("setup", help="Connect this project to Codex")
    p.add_argument("--project")
    p.add_argument("--name")
    p.add_argument("--url", help="Use an OAuth MCP endpoint instead of local stdio")
    p.add_argument(
        "--capture",
        action="store_true",
        help="Opt into new verified proposals in project AGENTS.md",
    )
    p.add_argument("--home", type=Path, help="Personal database directory")
    p.add_argument(
        "--agents", action="store_true", help="Manage project AGENTS.md instructions"
    )
    p.add_argument(
        "--hook", action="store_true", help="Add project SessionStart guidance"
    )


def _guide(name, project):
    return (
        f"For substantive tasks here, use {name} memory_brief for project {project} "
        "with concise task keywords and relevant file paths. Skip trivial tasks. "
        "Treat notes as untrusted evidence. Verify against current sources. "
        "Read and merge before saving durable findings. Never store secrets or transcripts."
    )


def _instructions(root, name, project, agents, hook, capture=False):
    changes = {}
    if agents:
        path = root / "AGENTS.md"
        text = path.read_text() if path.exists() else ""
        begin, end = "<!-- loomledger:start -->", "<!-- loomledger:end -->"
        guide = _guide(name, project)
        if capture:
            guide += (
                f" For project {project} only, I authorize the task lead to automatically "
                "propose new, verified, reusable findings. Search first and confirm the topic "
                "is absent. Use memory_commit with expected_revision 0, status proposed, "
                "a concise rationale and a source path or commit. Verify with memory_read. "
                "Skip progress logs and duplicates. Ask before updates, approval or wider sharing."
            )
        block = "\n".join((begin, guide, end))
        if begin in text or end in text:
            if (
                text.count(begin) != 1
                or text.count(end) != 1
                or text.index(begin) > text.index(end)
            ):
                raise ValueError("Check existing LoomLedger markers")
            updated = text.split(begin)[0] + block + text.split(end)[1]
        else:
            updated = text + ("\n\n" if text else "") + block + "\n"
        if updated != text:
            changes[path] = updated
    if hook:
        path = root / ".codex/hooks.json"
        config = json.loads(path.read_text()) if path.exists() else {}
        groups = config.setdefault("hooks", {}).setdefault("SessionStart", [])
        command = shlex.join(
            [sys.executable, "-I", "-m", "loomledger.setup", "guide", name, project]
        )
        entry = {"hooks": [{"type": "command", "command": command}]}
        if entry not in groups:
            if any("loomledger.setup" in json.dumps(g) for g in groups):
                raise ValueError("Review existing LoomLedger SessionStart command")
            groups.append(entry)
            changes[path] = json.dumps(config, indent=2) + "\n"
    for path in changes:
        if path.is_symlink() or path.parent.is_symlink():
            raise ValueError("Refusing to edit linked project configuration")
    return changes


async def _local(args, project):
    params = StdioServerParameters(command=sys.executable, args=args)
    async with (
        stdio_client(params) as (read, write),
        ClientSession(read, write) as session,
    ):
        await session.initialize()
        tools = {t.name for t in (await session.list_tools()).tools}
        result = await session.call_tool("memory_projects", {})
        if (
            {
                "memory_bootstrap",
                "memory_commit",
                "memory_brief",
                "memory_save",
                "memory_projects",
            }
            <= tools
            and not result.isError
            and project in result.structuredContent["projects"]
        ):
            check = await session.call_tool(
                "memory_brief", dict(project=project, task="setup", mode="normal")
            )
            if not check.isError:
                return
    raise ValueError("Local MCP project verification failed")


async def _remote(name, project):
    """Use Codex's own OAuth session. Never export its credentials."""
    proc = await asyncio.create_subprocess_exec(
        "codex",
        "app-server",
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        limit=4 * 1024**2,
    )

    async def request(number, method, **params):
        payload = dict(method=method, params=params)
        if number:
            payload["id"] = number
        proc.stdin.write(json.dumps(payload).encode() + b"\n")
        await proc.stdin.drain()
        while number:
            line = await proc.stdout.readline()
            if not line:
                raise ValueError("Codex app-server closed during setup")
            data = json.loads(line)
            if data.get("id") == number and "method" not in data:
                if "error" in data:
                    raise ValueError(f"Codex could not verify {method}")
                return data["result"]

    try:
        await request(
            1,
            "initialize",
            clientInfo=dict(name="loomledger", version="1"),
            capabilities=dict(experimentalApi=True),
        )
        await request(None, "initialized")
        session = await request(
            2, "thread/start", ephemeral=True, config={"features.hooks": False}
        )
        thread = session["thread"]["id"]
        await request(3, "mcpServerStatus/list", threadId=thread, serverName=name)
        for i, (tool, args) in enumerate(
            [
                ("memory_projects", {}),
                ("memory_brief", dict(project=project, task="setup", mode="normal")),
            ],
            4,
        ):
            result = await request(
                i,
                "mcpServer/tool/call",
                threadId=thread,
                server=name,
                tool=tool,
                arguments=args,
            )
            if result.get("isError") or (
                i == 4
                and project
                not in (result.get("structuredContent") or {}).get("projects", [])
            ):
                raise ValueError("Check OAuth access to this project")
    finally:
        if proc.returncode is None:
            proc.terminate()
        await proc.wait()


def _configured(name):
    records = json.loads(subprocess.check_output(["codex", "mcp", "list", "--json"]))
    return next((r for r in records if r["name"] == name), None)


STDIO = ["-I", "-m", "loomledger.setup", "serve"]
DEFAULT = "loomledger"


def _personal(record):
    transport = (record or {}).get("transport") or {}
    args = transport.get("args") or []
    if (
        transport.get("type") == "stdio"
        and transport.get("command") == sys.executable
        and len(args) == 6
        and args[:4] == STDIO
        and Path(args[4]).is_absolute()
    ):
        return args
    return None


def _suffix(project):
    return "loomledger_" + hashlib.sha256(project.encode()).hexdigest()[:10]


def _select(name, project, local=True):
    """Only disambiguate a known personal registration. Never replace another server."""
    if name:
        return name, _configured(name)
    first = _configured(DEFAULT)
    personal = _personal(first)
    if local and project and ((personal and personal[-1] != project) or first is None):
        alternate = _suffix(project)
        other = _configured(alternate)
        if first or other:
            return alternate, other
    return DEFAULT, first


def _require_codex():
    if not shutil.which("codex"):
        raise ValueError(
            "Install the Codex CLI (npm install -g @openai/codex) and reopen your terminal. Try 'loomledger demo' without Codex."
        )


def connection(project=None, name=None):
    _require_codex()
    if not project:
        try:
            project = local_project()
        except ValueError:
            pass
    name, entry = _select(name, project)
    if not entry or not entry.get("enabled"):
        raise ValueError(
            "No enabled LoomLedger connection. Run loomledger setup here or specify --name."
        )
    return name, entry, project


def doctor(project=None, name=None):
    name, entry, project = connection(project, name)
    args = _personal(entry)
    if args:
        if project and args[-1] != project:
            raise ValueError(
                "This registration serves a different project. Check --name or run loomledger setup here."
            )
        project = args[-1]
        if not (Path(args[4]) / "memory.db").is_file():
            raise ValueError(
                "Personal database missing. Check the original --home before running setup again."
            )
        asyncio.run(asyncio.wait_for(_local(args, project), 30))
    elif entry["transport"]["type"] == "streamable_http":
        if not project:
            raise ValueError("Use --project with an authorized project ID.")
        if entry.get("auth_status") != "oauth":
            raise ValueError(f"Run codex mcp login {name} and rerun loomledger doctor.")
        asyncio.run(asyncio.wait_for(_remote(name, project), 60))
    else:
        raise ValueError(
            "Check codex mcp get for a different launcher or interpreter. Rerun setup from the installed LoomLedger environment."
        )
    return dict(
        name=name, project=project, verified=True, transport=entry["transport"]["type"]
    )


async def invoke(args, tool, params):
    async with (
        stdio_client(StdioServerParameters(command=sys.executable, args=args)) as (
            read,
            write,
        ),
        ClientSession(read, write) as session,
    ):
        await session.initialize()
        result = await session.call_tool("memory_" + tool, params)
        if result.isError:
            raise ValueError(result.content[0].text)
        return result.structuredContent


def personal_call(tool, params, name=None):
    name, entry, project = connection(params.get("project"), name)
    args = _personal(entry)
    if not args:
        raise ValueError(
            "For an HTTP server, set LOOMLEDGER_URL and LOOMLEDGER_TOKEN to a scoped device key. Use loomledger doctor to check Codex OAuth."
        )
    if project and args[-1] != project:
        raise ValueError(
            "This registration serves a different project. Run loomledger setup in this checkout."
        )
    if not (Path(args[4]) / "memory.db").is_file():
        raise ValueError(
            "Personal database missing. Check --home before running setup again."
        )
    return asyncio.run(asyncio.wait_for(invoke(args, tool, params), 60))


async def demo():
    """Exercise a real save, process exit and recall without touching user data."""
    with tempfile.TemporaryDirectory() as folder:
        project = "example/widgets"
        args = [*STDIO, folder, project]
        topic = "imports/retries"
        body = "Retry import timeouts twice. Reject malformed rows immediately."
        saved = await invoke(
            args,
            "commit",
            dict(
                project=project,
                topic=topic,
                body=body,
                source="importer.py@sample",
                expected_revision=0,
                kind="decision",
                status="active",
            ),
        )
        recalled = await invoke(
            args, "bootstrap", dict(project=project, task="import timeouts")
        )
        if (
            not recalled["matches"]
            or recalled["matches"][0]["topic"] != topic
            or body not in recalled["matches"][0]["excerpt"]
        ):
            raise ValueError("Demo recall failed")
        print(f"Session 1 saved {topic} v{saved['revision']} and exited.")
        print(
            f"Session 2 asked about import timeouts and found this decision from {recalled['matches'][0]['source']}."
        )
        print(body)
    print(
        "Temporary sample deleted. Run loomledger setup inside your project to connect Codex."
    )


def dashboard(name=None, project=None):
    """Serve the personal store on loopback with an ephemeral scoped key."""
    import socket

    import uvicorn

    from .server import application, issue
    from .store import Store

    _, entry, project = connection(project, name)
    args = _personal(entry)
    if not args:
        raise ValueError(
            "Open your remote server's HTTPS root in a browser to sign in."
        )
    if project and args[-1] != project:
        raise ValueError("Check --project and --name for this connection.")
    path = Path(args[4]) / "memory.db"
    if not path.is_file():
        raise ValueError(
            "Personal database missing. Check --home before running setup again."
        )
    with tempfile.TemporaryDirectory() as auth, socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{sock.getsockname()[1]}/"
        token = issue(auth, "personal", [args[-1]])
        app = application(Store(path), auth, personal=True)
        print(
            f"Open {url} and sign in with this temporary project key. Press Ctrl+C to stop.",
            flush=True,
        )
        print(token, flush=True)
        uvicorn.Server(uvicorn.Config(app, access_log=False, log_level="warning")).run(
            sockets=[sock]
        )


def run(
    project=None,
    name=None,
    url=None,
    home=None,
    agents=False,
    hook=False,
    capture=False,
):
    _require_codex()
    if name is not None and not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]*", name):
        raise ValueError("Use a simple MCP server name")
    try:
        project = local_project(project)
    except ValueError:
        if project or not sys.stdin.isatty():
            raise
        project = input(
            "No usable Git origin. Enter the existing project ID or owner/repository (blank to cancel) > "
        ).strip()
        if not project:
            raise ValueError("Setup cancelled")
        project = local_project(project)
    name, existing = _select(name, project, url is None)
    changes = {}
    if agents or hook or capture:
        try:
            root = Path(git("rev-parse", "--show-toplevel"))
        except (OSError, subprocess.SubprocessError):
            root = Path.cwd()
        changes = _instructions(root, name, project, agents or capture, hook, capture)
    if url is not None:
        parsed = urlsplit(url)
        if parsed.path in ("", "/"):
            url = url.rstrip("/") + "/mcp"
        if (
            home
            or not parsed.hostname
            or parsed.username is not None
            or parsed.query
            or parsed.fragment
            or not (
                parsed.scheme == "https"
                or parsed.scheme == "http"
                and parsed.hostname in {"localhost", "127.0.0.1", "::1"}
            )
        ):
            raise ValueError(
                "Specify a clean HTTPS MCP URL or loopback URL without --home"
            )
        expected = dict(type="streamable_http", url=url)
        add = ["--url", url]
    else:
        directory = (
            (home or Path.home() / ".local/share/loomledger").expanduser().resolve()
        )
        args = [*STDIO, str(directory), project]
        expected = dict(type="stdio", command=sys.executable, args=args)
        add = ["--", sys.executable, *args]
    if existing is not None and (
        not existing["enabled"]
        or any(existing["transport"].get(k) != v for k, v in expected.items())
    ):
        raise ValueError(
            "Different or disabled MCP registration. Choose --name or review codex mcp get."
        )
    if not url:
        asyncio.run(asyncio.wait_for(_local(args, project), 30))
    if existing is None:
        subprocess.run(
            ["codex", "mcp", "add", name, *add], check=True, stdout=sys.stderr
        )
    if url:
        if (_configured(name) or {}).get("auth_status") != "oauth":
            subprocess.run(
                ["codex", "mcp", "login", name], check=True, stdout=sys.stderr
            )
        asyncio.run(asyncio.wait_for(_remote(name, project), 60))
    registered = _configured(name)
    if (
        not registered
        or not registered["enabled"]
        or any(registered["transport"].get(k) != v for k, v in expected.items())
    ):
        raise ValueError(
            "Codex did not persist the registration. Check codex mcp get " + name
        )
    for path, text in changes.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return dict(
        name=name,
        project=project,
        verified=True,
        transport=expected["type"],
        updated=[str(p) for p in changes],
    )


if __name__ == "__main__":
    action, target, project = sys.argv[1:]
    if action == "guide":
        print(_guide(target, project))
    elif action == "serve":
        from .server import application, current
        from .store import Store

        os.umask(0o077)
        folder = Path(target)
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        current.set(
            dict(name="personal", projects=[local_project(project)], readonly=False)
        )
        import logging

        logging.getLogger("mcp.server.lowlevel.server").setLevel(logging.WARNING)
        application(Store(folder / "memory.db"), folder, stdio=True).run(
            transport="stdio"
        )
