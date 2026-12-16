from concurrent.futures import ThreadPoolExecutor

import pytest

from loomledger.store import Store


def test_concurrency(tmp_path):
    store = Store(tmp_path / "memory.db")

    def write(i):
        try:
            return store.change("p", "topic", 0, "writer", str(i), "source")["revision"]
        except ValueError as e:
            assert "conflict" in str(e)
            return 0

    with ThreadPoolExecutor(max_workers=8) as pool:
        assert sum(pool.map(write, range(16))) == 1


def test_lifecycle(tmp_path):
    store = Store(tmp_path / "memory.db", keep=3, quota=1)
    first = store.change("p", "topic", 0, "client", "first", "file")
    assert store.change("p", "topic", 1, "client", "first", "file") == first
    store.change("p", "topic", 1, "client", "second", "file")
    assert not store.recall("p", "first")
    assert store.read("p", "topic", 1)["body"] == "first"
    store.change("p", "topic", 2, "client")
    assert not store.recall("p", "second")
    assert store.recall("p", archived=True)[0]["topic"] == "topic"
    with pytest.raises(ValueError, match="quota"):
        store.change("p", "other", 0, "client", "new", "source")
    store.change("p", "topic", 3, "client", "restored", "file")
    assert [r["revision"] for r in store.history("p", "topic")] == [4, 3, 2]
    with pytest.raises(ValueError):
        store.read("p", "topic", 1)
    backup = tmp_path / "backup.db"
    store.backup(backup)
    assert Store(backup).recall("p", "restored")[0]["revision"] == 4
    with pytest.raises(FileExistsError):
        store.backup(backup)


@pytest.mark.parametrize("body", ["", "x" * 8193, "\x00"])
def test_bad_input(tmp_path, body):
    with pytest.raises(ValueError):
        Store(tmp_path / "notes").change("p", "topic", 0, "client", body, "file")
