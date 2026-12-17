"""Opt-in OAuth server for small teams with shell access to their deployment."""

import base64
import hashlib
import html
import json
import re
import secrets
import sqlite3
import time
from contextlib import closing, contextmanager
from pathlib import Path
from urllib.parse import parse_qs, unquote_plus, urlencode

from mcp.server.auth.provider import (
    AccessToken,
    AuthorizationCode,
    AuthorizeError,
    RefreshToken,
    RegistrationError,
    TokenError,
    construct_redirect_uri,
)
from mcp.server.auth.routes import build_metadata, create_auth_routes
from mcp.server.auth.settings import ClientRegistrationOptions, RevocationOptions
from mcp.server.transport_security import RequestBodyLimitMiddleware
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken
from pydantic import AnyHttpUrl
from starlette.requests import Request
from starlette.responses import (
    HTMLResponse,
    JSONResponse,
    PlainTextResponse,
    RedirectResponse,
)
from starlette.routing import Route, Router

from .store import identifier

SCOPES = ["memory.read", "memory.write"]
CALLBACK = re.compile(
    r"https://chatgpt\.com/(?:connector_platform_oauth_redirect|connector/oauth/[a-zA-Z0-9_-]+)|http://(?:localhost|127\.0\.0\.1):[0-9]+/(?:oauth/)?callback"
)
HEADERS = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'",
}


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


@contextmanager
def database(directory):
    with closing(sqlite3.connect(Path(directory) / "pairing.db")) as db, db:
        db.execute("PRAGMA max_page_count=8192")
        db.execute(
            """CREATE TABLE IF NOT EXISTS records(kind TEXT, key TEXT, expires INTEGER, data TEXT, PRIMARY KEY(kind,key))"""
        )
        db.execute("CREATE INDEX IF NOT EXISTS expiry ON records(expires)")
        yield db


def put(db, kind, key, data, ttl):
    db.execute("DELETE FROM records WHERE expires<=?", (time.time(),))
    db.execute(
        "INSERT INTO records VALUES (?,?,?,?)",
        (kind, digest(key), int(time.time()) + ttl, json.dumps(data)),
    )


def get(db, kind, key, take=False):
    sql = "DELETE FROM records" if take else "SELECT data FROM records"
    sql += " WHERE kind=? AND key=? AND expires>?"
    row = db.execute(
        sql + (" RETURNING data" if take else ""), (kind, digest(key), time.time())
    ).fetchone()
    return json.loads(row[0]) if row else None


def pair(directory, name, projects, readonly=False, *, role=None):
    if role not in (None, "editor", "reader", "contributor") or (
        readonly and role not in (None, "reader")
    ):
        raise ValueError("Invalid or conflicting pairing role")
    code = secrets.token_urlsafe(24)
    with database(directory) as db:
        put(
            db,
            "pair",
            code,
            dict(
                name=identifier(name),
                projects=list(map(identifier, projects)),
                readonly=readonly or role == "reader",
                **({"role": role} if role == "contributor" else {}),
            ),
            300,
        )
    return code


def sessions(directory, revoke=None):
    with database(directory) as db:
        if revoke:
            db.execute("DELETE FROM records WHERE kind='grant' AND key=?", (revoke,))
        return [
            dict(id=k, expires=t, **json.loads(d))
            for k, t, d in db.execute(
                "SELECT key,expires,data FROM records WHERE kind='grant' AND expires>?",
                (time.time(),),
            )
        ]


