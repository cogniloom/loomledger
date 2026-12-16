"""Operator-approved checkout checks, invoked explicitly by a local workflow."""

import json
import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from . import evidence
from .store import identifier


def register(commands):
    parser = commands.add_parser(
        "drift", help="Reassess approved evidence in a Git checkout"
    )
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument(
        "--publish", action="store_true", help="Publish active or verified note checks"
    )


def checkout(root):
    process = subprocess.run(
        ["git", "rev-parse", "--show-toplevel", "--abbrev-ref", "HEAD"],
        cwd=root,
        capture_output=True,
        text=True,
        timeout=5,
    )
    parts = process.stdout.splitlines()
    if process.returncode or len(parts) != 2 or Path(parts[0]).resolve() != root:
        raise ValueError("Configure the Git worktree root with a checked-out commit")
    return parts[1], evidence.inspect_check(root, "git:HEAD")


def settings(config):
    path = Path(config).expanduser().resolve(strict=True)
    info = path.stat()
    if (
        not path.is_file()
        or info.st_size > 65536
        or info.st_mode & 0o077
        or (hasattr(os, "getuid") and info.st_uid != os.getuid())
    ):
        raise ValueError("Use a private operator-owned configuration file (0600)")
    document = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(document, dict) or set(document) != {
        "root",
        "project",
        "url",
        "topics",
    }:
        raise ValueError("Expected root, project, url and topics")
    if document["url"] != os.getenv("LOOMLEDGER_URL", "http://127.0.0.1:8765/mcp"):
        raise ValueError("Configured server differs from LOOMLEDGER_URL")
    root = Path(document["root"]).expanduser()
    if not root.is_absolute():
        raise ValueError("Specify an absolute checkout root")
    root = root.resolve(strict=True)
    if path.is_relative_to(root):
        raise ValueError("Keep the approved configuration outside the checkout")
    topics = document["topics"]
    if not isinstance(topics, dict) or not 1 <= len(topics) <= 100:
        raise ValueError("Approve 1-100 topics")
    for topic, checks in topics.items():
        identifier(topic)
        if (
            not isinstance(checks, list)
            or not 1 <= len(checks) <= 32
            or not all(isinstance(k, str) and k for k in checks)
            or len(set(checks)) != len(checks)
        ):
            raise ValueError("Approve 1-32 unique checks per topic")
    return root, identifier(document["project"]), topics


def run(config, publish=False, remote=None):
    if remote is None:
        from .cli import remote
    root, project, topics = settings(config)
    branch, commit = checkout(root)
    results = []
    for topic, checks in topics.items():
        row = remote("read", project=project, topic=topic)
        status = row["status"]
        item = dict(topic=topic, revision=row["revision"], status=status)
        results.append(item)
        if row.get("archived") or status not in ("active", "verified"):
            item["action"] = "skipped"
            continue
        if row.get("expires") and datetime.fromisoformat(
            row["expires"]
        ) <= datetime.now(UTC):
            item["action"] = "expired"
            continue
        expected = row.get("evidence", {}).get("assertions")
        if not isinstance(expected, dict) or set(checks) != set(expected):
            item["action"] = "approval_required"
            continue
        for key in checks:
            if key != "git:HEAD":
                path = root / key.partition(":")[2].partition(":")[0]
                if not path.is_relative_to(root) or path.resolve() != path:
                    raise ValueError("Drift checks require direct checkout paths")
        observations = evidence.observe(root, checks)
        changed = [key for key in checks if observations[key] != expected[key]]
        item["changed"] = changed
        if status == "verified" and not changed:
            item["action"] = "unchanged"
        elif not publish:
            item["action"] = "would_mark_stale" if changed else "would_verify"
        else:
            if checkout(root) != (branch, commit):
                raise ValueError("Checkout changed during assessment. Run drift again.")
            updated = remote(
                "validate",
                project=project,
                topic=topic,
                expected_revision=row["revision"],
                observations=observations,
            )
            item.update(
                status=updated["status"],
                revision=updated["revision"],
                action="published",
            )
    return dict(project=project, branch=branch, commit=commit, results=results)
