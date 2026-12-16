"""Optional OAuth resource server. The operator's IdP owns login and issuance."""

import json
from urllib.parse import urlsplit

import jwt
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey
from cryptography.hazmat.primitives.serialization import load_pem_public_key

from .store import identifier


class Resource:
    def __init__(self, path):
        config = json.loads(path.read_text())
        self.issuer = config["issuer"]
        self.audience = config["resource"]
        url = urlsplit(self.audience)
        if (
            url.scheme != "https"
            or self.audience != f"https://{url.netloc}/mcp"
            or not url.hostname
            or not self.issuer.startswith("https://")
        ):
            raise ValueError("Require HTTPS issuer and https://HOST/mcp resource")
        self.uri = f"https://{url.netloc}/.well-known/oauth-protected-resource"
        self.key = load_pem_public_key(path.with_name("issuer.pem").read_bytes())
        if not isinstance(self.key, RSAPublicKey) or self.key.key_size < 2048:
            raise ValueError("Require an RSA public key of at least 2048 bits")
        self.users = config["subjects"]
        for user in self.users.values():
            identifier(user["name"])
            if not isinstance(user["projects"], list):
                raise ValueError("Expected project list")
            for project in user["projects"]:
                identifier(project)
        self.metadata = {
            "resource": self.audience,
            "authorization_servers": [self.issuer],
            "scopes_supported": ["memory.read", "memory.write"],
            "bearer_methods_supported": ["header"],
        }

    def verify(self, token):
        try:
            claims = jwt.decode(
                token,
                self.key,
                algorithms=["RS256"],
                issuer=self.issuer,
                audience=self.audience,
                options={"require": ["sub", "exp", "iss", "aud", "scope"]},
            )
        except (jwt.InvalidTokenError, TypeError, ValueError):
            return None
        user = self.users.get(claims["sub"])
        scopes = str(claims["scope"]).split()
        if user and "memory.read" in scopes:
            return {
                "name": user["name"],
                "projects": user["projects"],
                "readonly": user.get("write") is not True
                or "memory.write" not in scopes,
            }
        return None
