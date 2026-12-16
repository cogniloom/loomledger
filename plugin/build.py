"""Package an endpoint-specific private Agent Plugins 1.0 ZIP, offline."""

import argparse
import json
import re
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

SOURCE = Path(__file__).resolve().parent / "loomledger"
FILES = ("plugin.json", "assets/knot.svg", "skills/project-memory/SKILL.md")


def build(url, output):
    if (
        not re.fullmatch(r"https://[A-Za-z0-9.-]+(?::[0-9]+)?/mcp", url)
        or urlsplit(url).port == 0
    ):
        raise ValueError(
            "Provide the complete HTTPS /mcp endpoint without credentials or query parameters"
        )
    endpoint = {
        "$schema": "https://agent-plugins.org/schemas/1.0.0/mcp.schema.json",
        "mcpServers": {
            "loomledger": {
                "type": "streamable-http",
                "url": url,
                "extensions": {
                    "com.openai": {
                        "auth": {
                            "type": "oauth",
                            "client": {"mode": "dcr"},
                            "baseScopes": ["memory.read"],
                            "defaultScopes": ["memory.read", "memory.write"],
                        }
                    }
                },
            }
        },
    }
    files = {}
    for name in FILES:
        path = SOURCE / name
        if path.resolve() != path:
            raise ValueError("Package inputs must not be symlinks")
        files[name] = path.read_bytes()
    files["mcp.json"] = (json.dumps(endpoint, indent=2) + "\n").encode()
    if output.suffix != ".zip" or output.resolve().is_relative_to(SOURCE):
        raise ValueError("Choose a .zip outside the package source")
    output.parent.mkdir(exist_ok=True, parents=True)
    with NamedTemporaryFile(dir=output.parent, delete=False) as tmp:
        stage = Path(tmp.name)
    try:
        with ZipFile(stage, "w") as archive:
            for name, data in files.items():
                archive.writestr(
                    ZipInfo("loomledger/" + name), data, compress_type=ZIP_DEFLATED
                )
        stage.replace(output)
    finally:
        stage.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        build(args.url, args.output)
    except ValueError as exc:
        parser.error(str(exc))
