import json

import pytest

from loomledger import setup


@pytest.fixture
def profile(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(setup.shutil, "which", lambda _: "codex")
    monkeypatch.setattr(setup, "git", lambda *a: str(tmp_path))
    records = {}
    monkeypatch.setattr(setup, "_configured", records.get)
    calls = []

    def invoke(command, **kwargs):
        calls.append(command)
        if command[2] == "add":
            if command[4] == "--":
                transport = dict(type="stdio", command=command[5], args=command[6:])
            else:
                transport = dict(type="streamable_http", url=command[5])
            records[command[3]] = dict(enabled=True, transport=transport)

    async def verify(*args):
        calls.append(args)

    monkeypatch.setattr(setup.subprocess, "run", invoke)
    monkeypatch.setattr(setup, "_local", verify)
    monkeypatch.setattr(setup, "_remote", verify)
    return calls


def test_setup_repeat(profile, tmp_path):
    path = tmp_path / "AGENTS.md"
    path.write_text("# Existing")
    options = dict(project="sample", agents=True, hook=True, home=tmp_path)
    assert len(setup.run(**options)["updated"]) == 2
    assert setup.run(**options)["updated"] == []
    assert path.read_text().startswith("# Existing")
    assert path.read_text().count("loomledger:start") == 1
    assert (
        len(
            json.loads((tmp_path / ".codex/hooks.json").read_text())["hooks"][
                "SessionStart"
            ]
        )
        == 1
    )
    assert len(profile) == 3
    with pytest.raises(ValueError, match="Different"):
        setup.run(project="other", home=tmp_path)


def test_remote(profile):
    setup.run(project="sample", url="https://memory.example/mcp")
    assert profile[1] == ["codex", "mcp", "login", "loomledger"]
    assert profile[2] == ("loomledger", "sample")


@pytest.mark.parametrize(
    "url",
    [
        "http://example.org",
        "https://name@example.org",
        "https://example.org?token=test",
    ],
)
def test_invalid(profile, url):
    with pytest.raises(ValueError):
        setup.run(project="sample", url=url)
    assert not profile


def test_capture_is_opt_in(profile, tmp_path):
    options = dict(project="sample", home=tmp_path)
    setup.run(**options, capture=True)
    path = tmp_path / "AGENTS.md"
    assert "status proposed" in path.read_text()
    assert setup.run(**options, capture=True)["updated"] == []
    setup.run(**options, agents=True)
    assert "status proposed" not in path.read_text()
