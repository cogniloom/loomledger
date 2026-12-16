import asyncio
import hashlib
import socket
import threading
import time

import httpx
import pytest
import uvicorn

from loomledger.cli import call
from loomledger.server import application, issue
from loomledger.store import Store


@pytest.fixture
def endpoint(tmp_path):
    app = application(Store(tmp_path / "memory.db"), tmp_path)
    server = uvicorn.Server(uvicorn.Config(app, log_level="error", ws="none"))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        worker = threading.Thread(
            target=server.run, kwargs={"sockets": [sock]}, daemon=True
        )
        worker.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                time.sleep(0.05)
            assert server.started
            yield f"http://127.0.0.1:{sock.getsockname()[1]}"
        finally:
            server.should_exit = True
            worker.join(5)


def test_live_clients(endpoint, tmp_path):
    url = endpoint + "/mcp"
    writer = issue(tmp_path, "desktop", ["demo", "shared"])
    reader = issue(tmp_path, "web", ["demo"], True)
    other = issue(tmp_path, "other", ["separate"])
    assert httpx.get(endpoint + "/healthz").json() == {"ok": True}
    assert httpx.post(url).status_code == 401

    def invoke(key, tool, **args):
        return asyncio.run(call(url, key, tool, args))

    async def concurrent():
        return await asyncio.gather(
            *(call(url, key, "projects", {}) for key in [writer, reader, other] * 3)
        )

    assert [x["name"] for x in asyncio.run(concurrent())] == [
        "desktop",
        "web",
        "other",
    ] * 3
    data = dict(
        project="demo",
        topic="disk",
        expected_revision=0,
        source="runbook",
        body="eviction threshold",
    )
    assert invoke(writer, "save", **data)["author"] == "desktop"
    with pytest.raises(ValueError, match="conflict"):
        invoke(writer, "save", **data)
    for key in reader, other:
        with pytest.raises(ValueError, match="Access denied"):
            invoke(key, "save", **data)
    with pytest.raises(ValueError, match="Access denied"):
        invoke(other, "read", project="demo", topic="disk")
    with pytest.raises(ValueError, match="Access denied"):
        invoke(reader, "brief", project="demo", task="disk", shared="shared")
    assert (
        invoke(reader, "search", project="demo", query="eviction")["notes"][0]["topic"]
        == "disk"
    )
    assert invoke(writer, "brief", project="demo", task="disk", shared="shared")[
        "matches"
    ]
    assert invoke(reader, "read", project="demo", topic="disk")["revision"] == 1
    assert invoke(writer, "archive", project="demo", topic="disk", expected_revision=1)[
        "archived"
    ]
    assert len(invoke(reader, "history", project="demo", topic="disk")["history"]) == 2
    assert invoke(reader, "recent", project="demo")["notes"] == []
    (tmp_path / "keys" / hashlib.sha256(reader.encode()).hexdigest()).unlink()
    assert (
        httpx.post(url, headers={"Authorization": "Bearer " + reader}).status_code
        == 401
    )


def test_oauth(tmp_path):
    import json

    import jwt
    from cryptography.hazmat.primitives.asymmetric.rsa import generate_private_key
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
    from starlette.testclient import TestClient

    from loomledger.oauth import Resource

    key = generate_private_key(65537, 2048)
    config = tmp_path / "oauth.json"
    config.write_text(
        json.dumps(
            {
                "issuer": "https://id.example",
                "resource": "https://notes.example/mcp",
                "subjects": {"abc": {"projects": ["p"], "name": "test", "write": True}},
            }
        )
    )
    (tmp_path / "issuer.pem").write_bytes(
        key.public_key().public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo)
    )
    resource = Resource(config)

    def verify(**kwargs):
        claims = {
            "iss": resource.issuer,
            "aud": resource.audience,
            "sub": "abc",
            "scope": "memory.read",
            "exp": int(time.time()) + 600,
        }
        return resource.verify(jwt.encode(claims | kwargs, key, algorithm="RS256"))

    assert verify()["readonly"]
    assert not verify(scope="memory.read memory.write")["readonly"]
    for args in (
        {"exp": 1},
        {"scope": "memory.write"},
        {"aud": "other"},
        {"sub": "someone"},
        {"iss": "other"},
    ):
        assert verify(**args) is None
    with TestClient(application(Store(tmp_path / "memory.db"), tmp_path)) as client:
        assert resource.uri in client.post("/mcp").headers["www-authenticate"]
        assert (
            client.get("/.well-known/oauth-protected-resource").json()
            == resource.metadata
        )
