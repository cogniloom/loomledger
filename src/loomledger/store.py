"""One local SQLite database. All changes to a topic share a transaction."""

import re
import sqlite3
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS notes(
 id INTEGER PRIMARY KEY, project TEXT NOT NULL, topic TEXT NOT NULL,
 body TEXT NOT NULL, source TEXT NOT NULL, author TEXT NOT NULL,
 updated TEXT NOT NULL, revision INTEGER NOT NULL, archived INTEGER NOT NULL,
 UNIQUE(project,topic));
CREATE TABLE IF NOT EXISTS history(
 note INTEGER NOT NULL, revision INTEGER NOT NULL, body TEXT NOT NULL,
 source TEXT NOT NULL, author TEXT NOT NULL, updated TEXT NOT NULL,
 archived INTEGER NOT NULL, PRIMARY KEY(note,revision));
CREATE VIRTUAL TABLE IF NOT EXISTS search USING fts5(topic,body,source,tokenize='porter unicode61');
CREATE INDEX IF NOT EXISTS recent ON notes(project,archived,updated);
"""


def identifier(value):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.:/-]{0,199}", value):
        raise ValueError("Expected a project or topic identifier (1-200 characters)")
    return value


def clean(value, size):
    value = value.strip()
    if not value or len(value.encode()) > size or "\0" in value:
        raise ValueError(f"Expected nonempty text up to {size} bytes")
    return value


class Store:
    def __init__(self, path, quota=10000, keep=10, mib=1024):
        self.path = Path(path)
        self.quota, self.keep, self.mib = quota, keep, mib
        if min(quota, keep, mib) < 1:
            raise ValueError("Storage limits must be positive")
        with self.connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA)

    @contextmanager
    def connect(self):
        with closing(sqlite3.connect(self.path, timeout=10)) as db:
            db.row_factory = sqlite3.Row
            pages = self.mib * 1024**2 // db.execute("PRAGMA page_size").fetchone()[0]
            db.execute(f"PRAGMA max_page_count={pages}")
            with db:
                yield db

    def change(self, project, topic, expected, author, body=None, source=None):
        identifier(project)
        identifier(topic)
        archive = body is None
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute(
                "SELECT * FROM notes WHERE project=? AND topic=?", (project, topic)
            ).fetchone()
            rev = old["revision"] if old else 0
            if rev != expected:
                raise ValueError(
                    f"Revision conflict (current {rev}). Read and merge before saving."
                )
            if archive:
                if not old or old["archived"]:
                    raise ValueError("No active note")
                body, source = old["body"], old["source"]
            body, source = clean(body, 8192), clean(source, 512)
            if old and (body, source, archive) == (
                old["body"],
                old["source"],
                old["archived"],
            ):
                return dict(old)
            if (
                not old
                and db.execute(
                    "SELECT count(*) FROM notes WHERE project=?", (project,)
                ).fetchone()[0]
                >= self.quota
            ):
                raise ValueError("Project note quota reached (including archives)")
            now = datetime.now(UTC).isoformat()
            row = db.execute(
                """INSERT INTO notes(project,topic,body,source,author,updated,revision,archived)
                VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(project,topic) DO UPDATE SET
                body=excluded.body,source=excluded.source,author=excluded.author,
                updated=excluded.updated,revision=excluded.revision,archived=excluded.archived
                RETURNING *""",
                (project, topic, body, source, author, now, rev + 1, archive),
            ).fetchone()
            key = row["id"]
            db.execute("DELETE FROM search WHERE rowid=?", (key,))
            if not archive:
                db.execute(
                    "INSERT INTO search(rowid,topic,body,source) VALUES(?,?,?,?)",
                    (key, topic, body, source),
                )
            db.execute(
                "INSERT INTO history SELECT id,revision,body,source,author,updated,archived FROM notes WHERE id=?",
                (key,),
            )
            db.execute(
                "DELETE FROM history WHERE note=? AND revision<=?",
                (key, rev + 1 - self.keep),
            )
            return dict(row)

    def read(self, project, topic, revision=None):
        with self.connect() as db:
            if revision is None:
                row = db.execute(
                    "SELECT * FROM notes WHERE project=? AND topic=?", (project, topic)
                ).fetchone()
            else:
                row = db.execute(
                    """SELECT n.project,n.topic,h.* FROM notes n JOIN history h ON n.id=h.note
                WHERE n.project=? AND n.topic=? AND h.revision=?""",
                    (project, topic, revision),
                ).fetchone()
            if not row:
                raise ValueError("Note or revision not found")
            return dict(row)

    def history(self, project, topic):
        with self.connect() as db:
            return [
                dict(r)
                for r in db.execute(
                    """SELECT h.revision,h.updated,h.author,h.archived,h.source
            FROM history h JOIN notes n ON h.note=n.id WHERE n.project=? AND n.topic=?
            ORDER BY h.revision DESC LIMIT 100""",
                    (project, topic),
                )
            ]

    def recall(self, project, query="", limit=5, archived=False):
        if not 1 <= limit <= 25:
            raise ValueError("Limit must be 1-25")
        with self.connect() as db:
            if query:
                terms = re.findall(r"\w+", clean(query, 512))
                if not terms or archived:
                    raise ValueError(
                        "Use words for active search or an empty query for archives"
                    )
                match = " OR ".join(f'"{t}"' for t in terms[:24])
                rows = db.execute(
                    """SELECT n.topic,n.revision,n.author,n.updated,n.source,
                snippet(search,1,'','',' … ',32) AS excerpt FROM search JOIN notes n
                ON n.id=search.rowid WHERE search MATCH ? AND n.project=? AND n.archived=0
                ORDER BY bm25(search,6,1,2),n.updated DESC LIMIT ?""",
                    (match, project, limit),
                )
            else:
                rows = db.execute(
                    """SELECT topic,revision,author,updated,source,substr(body,1,240) AS excerpt
                FROM notes WHERE project=? AND archived=? ORDER BY updated DESC LIMIT ?""",
                    (project, archived, limit),
                )
            return [dict(r, excerpt=r["excerpt"][:500]) for r in rows]

    def backup(self, dest):
        with open(dest, "xb"):
            pass
        with self.connect() as db, closing(sqlite3.connect(dest)) as out:
            db.backup(out)
            if out.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ValueError("Backup integrity check failed")
