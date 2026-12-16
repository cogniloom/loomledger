import subprocess

import pytest

from loomledger.evidence import observe, recheck


def test_observe(tmp_path):
    module = tmp_path / "a.py"
    module.write_text("class A:\n def run(self): return 1\n")
    (tmp_path / "a.json").write_text('{"ports":[42]}')
    checks = ["file:a.py", "symbol:a.py:A.run", "json:a.json:ports.0"]
    original = observe(tmp_path, checks)
    assert all(original.values())
    assert recheck(tmp_path, original)["matched"]
    module.write_text("# comment\n" + module.read_text())
    assert recheck(tmp_path, original)["changed"] == ["file:a.py"]
    module.write_text("pass")
    assert recheck(tmp_path, original)["changed"] == checks[:2]


def test_paths(tmp_path):
    (tmp_path / "outside").symlink_to(tmp_path.parent)
    for check in ("file:../x", "file:/x", "file:outside/x", "run:command"):
        with pytest.raises(ValueError):
            observe(tmp_path, [check])


def test_head(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=test",
            "-c",
            "user.email=test@example.invalid",
            "-c",
            "commit.gpgsign=false",
            "commit",
            "-qm",
            "init",
            "--allow-empty",
        ],
        cwd=tmp_path,
        check=True,
    )
    assert observe(tmp_path, ["git:HEAD"])["git:HEAD"]


def test_yaml(tmp_path):
    pytest.importorskip("yaml")
    (tmp_path / "a.yaml").write_text("service:\n  enabled: true\n")
    assert observe(tmp_path, ["yaml:a.yaml:service.enabled"])[
        "yaml:a.yaml:service.enabled"
    ]
