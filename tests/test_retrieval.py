import json

import pytest

from loomledger.retrieval import BUDGETS, brief, search
from loomledger.store import Store


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "db")
    for p in ("app", "other", "org"):
        s.change(
            p, "invoice", 0, "tester", "Use sendInvoice for invoice mail", "mail.py"
        )
    s.change("app", "misc", 0, "tester", "invoice " * 80, "legacy.py")
    return s


def test_rank(store):
    assert search(store, "app", "sendInvoice invoice", explain=True)[0]["explain"][
        "symbol"
    ]
    assert search(store, "app", "invoice", paths=["legacy.py"])[0]["topic"] == "misc"
    assert not search(store, "app", "invoice", kind="decision")
    assert not brief(store, "app", "invoice")["shared_matches"]
    assert [
        r["project"]
        for r in brief(store, "app", "invoice", scopes=["org"])["shared_matches"]
    ] == ["org"]


@pytest.mark.parametrize("mode", BUDGETS)
def test_budget(store, mode):
    store.change("app", "invoice", 1, "tester", "invoice" + "🍕\n" * 900, "mail.py")
    result = brief(store, "app", "invoice", mode=mode)
    assert result["matches"]
    assert (
        len(json.dumps(result, ensure_ascii=False, separators=(",", ":")).encode())
        <= BUDGETS[mode]
    )


@pytest.mark.parametrize(
    "status", ["stale", "disputed", "proposed", "superseded", "active"]
)
def test_filtered(store, status):
    with store.connect() as db:
        db.execute(
            "UPDATE details SET status=?,expires=?",
            (status, "2001-01-01" if status == "active" else None),
        )
    assert not search(store, "app", "invoice", paths=["legacy.py"])


def test_offline(store, monkeypatch):
    monkeypatch.delenv("LOOMLEDGER_MODEL", raising=False)
    with pytest.raises(ValueError, match="LOOMLEDGER_MODEL"):
        search(store, "app", "invoice", semantic=True)


def test_cache_isolation(store, monkeypatch):
    from loomledger import retrieval

    class Vector(list):
        def __matmul__(self, other):
            return sum(a * b for a, b in zip(self, other, strict=True))

    class Model:
        encoded = []

        def encode(self, texts, normalize_embeddings):
            self.encoded.extend(texts)
            return [Vector([1.0, 0.0]) for _ in texts]

    monkeypatch.setattr(retrieval, "_model", lambda _: Model())
    monkeypatch.setenv("LOOMLEDGER_MODEL", "fixture")
    for scope in ("app", "app", "org"):
        assert search(store, scope, "billing", semantic=True)
    assert len(Model.encoded) == 6
    store.change("app", "misc", 1, "tester", "changed", "legacy.py")
    search(store, "app", "billing", semantic=True)
    assert len(Model.encoded) == 8


def test_abstain(store):
    assert not search(store, "app", "how can we fix this")
    assert not search(store, "app", "mail unrelated")


def test_stemmed_coverage(store):
    store.change(
        "app", "queue", 0, "tester", "Delivering letters with retries", "mail.py"
    )
    assert search(store, "app", "deliver letter")[0]["topic"] == "queue"