class Pairing:
    def __init__(self, directory, origin):
        if not re.fullmatch(r"https://[a-z0-9.-]+(?::[0-9]+)?", origin):
            raise ValueError(
                "Set LOOMLEDGER_ORIGIN to an HTTPS origin without a trailing slash"
            )
        self.directory = directory
        self.origin = origin
        self.uri = origin + "/.well-known/oauth-protected-resource"
        self.resource = origin + "/mcp"
        self.metadata = {
            "resource": self.resource,
            "authorization_servers": [origin],
            "scopes_supported": SCOPES,
            "bearer_methods_supported": ["header"],
        }
        options = ClientRegistrationOptions(
            enabled=True, valid_scopes=SCOPES, default_scopes=SCOPES
        )
        revoke = RevocationOptions(enabled=True)
        issuer = AnyHttpUrl(origin)
        routes = create_auth_routes(
            self, issuer, client_registration_options=options, revocation_options=revoke
        )
        metadata = build_metadata(issuer, None, options, revoke).model_dump(
            mode="json", exclude_none=True
        )
        metadata.update(
            issuer=origin,
            authorization_response_iss_parameter_supported=True,
            token_endpoint_auth_methods_supported=[
                "none",
                "client_secret_post",
                "client_secret_basic",
            ],
        )

        async def discovery(request):
            return JSONResponse(metadata, headers={"Access-Control-Allow-Origin": "*"})

        self.router = Router(
            routes=[
                Route("/.well-known/oauth-authorization-server", discovery),
                Route("/pair", self.consent, methods=["GET", "POST"]),
                *routes,
            ]
        )

        self.routes = RequestBodyLimitMiddleware(self.dispatch, 65536)

    async def dispatch(self, scope, receive, send):
        # The SDK requires client_id in the form even for HTTP Basic and
        # requires the client_secret field on public-client revocations.
        path = scope["path"]
        if path not in ("/token", "/revoke") or scope["method"] != "POST":
            return await self.router(scope, receive, send)
        request = Request(scope, receive)
        if (
            request.headers.get("content-type", "").split(";")[0]
            != "application/x-www-form-urlencoded"
        ):
            return await PlainTextResponse("Expected form", 415)(scope, receive, send)
        try:
            fields = parse_qs(
                (await request.body()).decode(),
                keep_blank_values=True,
                max_num_fields=32,
            )
            if any(len(values) != 1 for values in fields.values()):
                raise ValueError
            if fields.get("resource", [self.resource]) != [self.resource]:
                raise ValueError
            scheme, _, value = request.headers.get("authorization", "").partition(" ")
            if scheme.lower() == "basic":
                client_id = unquote_plus(
                    base64.b64decode(value, validate=True).decode().split(":", 1)[0]
                )
                fields.setdefault("client_id", [client_id])
            if path == "/revoke":
                fields.setdefault("client_secret", [""])
        except ValueError:
            return await JSONResponse({"error": "invalid_request"}, 400)(
                scope, receive, send
            )
        body = urlencode(fields, doseq=True).encode()

        async def replay():
            return {"type": "http.request", "body": body, "more_body": False}

        await self.router(scope, replay, send)

    async def register_client(self, client_info):
        if not client_info.redirect_uris or not all(
            CALLBACK.fullmatch(str(uri)) for uri in client_info.redirect_uris
        ):
            raise RegistrationError(
                "invalid_redirect_uri",
                "Only ChatGPT and local Codex callbacks are enabled",
            )
        if (
            client_info.token_endpoint_auth_method
            not in ("none", "client_secret_basic", "client_secret_post")
            or len(client_info.model_dump_json()) > 4096
        ):
            raise RegistrationError("invalid_client_metadata")
        with database(self.directory) as db:
            if (
                db.execute(
                    "SELECT count(*) FROM records WHERE kind='client' AND expires>?",
                    (time.time(),),
                ).fetchone()[0]
                >= 2000
            ):
                raise RegistrationError(
                    "invalid_client_metadata", "Registration capacity reached"
                )
            put(
                db,
                "client",
                client_info.client_id,
                client_info.model_dump(mode="json"),
                86400 * 365,
            )

    async def get_client(self, client_id):
        with database(self.directory) as db:
            data = get(db, "client", client_id)
            return OAuthClientInformationFull(**data) if data else None

    async def authorize(self, client, params):
        if params.resource not in (None, self.resource) or not re.fullmatch(
            r"[a-zA-Z0-9_-]{43}", params.code_challenge
        ):
            raise AuthorizeError("invalid_request", "Check resource and S256 challenge")
        scopes = params.scopes or (client.scope or "memory.read").split()
        if "memory.read" not in scopes or not set(scopes) <= set(SCOPES):
            raise AuthorizeError("invalid_scope")
        flow = secrets.token_urlsafe(32)
        with database(self.directory) as db:
            data = params.model_dump(mode="json")
            data.update(
                client_id=client.client_id, scopes=scopes, resource=self.resource
            )
            put(db, "pending", flow, data, 600)
        return self.origin + "/pair?flow=" + flow

    async def consent(self, request):
        flow = request.query_params.get("flow", "")
        with database(self.directory) as db:
            data = get(db, "pending", flow)
            if not data:
                return PlainTextResponse(
                    "Link expired. Restart sign-in.", 400, headers=HEADERS
                )
            if request.method == "GET":
                csrf = secrets.token_urlsafe(32)
                response = HTMLResponse(
                    f"""<!doctype html><meta name="viewport" content="width=device-width, initial-scale=1">
                <title>Connect to LoomLedger</title><style>body{{margin:12vh auto;padding:1rem;max-width:29rem;font:17px/1.5 system-ui;color:#17283b}}input,button{{box-sizing:border-box;padding:.8rem;width:100%;margin:.6rem 0;font:inherit}}button{{background:#15594e;color:white;border:0;border-radius:.4rem}}code{{overflow-wrap:anywhere}}</style>
                <h1>Connect to LoomLedger</h1><p>Only continue if you started this connection. The client requests <strong>{html.escape(" and ".join(data["scopes"]))}</strong> within your pairing code's project grants.</p>
                <p>Return to <code>{html.escape(data["redirect_uri"])}</code></p>
                <form method="post"><input type="hidden" name="csrf" value="{csrf}">
                <label>One-time pairing code<input type="password" name="code" required autocomplete="off"></label>
                <button>Approve connection</button></form><small>Open <a href="/" target="_blank" rel="noopener noreferrer">LoomLedger</a> in another tab as an operator and choose Devices → Pair ChatGPT. Or run <code>loomledger pair NAME PROJECT --readonly</code> on the server. Never paste the code in chat. To cancel, close this tab.</small>""",
                    headers=HEADERS,
                )
                response.set_cookie(
                    "__Host-loom",
                    digest(flow + csrf),
                    secure=True,
                    httponly=True,
                    samesite="lax",
                    max_age=600,
                )
                return response
            if (
                request.headers.get("origin") != self.origin
                or request.headers.get("content-type", "").split(";")[0]
                != "application/x-www-form-urlencoded"
            ):
                return PlainTextResponse("Invalid origin or form", 403)
            form = await request.form()
            csrf = request.cookies.get("__Host-loom")
            if not csrf or digest(flow + form.get("csrf", "")) != csrf:
                return PlainTextResponse("Restart sign-in", 403)
            db.execute("BEGIN IMMEDIATE")
            grant = get(db, "pair", form.get("code", "").strip(), True)
            if not grant:
                return PlainTextResponse(
                    "Invalid or expired pairing code. Go back and try again.",
                    403,
                    headers=HEADERS,
                )
            if not get(db, "pending", flow, True):
                return PlainTextResponse("Flow expired", 400)
            subject = secrets.token_urlsafe(24)
            put(db, "grant", subject, grant, 30 * 86400)
            code = secrets.token_urlsafe(32)
            state = data.pop("state", None)
            data.update(subject=subject, expires_at=time.time() + 90)
            put(db, "code", code, data, 90)
            url = construct_redirect_uri(
                data["redirect_uri"], code=code, state=state, iss=self.origin
            )
            return RedirectResponse(url, 303, headers=HEADERS)

    async def load_authorization_code(self, client, authorization_code):
        with database(self.directory) as db:
            data = get(db, "code", authorization_code)
            return AuthorizationCode(code=authorization_code, **data) if data else None

    def exchange(self, kind, value, client, scopes):
        with database(self.directory) as db:
            data = get(db, kind, value, True)
            if (
                not data
                or data["client_id"] != client.client_id
                or not get(db, "grant", data["subject"])
            ):
                raise TokenError("invalid_grant")
            access = secrets.token_urlsafe(32)
            refresh = secrets.token_urlsafe(32)
            common = dict(
                client_id=client.client_id,
                subject=data["subject"],
                resource=self.resource,
                scopes=scopes,
            )
            put(db, "access", access, common, 900)
            put(db, "refresh", refresh, common, 30 * 86400)
            return OAuthToken(
                access_token=access,
                expires_in=900,
                refresh_token=refresh,
                scope=" ".join(scopes),
            )

    async def exchange_authorization_code(self, client, authorization_code):
        return self.exchange(
            "code", authorization_code.code, client, authorization_code.scopes
        )

    async def load_refresh_token(self, client, refresh_token):
        with database(self.directory) as db:
            data = get(db, "refresh", refresh_token)
            return RefreshToken(token=refresh_token, **data) if data else None

    async def exchange_refresh_token(self, client, refresh_token, scopes):
        return self.exchange("refresh", refresh_token.token, client, scopes)

    async def load_access_token(self, token):
        with database(self.directory) as db:
            data = get(db, "access", token)
            return AccessToken(token=token, **data) if data else None

    async def revoke_token(self, token):
        with database(self.directory) as db:
            get(db, "grant", token.subject, True)

    def verify(self, token):
        with database(self.directory) as db:
            data = get(db, "access", token)
            if data and "memory.read" in data["scopes"]:
                user = get(db, "grant", data["subject"])
                if user:
                    user["readonly"] |= "memory.write" not in data["scopes"]
                    return user
