import json
import subprocess

import pytest

from loomledger import drift, evidence, knowledge
from loomledger.store import Store


@pytest.fixture
def checkout(tmp_path, monkeypatch):
    monkeypatch.delenv("LOOMLEDGER_URL", raising=False)
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
        monkeypatch.delenv(name, raising=False)
    root = tmp_path / "repo"
    root.mkdir()

    def git(*args):
        subprocess.run(
            [
                "git",
                "-c",
                "user.name=test",
                "-c",
                "user.email=test@example.invalid",
                "-c",
                "commit.gpgsign=false",
                "-c",
                "core.hooksPath=/dev/null",
                *args,
            ],
            cwd=root,
            check=True,
        )

    git("init", "-q")
    git("commit", "-qm", "first", "--allow-empty")
    (root / "app.py").write_text("value=1")
    config = tmp_path / "settings"
    config.write_text(
        json.dumps(
            dict(
                root=str(root),
                project="example",
                url="http://127.0.0.1:8765/mcp",
                topics={"value": ["file:app.py"]},
            )
        )
    )
    config.chmod(0o600)
    store = Store(tmp_path / "db")
    args = (store, "example", "value")
    knowledge.capture(
        *args,
        0,
        "author",
        "value",
        "file",
        status="active",
        evidence={"assertions": evidence.observe(root, ["file:app.py"])},
    )

    def remote(tool, project, topic, **kwargs):
        assert (project, topic) == args[1:]
        if tool == "read":
            return store.read(project, topic)
        assert tool == "validate"
        return knowledge.transition(
            *args,
            kwargs["expected_revision"],
            "editor",
            "verified",
            kwargs["observations"],
        )

    return config, git, args, remote


def test_workflow(checkout):
    config, git, args, remote = checkout

    def assess(publish=True):
        return drift.run(config, publish, remote)["results"][0]

    assert assess(False)["action"] == "would_verify"
    assert assess()["status"] == "verified"
    assert assess()["revision"] == 2
    git("checkout", "-qb", "new-feature")
    git("commit", "-qm", "next", "--allow-empty")
    result = drift.run(config, True, remote)
    assert result["branch"] == "new-feature"
    assert result["results"][0]["action"] == "unchanged"
    (config.parent / "repo/app.py").write_text("value=2")
    assert assess(False)["action"] == "would_mark_stale"
    assert assess()["status"] == "stale"
    assert assess()["action"] == "skipped"
    assert assess()["revision"] == 3


@pytest.mark.parametrize("status", ["disputed", "proposed", "archived"])
def test_protected(checkout, status):
    config, _, args, remote = checkout
    knowledge.transition(*args, 1, "editor", status)
    assert drift.run(config, True, remote)["results"][0]["action"] == "skipped"


def test_allowlist(checkout, monkeypatch):
    config, _, args, remote = checkout
    knowledge.capture(
        *args,
        1,
        "editor",
        "value",
        "file",
        status="active",
        evidence={"assertions": {"file:other": None}},
    )
    monkeypatch.setattr(
        evidence, "observe", lambda *a: pytest.fail("unapproved observation")
    )
    assert (
        drift.run(config, True, remote)["results"][0]["action"] == "approval_required"
    )
    config.chmod(0o644)
    with pytest.raises(ValueError, match="private"):
        drift.run(config, True, remote)
    config.chmod(0o600)
    moved = config.rename(config.parent / "repo/settings")
    with pytest.raises(ValueError, match="outside"):
        drift.run(moved, True, remote)


def test_checkout_changed(checkout, monkeypatch):
    config, git, args, remote = checkout
    observe = evidence.observe

    def change(*params):
        result = observe(*params)
        git("checkout", "-qb", "other")
        return result

    monkeypatch.setattr(evidence, "observe", change)
    with pytest.raises(ValueError, match="Checkout changed"):
        drift.run(config, True, remote)
    assert remote("read", "example", "value")["revision"] == 1


def test_redirected_path(checkout):
    config, _, args, remote = checkout
    path = config.parent / "repo/app.py"
    path.rename(path.with_name("other"))
    path.symlink_to("other")
    with pytest.raises(ValueError, match="direct checkout"):
        drift.run(config, True, remote)
