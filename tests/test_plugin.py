import json
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from zipfile import ZipFile

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "plugin/build.py"


def test_package(tmp_path):
    url = "https://memory.example.org/mcp"
    path = tmp_path / "dist/loomledger.zip"
    command = [sys.executable, str(SCRIPT), url, str(path)]
    subprocess.run(command, check=True)
    first = path.read_bytes()
    subprocess.run(command, check=True)
    assert first == path.read_bytes()
    with ZipFile(path) as archive:
        assert sorted(archive.namelist()) == [
            "loomledger/" + p
            for p in (
                "assets/knot.svg",
                "mcp.json",
                "plugin.json",
                "skills/project-memory/SKILL.md",
            )
        ]
        plugin = json.loads(archive.read("loomledger/plugin.json"))
        assert (
            plugin["$schema"]
            == "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"
        )
        assert plugin["name"] == "loomledger" and plugin["version"] == "1.0.0"
        interface = plugin["extensions"]["com.openai"]["interface"]
        assert len(interface["shortDescription"]) <= 30
        for key in ("logo", "composerIcon"):
            svg = ET.fromstring(
                archive.read("loomledger/" + interface[key].removeprefix("./"))
            )
            assert int(svg.attrib["width"]) == int(svg.attrib["height"]) >= 48
        mcp = json.loads(archive.read("loomledger/mcp.json"))
        assert (
            mcp["$schema"] == "https://agent-plugins.org/schemas/1.0.0/mcp.schema.json"
        )
        server = mcp["mcpServers"]["loomledger"]
        assert server["url"] == url and server["type"] == "streamable-http"
        auth = server["extensions"]["com.openai"]["auth"]
        assert auth["type"] == "oauth" and auth["client"] == {"mode": "dcr"}
        skill = archive.read("loomledger/skills/project-memory/SKILL.md").decode()
        _, header, body = skill.split("---", 2)
        meta = yaml.safe_load(header)
        assert meta["name"] == "project-memory" and meta["description"]
        source = (ROOT / "src/loomledger/server.py").read_text()
        assert set(re.findall(r"memory_\w+", body)) <= set(
            re.findall(r"def (memory_\w+)", source)
        )


@pytest.mark.parametrize(
    "url",
    [
        "http://example.org/mcp",
        "https://user@example.org/mcp",
        "https://example.org/mcp?token=bad",
        "https://example.org/",
        "https://example.org:65536/mcp",
    ],
)
def test_reject_endpoint(tmp_path, url):
    path = tmp_path / "plugin.zip"
    assert subprocess.run([sys.executable, str(SCRIPT), url, str(path)]).returncode
    assert not path.exists()
