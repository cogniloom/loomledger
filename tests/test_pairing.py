import base64
import hashlib
import re
import secrets
from urllib.parse import parse_qs, urlsplit

import pytest
from starlette.testclient import TestClient

from loomledger.pairing import pair
from loomledger.server import application
from loomledger.store import Store


@pytest.mark.parametrize(
    "method", ["none", "client_secret_post", "client_secret_basic"]
)
def test_pair(tmp_path, monkeypatch, method):
    base = "https://memory.example"
    monkeypatch.setenv("LOOMLEDGER_ORIGIN", base)
    app = application(Store(tmp_path / "memory.db"), tmp_path, ["memory.example"])
    with TestClient(app, base_url=base, follow_redirects=False) as c:
        exercise(c, base, lambda: pair(tmp_path, "test", ["demo"], True), method)


def test_pair_contributor(tmp_path, monkeypatch):
    base = "https://memory.example"
    monkeypatch.setenv("LOOMLEDGER_ORIGIN", base)
    app = application(Store(tmp_path / "memory.db"), tmp_path, ["memory.example"])
    with TestClient(app, base_url=base, follow_redirects=False) as c:
        exercise(
            c,
            base,
            lambda: pair(tmp_path, "test", ["demo"], role="contributor"),
            expected=dict(
                name="test", projects=["demo"], readonly=False, role="contributor"
            ),
        )
    with pytest.raises(ValueError):
        pair(tmp_path, "test", ["demo"], True, role="contributor")


def exercise(c, base, make_code, method="client_secret_post", expected=None):
    meta = c.get("/.well-known/oauth-authorization-server").json()
    assert meta["issuer"] == base
    assert (
        c.get("/.well-known/oauth-protected-resource/mcp").json()["resource"]
        == base + "/mcp"
    )
    callback = "https://chatgpt.com/connector_platform_oauth_redirect"
    registration = dict(
        redirect_uris=[callback],
        grant_types=["authorization_code", "refresh_token"],
        response_types=["code"],
        token_endpoint_auth_method=method,
    )
    reg = c.post("/register", json=registration)
    assert reg.status_code == 201
    client = reg.json()["client_id"]
    secret = reg.json().get("client_secret") or ""
    verifier = secrets.token_urlsafe(48)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        .decode()
        .rstrip("=")
    )
    params = dict(
        client_id=client,
        redirect_uri=callback,
        response_type="code",
        resource=base + "/mcp",
        state="test",
        scope="memory.read memory.write",
        code_challenge=challenge,
        code_challenge_method="S256",
    )
    start = c.get("/authorize", params=params)
    assert start.is_redirect
    page = c.get(start.headers["location"])
    assert page.status_code == 200
    csrf = re.search('name="csrf" value="([^"]+)"', page.text)[1]
    result = c.post(
        page.url, headers={"Origin": base}, data={"csrf": csrf, "code": make_code()}
    )
    assert result.status_code == 303
    redirect = result.headers["location"]
    assert redirect.startswith(callback + "?")
    args = parse_qs(urlsplit(redirect).query)
    assert args["state"] == ["test"] and args["iss"] == [base]
    payload = dict(
        client_id=client,
        client_secret=secret,
        code=args["code"][0],
        redirect_uri=callback,
        code_verifier=verifier,
        grant_type="authorization_code",
        resource=base + "/mcp",
    )

    def send(path, fields):
        if method == "client_secret_basic":
            fields.pop("client_id")
            fields.pop("client_secret")
            return c.post(path, data=fields, auth=(client, secret))
        if method == "none":
            fields.pop("client_secret")
        return c.post(path, data=fields)

    exchange = send("/token", payload)
    assert exchange.status_code == 200
    tokens = exchange.json()
    headers = {
        "Authorization": "Bearer " + tokens["access_token"],
        "Accept": "application/json, text/event-stream",
    }
    response = c.post(
        "/mcp",
        headers=headers,
        json=dict(
            jsonrpc="2.0",
            id=1,
            method="tools/call",
            params=dict(name="memory_projects", arguments={}),
        ),
    )
    assert response.status_code == 200
    assert response.json()["result"]["structuredContent"] == (
        expected or dict(name="test", projects=["demo"], readonly=True)
    )
    refresh = send(
        "/token",
        fields=dict(
            client_id=client,
            client_secret=secret,
            grant_type="refresh_token",
            refresh_token=tokens["refresh_token"],
        ),
    )
    assert refresh.status_code == 200
    revoke = send(
        "/revoke",
        fields=dict(
            client_id=client,
            client_secret=secret,
            token=refresh.json()["refresh_token"],
        ),
    )
    assert revoke.status_code == 200
    assert c.post("/mcp", headers=headers).status_code == 401


def test_dashboard_pairing(tmp_path, monkeypatch):
    from loomledger.operations import issue

    origin = "https://memory.example"
    admin = issue(tmp_path, "owner", [], role="admin")
    editor = issue(tmp_path, "editor", ["demo"])
    monkeypatch.setenv("LOOMLEDGER_ORIGIN", origin)
    app = application(Store(tmp_path / "memory.db"), tmp_path, ["memory.example"])
    with TestClient(app, base_url=origin, follow_redirects=False) as c:

        def post(action, token=admin, **data):
            return c.post(
                "/ui/" + action, json=data, headers={"Authorization": "Bearer " + token}
            )

        assert post("create_project", project="demo").is_success
        assert post("memory_projects").json()["pairing_url"] == origin + "/mcp"
        params = dict(name="test", projects=["demo"], role="reader")
        assert post("pair_device", editor, **params).status_code == 403
        for invalid in [
            dict(role="admin"),
            dict(projects=[]),
            dict(projects=["another"]),
        ]:
            assert post("pair_device", **(params | invalid)).status_code == 400

        def generate():
            res = post("pair_device", **params)
            assert res.headers["cache-control"] == "no-store"
            assert res.json()["code"] not in post("audit").text
            return res.json()["code"]

        exercise(c, origin, generate)
        monkeypatch.delenv("LOOMLEDGER_ORIGIN")
        assert post("pair_device", **params).status_code == 400
