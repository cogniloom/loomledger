"""Private operator API. Administrative credentials are never valid on MCP."""

import json
import os
import re
import secrets
import sqlite3
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

from starlette.background import BackgroundTask
from starlette.responses import FileResponse, JSONResponse

from .pairing import digest, pair, sessions
from .store import identifier

STATIC = Path(__file__).with_name("static")
HEADERS = {
    "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'; form-action 'self'; style-src 'self'",
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
}


def issue(directory, name, projects, readonly=False, *, role=None):
    role = role or ("reader" if readonly else "editor")
    if role not in ("admin", "reader", "editor", "contributor") or not isinstance(
        projects, list
    ):
        raise ValueError("Invalid grant")
    if role != "admin" and (not projects or len(projects) > 256):
        raise ValueError("Select 1–256 projects")
    name = identifier(name)
    if "/" in name or ":" in name:
        raise ValueError("Provide a simple client name")
    folder = Path(directory) / ("operators" if role == "admin" else "keys")
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    data = dict(
        name=name,
        projects=sorted(set(map(identifier, projects))),
        readonly=role == "reader",
    )
    if role in ("contributor", "admin"):
        data["role"] = role
    token = secrets.token_urlsafe(32)
    with (folder / digest(token)).open("x") as f:
        json.dump(data, f)
    return token


