import pytest

from loomledger.knowledge import capture, feedback, handoff, health, resume, transition
from loomledger.store import Store


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "db", keep=3)


def test_migration(store):
    store.change("p", "a", 0, "old", "body", "source")
    with store.connect() as db:
        db.executescript(
            "DROP TABLE details; DROP TABLE detail_history; DROP TABLE feedback;"
        )
    migrated = Store(store.path)
    assert migrated.read("p", "a", 1)["kind"] == "lesson"
    assert migrated.read("p", "a")["status"] == "active"
    assert migrated.recall("p", "body")
    transition(migrated, "p", "a", 1, "reviewer", "disputed")
    assert not migrated.recall("p")


def test_revision(store):
    args = (store, "p", "a")
    row = capture(
        *args, 0, "author", "summary", "src", evidence={"assertions": {"test": True}}
    )
    assert row["outcome"] == "created"
    assert not store.recall("p")
    assert transition(*args, 1, "reviewer", "verified", {"test": True})["verified_at"]
    assert store.recall("p", "summary")
    with pytest.raises(ValueError, match="conflict"):
        transition(*args, 1, "other", "active")
    assert (
        transition(*args, 2, "reviewer", "verified", {"test": 1})["status"] == "stale"
    )
    assert not store.recall("p")
    assert store.read("p", "a", 2)["verified_at"]
    assert health(store, "p")["review"][0]["status"] == "stale"
    transition(*args, 3, "reviewer", "active")
    feedback(*args, 4, "user", "outdated")
    assert health(store, "p")["review"][0]["flags"] == 1
    assert len(store.history("p", "a")) == 3
    with pytest.raises(ValueError):
        transition(*args, 4, "reviewer", "superseded", replacement="b")
    store.change("p", "b", 0, "writer", "new", "source")
    transition(*args, 4, "reviewer", "superseded", replacement="b")
    assert store.read("p", "a")["evidence"]["replacement"] == "b"
    assert not store.recall("p", "summary")


def test_expiry_and_capture(store):
    args = (store, "p", "a", 0, "writer")
    for body in ("password=example", "User: x\nAssistant: y\nUser: z"):
        with pytest.raises(ValueError):
            capture(*args, body, "source")
    with pytest.raises(ValueError, match="reconsider"):
        capture(*args, "body", "src", "failure")
    capture(
        *args,
        "body",
        "src",
        "failure",
        "active",
        {"reconsider": "after upgrade"},
        "2001-01-01T00:00:00Z",
    )
    assert not store.recall("p")
    assert health(store, "p")["review"]
    with pytest.raises(ValueError, match="Duplicate"):
        capture(store, "p", "b", 0, "writer", "BODY", "source")
    store.change("p", "b", 0, "writer", "BODY", "source")
    assert sorted(health(store, "p")["duplicates"][0]) == ["a", "b"]


def test_resume(store):
    handoff(
        store,
        "p",
        "work",
        0,
        "writer",
        "summary",
        "src",
        "feature",
        "abc",
        ["unit passed"],
        [],
        ["review"],
    )
    assert resume(store, "p", "feature")[0]["evidence"]["tests"] == ["unit passed"]
    assert not resume(store, "p", "main")
    transition(store, "p", "work", 1, "writer", "archived")
    assert not resume(store, "p")
