import importlib.util
import json
import os
import shutil
import sqlite3
import sys
import time
from pathlib import Path

import pytest

from loomledger.store import Store

spec = importlib.util.spec_from_file_location(
    "hosting", Path(__file__).parents[1] / "scripts/hosting.py"
)
host = importlib.util.module_from_spec(spec)
spec.loader.exec_module(host)


@pytest.fixture
def registry(tmp_path):
    db = host.registry(tmp_path / "private")
    host.reserve(db, "demo", "demo.example.org", 19777)
    yield db, db.execute("SELECT * FROM tenants").fetchone()
    db.close()


def test_reservations(registry):
    db, _ = registry
    for args in [
        ("demo", "b.example.org", 19778),
        ("b", "demo.example.org", 19778),
        ("b", "b.example.org", 19777),
    ]:
        with pytest.raises(sqlite3.IntegrityError):
            host.reserve(db, *args)
    with pytest.raises(ValueError):
        host.reserve(db, "../path", "b.example.org", 19778)


@pytest.mark.skipif(not shutil.which("docker"), reason="requires Compose config")
def test_compose(registry):
    _, tenant = registry
    config = json.loads(host.compose(tenant, "config", "--format", "json"))
    assert config["name"] == "loom-demo"
    ledger = config["services"]["ledger"]
    assert ledger["command"][-1] == "demo.example.org"
    assert len(ledger["ports"]) == 1
    assert ledger["ports"][0]["host_ip"] == "127.0.0.1"
    assert str(ledger["ports"][0]["published"]) == "19777"
    assert config["volumes"]["ledger"]["name"] == "loom-demo_ledger"


def test_one_time(registry, monkeypatch):
    db, tenant = registry
    monkeypatch.setattr(host, "compose", lambda *a: b"placeholder-grant\n")
    code = host.invite(db, tenant)
    assert (
        b"placeholder-grant"
        not in db.execute("SELECT grant FROM invites").fetchone()[0]
    )
    assert json.loads(host.redeem(db, code)) == {
        "url": "https://demo.example.org/",
        "token": "placeholder-grant",
    }
    with pytest.raises(ValueError):
        host.redeem(db, code)
    code = host.invite(db, tenant)
    monkeypatch.setattr(host.time, "time", lambda now=time.time(): now + 86500)
    with pytest.raises(ValueError):
        host.redeem(db, code)


def test_backup_drill(tmp_path, registry, monkeypatch):
    _, tenant = registry
    store = Store(tmp_path / "db")
    store.change("p", "topic", 0, "writer", "body", "source")
    file = tmp_path / "snapshot"
    store.backup(file)
    monkeypatch.setattr(
        host, "compose", lambda *args, stdout: stdout.write(file.read_bytes())
    )
    monkeypatch.setenv(
        "PATH", str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"]
    )
    saved = host.backup(tmp_path, tenant)
    assert host.drill(saved) == 1
    monkeypatch.setattr(host, "compose", lambda *args, stdout: stdout.write(b"broken"))
    with pytest.raises(sqlite3.DatabaseError):
        host.backup(tmp_path, tenant)
    assert host.snapshots(tmp_path, tenant) == [saved]


def test_provision_and_status(tmp_path, monkeypatch, capsys):
    calls = []

    def fake_compose(tenant, *args, **kwargs):
        calls.append((tenant["name"], args))
        return b"healthy\n"

    monkeypatch.setattr(host, "compose", fake_compose)
    monkeypatch.setattr(host.os, "umask", lambda mask: None)
    base = ["hosting.py", "--state", str(tmp_path / "private")]
    monkeypatch.setattr(
        sys, "argv", base + ["provision", "studio", "studio.example.org", "19001"]
    )
    host.main()
    assert calls[0][0] == "studio" and "--wait" in calls[0][1]
    monkeypatch.setattr(sys, "argv", base + ["status"])
    with pytest.raises(SystemExit) as exc:
        host.main()
    assert exc.value.code == 1
    assert json.loads(capsys.readouterr().out)["backup_age_seconds"] is None