def install(store):
    with store.connect() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS projects(name TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS usage_day(day TEXT,project TEXT,action TEXT,count INTEGER, PRIMARY KEY(day,project,action));
        CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY, created TEXT,actor TEXT,action TEXT,project TEXT);
        """)


def projects(store):
    with store.connect() as db:
        return [
            r[0]
            for r in db.execute(
                "SELECT name FROM projects UNION SELECT project FROM notes ORDER BY 1"
            )
        ]


def record(store, project, action, actor=None, amount=1):
    # Never retain prompts, bodies, or tokens in usage logs.
    now = datetime.now(UTC)
    try:
        with store.connect() as db:
            if actor:
                db.execute(
                    "INSERT INTO audit(created,actor,action,project) VALUES(?,?,?,?)",
                    (now.isoformat(), actor, action, project),
                )
                db.execute(
                    "DELETE FROM audit WHERE id <= (SELECT max(id) - 2000 FROM audit)"
                )
            else:
                db.execute(
                    "INSERT INTO usage_day VALUES(?,?,?,?) ON CONFLICT(day,project,action) DO UPDATE SET count=count+excluded.count",
                    (now.date().isoformat(), project, action, amount),
                )
                db.execute(
                    "DELETE FROM usage_day WHERE day<?",
                    ((now.date() - timedelta(days=89)).isoformat(),),
                )
    except sqlite3.Error:
        # A saturated volume should not block reads or cause a completed write to retry.
        pass


def overview(store, project, offset=0, limit=500):
    from .knowledge import health

    if not 1 <= limit <= 500 or offset < 0:
        raise ValueError("Invalid page")
    with store.connect() as db:
        rows = db.execute(
            """SELECT n.topic,coalesce(d.kind,'lesson') AS kind,
        CASE WHEN n.archived THEN 'archived' WHEN d.expires IS NOT NULL AND julianday(d.expires)<=julianday('now') THEN 'stale' ELSE coalesce(d.status,'active') END AS status,
        n.source,n.revision,n.author,n.updated,substr(n.body,1,240) AS excerpt
        FROM notes n LEFT JOIN details d ON n.id=d.note WHERE n.project=? ORDER BY n.updated DESC,n.id DESC LIMIT ? OFFSET ?""",
            (project, limit, offset),
        )
        notes = list(map(dict, rows))
        total = db.execute(
            "SELECT count(*) FROM notes WHERE project=?", (project,)
        ).fetchone()[0]
        size = db.execute(
            "SELECT page_size*page_count FROM pragma_page_size(),pragma_page_count()"
        ).fetchone()[0]
        metrics = dict.fromkeys(
            [
                "briefs",
                "hits",
                "helpful",
                "unhelpful",
                "resumes",
                "estimated_tokens_trimmed",
            ],
            0,
        )
        metrics.update(
            db.execute(
                "SELECT action,sum(count) FROM usage_day WHERE project=? AND day>=date('now','-29 days') GROUP BY action",
                (project,),
            ).fetchall()
        )
        metrics.update(
            db.execute(
                """SELECT rating,count(*) FROM feedback f JOIN notes n ON n.id=f.note WHERE project=? AND date(f.updated)>=date('now','-29 days') GROUP BY rating""",
                (project,),
            ).fetchall()
        )
    issues = health(store, project)
    issues["stale"] = [row["topic"] for row in notes if row["status"] == "stale"]
    return dict(
        notes=notes,
        total=total,
        bytes=size,
        capacity=store.mib * 1024**2,
        metrics=metrics,
        issues=issues,
    )


def devices(directory):
    items = []
    for kind, folder in (("operator", "operators"), ("key", "keys")):
        for path in (Path(directory) / folder).glob("?" * 64):
            data = json.loads(path.read_text())
            items.append(dict(id=path.name, type=kind, expires=None, **data))
    items.extend(dict(type="oauth", **r) for r in sessions(directory))
    for item in items:
        item.setdefault("role", "reader" if item["readonly"] else "editor")
    return items


def admin(store, directory, action, args):
    if action == "create_project":
        project = identifier(args["project"])
        with store.connect() as db:
            db.execute("INSERT OR IGNORE INTO projects VALUES(?)", (project,))
        return {"project": project}
    if action == "devices":
        return {"devices": devices(directory)}
    if action == "pair_device":
        scope = args["projects"]
        if (
            not os.getenv("LOOMLEDGER_ORIGIN")
            or args["role"] not in ("reader", "contributor", "editor")
            or not isinstance(scope, list)
            or not 1 <= len(scope) <= 256
            or not set(scope) <= set(projects(store))
        ):
            raise ValueError("Check OAuth pairing, role and selected projects")
        return {"code": pair(directory, args["name"], scope, role=args["role"])}
    if action == "issue_device":
        if args["role"] not in ("reader", "editor", "contributor") or not set(
            args["projects"]
        ) <= set(projects(store)):
            raise ValueError("Invalid role or project")
        return {
            "token": issue(directory, args["name"], args["projects"], role=args["role"])
        }
    if action == "revoke_device":
        key = args["id"]
        if not re.fullmatch("[0-9a-f]{64}", key):
            raise ValueError("Invalid grant ID")
        if args["type"] == "oauth":
            sessions(directory, key)
        elif args["type"] in ("key", "operator"):
            (
                Path(directory)
                / ("keys" if args["type"] == "key" else "operators")
                / key
            ).unlink(missing_ok=True)
        else:
            raise ValueError("Invalid device type")
        return {"ok": True}
    if action == "audit":
        with store.connect() as db:
            return {
                "events": [
                    dict(row)
                    for row in db.execute(
                        "SELECT * FROM audit ORDER BY id DESC LIMIT 200"
                    )
                ]
            }
    if action == "backup":
        tmp = tempfile.TemporaryDirectory()
        path = Path(tmp.name) / "loomledger.db"
        store.backup(path)
        return FileResponse(
            path,
            headers=HEADERS,
            filename="loomledger.db",
            background=BackgroundTask(tmp.cleanup),
        )
    raise ValueError("Unknown operation")


def role(user):
    return "reader" if user["readonly"] else user.get("role", "editor")


async def ui(request, store, directory, user, tools):
    try:
        if (
            request.method != "POST"
            or request.headers.get("content-type", "").split(";")[0]
            != "application/json"
        ):
            return JSONResponse({"error": "Use JSON POST"}, 415)
        args = await request.json()
        if not isinstance(args, dict):
            raise ValueError("Expected object")
        action = request.url.path.removeprefix("/ui/")
        if action == "memory_projects":
            result = dict(user, role=role(user))
            if role(user) == "admin" and os.getenv("LOOMLEDGER_ORIGIN"):
                result["pairing_url"] = os.environ["LOOMLEDGER_ORIGIN"] + "/mcp"
        elif action == "overview" and args["project"] in user["projects"]:
            result = overview(
                store, args["project"], args.get("offset", 0), args.get("limit", 500)
            )
        elif action in tools:
            result = tools[action](**args)
        elif role(user) == "admin":
            result = admin(store, directory, action, args)
            if action not in ("devices", "audit"):
                record(store, "-", action, user["name"])
            if isinstance(result, FileResponse):
                return result
        else:
            return JSONResponse({"error": "Access denied"}, 403)
        return JSONResponse(result, headers=HEADERS)
    except (ValueError, TypeError, KeyError, AttributeError, sqlite3.Error) as e:
        return JSONResponse(
            {"error": str(e) if isinstance(e, ValueError) else "Request failed"},
            400,
            headers=HEADERS,
        )
