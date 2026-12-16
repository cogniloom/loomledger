"""Structured notes and explicit, caller-attested verification."""

import json
from datetime import UTC, datetime

from .store import clean, identifier, screen

KINDS = (
    "lesson",
    "decision",
    "failure",
    "handoff",
    "convention",
    "fact",
    "procedure",
    "outcome",
)
STATUSES = (
    "proposed",
    "verified",
    "active",
    "stale",
    "disputed",
    "superseded",
    "archived",
)


def checked_evidence(value):
    if not isinstance(value, dict):
        raise ValueError("Expected evidence object")
    encoded = json.dumps(value, allow_nan=False, ensure_ascii=False)
    clean(encoded, 8192)
    screen(encoded)
    return json.loads(encoded)


def timestamp(value):
    if value is None:
        return None
    date = datetime.fromisoformat(value)
    if date.tzinfo is None:
        raise ValueError("Expiry needs a timezone")
    return date.astimezone(UTC).isoformat()


def capture(
    store,
    project,
    topic,
    expected,
    author,
    body,
    source,
    kind="lesson",
    status="proposed",
    evidence=None,
    expires=None,
):
    if kind not in KINDS or status not in ("proposed", "active"):
        raise ValueError("Expected a supported kind and proposed or active status")
    screen(body + "\n" + source + "\n" + topic)
    data = checked_evidence({} if evidence is None else evidence)
    if "replacement" in data:
        raise ValueError("Use a superseded transition to set replacement")
    if "assertions" in data and not isinstance(data["assertions"], dict):
        raise ValueError("Expected assertions object")
    if kind == "failure" and (
        not isinstance(data.get("reconsider"), str) or not data["reconsider"].strip()
    ):
        raise ValueError("Failures need a reconsider condition")
    if kind == "handoff":
        for key in ("branch", "commit"):
            if not isinstance(data.get(key), str) or not data[key].strip():
                raise ValueError("Expected branch and commit")
        for key in ("tests", "pending", "next_steps"):
            if not isinstance(data.get(key), list) or not all(
                isinstance(item, str) and item.strip() for item in data[key]
            ):
                raise ValueError(
                    "Expected lists of tests, pending items and next steps"
                )
    details = dict(
        kind=kind,
        status=status,
        evidence=data,
        verified_at=None,
        expires=timestamp(expires),
    )
    row = store.change(
        project, topic, expected, author, body, source, details=details, selective=True
    )
    return dict(
        row,
        outcome="unchanged"
        if expected == row["revision"]
        else "updated"
        if expected
        else "created",
    )


def current(store, project, topic, expected):
    row = store.read(project, topic)
    if row["revision"] != expected:
        raise ValueError("Revision conflict. Read and merge before saving.")
    return row


def transition(
    store, project, topic, expected, author, status, observations=None, replacement=None
):
    row = current(store, project, topic, expected)
    if status not in STATUSES:
        raise ValueError("Unknown status")
    if status == "archived":
        return store.change(project, topic, expected, author)
    now = datetime.now(UTC).isoformat()
    data = row["evidence"]
    data.pop("replacement", None)
    verified = None
    if status == "verified":
        assertions = data.get("assertions")
        if not assertions or not isinstance(observations, dict):
            raise ValueError(
                "Verification needs stored assertions and supplied observations"
            )
        for key, value in assertions.items():
            if key not in observations or json.dumps(
                value, sort_keys=True
            ) != json.dumps(observations[key], sort_keys=True):
                status = "stale"
                break
        else:
            verified = now
    if status in ("active", "verified") and row["expires"] and row["expires"] <= now:
        raise ValueError("Renew expired evidence before approval")
    if status == "superseded":
        data["replacement"] = identifier(replacement or "")
    details = dict(
        kind=row["kind"],
        status=status,
        evidence=checked_evidence(data),
        verified_at=verified,
        expires=row["expires"],
    )
    return store.change(
        project, topic, expected, author, row["body"], row["source"], details=details
    )


def handoff(
    store,
    project,
    topic,
    expected,
    author,
    body,
    source,
    branch,
    commit,
    tests,
    pending,
    next_steps,
):
    return capture(
        store,
        project,
        topic,
        expected,
        author,
        body,
        source,
        "handoff",
        "active",
        dict(
            branch=branch,
            commit=commit,
            tests=tests,
            pending=pending,
            next_steps=next_steps,
        ),
    )


def resume(store, project, branch="", limit=5):
    if not 1 <= limit <= 25:
        raise ValueError("Limit must be 1-25")
    with store.connect() as db:
        return [
            dict(row, evidence=json.loads(row["evidence"]))
            for row in db.execute(
                """
        SELECT n.*,d.kind,d.status,d.evidence,d.verified_at,d.expires FROM notes n JOIN details d ON n.id=d.note
        WHERE n.project=? AND n.archived=0 AND d.kind='handoff' AND d.status IN ('active','verified')
        AND (d.expires IS NULL OR d.expires>?) AND (?='' OR json_extract(d.evidence,'$.branch')=?)
        ORDER BY n.updated DESC LIMIT ?""",
                (project, datetime.now(UTC).isoformat(), branch, branch, limit),
            )
        ]


def feedback(store, project, topic, expected, author, rating, comment=""):
    if rating not in ("helpful", "unhelpful", "outdated"):
        raise ValueError("Expected helpful, unhelpful or outdated")
    screen(comment)
    with store.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            "SELECT id,revision FROM notes WHERE project=? AND topic=?",
            (project, topic),
        ).fetchone()
        if not row or row["revision"] != expected:
            raise ValueError("Revision conflict or unknown topic")
        db.execute(
            "INSERT OR REPLACE INTO feedback VALUES(?,?,?,?,?,?)",
            (
                row["id"],
                expected,
                author,
                rating,
                clean(comment, 512) if comment else "",
                datetime.now(UTC).isoformat(),
            ),
        )
    return dict(topic=topic, revision=expected, rating=rating)


def health(store, project, limit=25):
    if not 1 <= limit <= 100:
        raise ValueError("Limit must be 1-100")
    with store.connect() as db:
        db.execute("BEGIN")
        counts = dict(
            db.execute(
                """SELECT coalesce(d.status,CASE WHEN archived THEN 'archived' ELSE 'active' END),count(*)
        FROM notes n LEFT JOIN details d ON n.id=d.note WHERE project=? GROUP BY 1""",
                (project,),
            )
        )
        duplicates = [
            json.loads(r[0])
            for r in db.execute(
                """SELECT json_group_array(topic) FROM notes
        WHERE project=? AND archived=0 GROUP BY trim(body) COLLATE NOCASE HAVING count(*)>1 LIMIT ?""",
                (project, limit),
            )
        ]
        review = [
            dict(r)
            for r in db.execute(
                """SELECT topic,n.revision,d.status,d.expires,
        (SELECT count(*) FROM feedback f WHERE f.note=n.id AND f.revision=n.revision AND f.rating!='helpful') AS flags
        FROM notes n LEFT JOIN details d ON d.note=n.id WHERE project=? AND archived=0 AND
        (d.status IN ('proposed','stale','disputed') OR d.expires<=? OR flags>0) ORDER BY n.updated LIMIT ?""",
                (project, datetime.now(UTC).isoformat(), limit),
            )
        ]
    return dict(counts=counts, duplicates=duplicates, review=review)
