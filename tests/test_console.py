import sqlite3

import pytest
from starlette.testclient import TestClient

from loomledger.cli import restore
from loomledger.identity import canonical
from loomledger.server import application, issue
from loomledger.store import Store


def test_operator_workflow(tmp_path):
    store = Store(tmp_path / "memory.db")
    operator = issue(tmp_path, "owner", [], role="admin")
    with TestClient(application(store, tmp_path)) as client:

        def post(method, token=operator, **args):
            return client.post(
                "/ui/" + method, headers={"Authorization": "Bearer " + token}, json=args
            )

        assert client.get("/").status_code == 200
        assert client.get("/static/app.js").status_code == 200
        assert (
            client.post(
                "/mcp", headers={"Authorization": "Bearer " + operator}
            ).status_code
            == 401
        )
        assert post("create_project", project="example").status_code == 200
        token = post(
            "issue_device", name="junior", role="contributor", projects=["example"]
        ).json()["token"]
        for action in ["backup", "create_project", "audit", "issue_device", "devices"]:
            assert post(action, token).status_code == 403
        note = dict(
            project="example",
            topic="disk",
            expected_revision=0,
            body="Review available disk space first. " * 20,
            source="file.md",
        )
        assert post("memory_commit", token, **note, status="active").status_code == 400
        assert post("memory_commit", token, **note).json()["status"] == "proposed"
        task = dict(project="example", task="disk")
        assert not post("memory_bootstrap", token, **task).json()["matches"]
        review = dict(
            project="example", topic="disk", expected_revision=1, status="active"
        )
        assert post("memory_review", token, **review).status_code == 400
        assert post("memory_review", **review).json()["revision"] == 2
        assert post("memory_bootstrap", token, **task).json()["matches"]
        assert (
            post("memory_bootstrap", token, **task, scopes=["secret"]).status_code
            == 400
        )
        assert post("overview", token, project="other").status_code == 403
        stats = post("overview", token, project="example").json()["metrics"]
        assert (
            stats["hits"] == 1
            and stats["briefs"] == 2
            and stats["estimated_tokens_trimmed"] > 0
        )
        assert post("audit").json()["events"][0]["action"] == "memory_review"
        grant = next(d for d in post("devices").json()["devices"] if d["type"] == "key")
        assert post("revoke_device", type="key", id=grant["id"]).status_code == 200
        assert post("memory_projects", token).status_code == 401
        backup = tmp_path / "backup"
        backup.write_bytes(post("backup").content)
        restored = tmp_path / "restored"
        assert restore(restored, backup)["notes"] == 1
        assert Store(restored / "memory.db").read("example", "disk")["revision"] == 2
        with pytest.raises(ValueError):
            restore(restored, backup)
        with sqlite3.connect(backup) as db:
            assert db.execute("pragma integrity_check").fetchone() == ("ok",)


def test_identity():
    assert canonical("git@github.com:Owner/Project.git") == canonical(
        "https://github.com/owner/project"
    )
    assert (
        canonical("ssh://git@git.example/a/b/name.git")
        == "coding-agent::git.example::a/b::name"
    )
    with pytest.raises(ValueError):
        canonical("/tmp/work")
