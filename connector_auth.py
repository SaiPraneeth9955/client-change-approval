"""Single-workspace OAuth provider for the synthetic remote connector."""

import hashlib
import secrets
import time
from urllib.parse import urlencode

from mcp.server.auth.provider import (
    AccessToken,
    AuthorizationCode,
    AuthorizationParams,
    AuthorizeError,
    RefreshToken,
    RegistrationError,
    TokenError,
    construct_redirect_uri,
)
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken
from psycopg.types.json import Jsonb

SCOPE = "changes:draft"
CLAUDE_CALLBACKS = {
    "https://claude.ai/api/mcp/auth_callback",
    "https://claude.com/api/mcp/auth_callback",
}


def secret_id():
    return secrets.token_urlsafe(32)


class ConnectorAuth:
    def __init__(self, db, public_url, demo_key, local_callback=None):
        self.db = db
        self.public_url = public_url
        self.resource = public_url + "/mcp"
        self.demo_key = demo_key
        self.direct_local_access = public_url.startswith(("http://127.0.0.1:", "http://localhost:"))
        self.callbacks = CLAUDE_CALLBACKS | ({local_callback} if local_callback else set())

    def init(self, conn):
        conn.execute("""
            CREATE TABLE IF NOT EXISTS connector_grants (
                kind text NOT NULL, fingerprint text NOT NULL,
                payload jsonb NOT NULL, expires bigint NOT NULL,
                PRIMARY KEY (kind, fingerprint)
            )
        """)

    def _fingerprint(self, value):
        # Rotating the demo key invalidates all previous connector grants.
        return hashlib.sha256(f"{self.demo_key}:{value}".encode()).hexdigest()

    def _save(self, conn, kind, key, payload, lifetime):
        conn.execute(
            "DELETE FROM connector_grants WHERE expires <= %s",
            (int(time.time()),),
        )
        conn.execute(
            "INSERT INTO connector_grants VALUES (%s,%s,%s,%s)",
            (kind, self._fingerprint(key), Jsonb(payload), int(time.time()) + lifetime),
        )

    def _lookup(self, conn, kind, key, *, consume=False):
        query = (
            "DELETE FROM connector_grants WHERE kind=%s AND fingerprint=%s AND expires>%s RETURNING payload"
            if consume else
            "SELECT payload FROM connector_grants WHERE kind=%s AND fingerprint=%s AND expires>%s"
        )
        row = conn.execute(query, (kind, self._fingerprint(key), int(time.time()))).fetchone()
        return row["payload"] if row else None

    async def get_client(self, client_id):
        with self.db() as conn:
            client = self._lookup(conn, "client", client_id)
        return OAuthClientInformationFull.model_validate(client) if client else None

    async def register_client(self, client_info):
        if not client_info.redirect_uris or any(str(uri) not in self.callbacks for uri in client_info.redirect_uris):
            raise RegistrationError("invalid_redirect_uri", "Use the configured Claude callback.")
        with self.db() as conn:
            self._save(conn, "client", client_info.client_id, client_info.model_dump(mode="json"), 30 * 86400)

    async def authorize(self, client, params):
        if params.resource not in (None, self.resource):
            raise AuthorizeError("invalid_request", "Invalid resource.")
        pending = secret_id()
        with self.db() as conn:
            self._save(conn, "pending", pending, {
                "client_id": client.client_id,
                "params": params.model_dump(mode="json"),
            }, 300)
        return self.public_url + "/connector/authorize?" + urlencode({"request": pending})

    def approve(self, pending):
        with self.db() as conn:
            grant = self._lookup(conn, "pending", pending, consume=True)
            if grant is None:
                return None
            params = AuthorizationParams.model_validate(grant["params"])
            code = secret_id()
            authorization = AuthorizationCode(
                code=code,
                scopes=params.scopes or [SCOPE],
                expires_at=time.time() + 90,
                client_id=grant["client_id"],
                code_challenge=params.code_challenge,
                redirect_uri=params.redirect_uri,
                redirect_uri_provided_explicitly=params.redirect_uri_provided_explicitly,
                resource=self.resource,
                subject="demo-workspace",
            )
            self._save(conn, "code", code, authorization.model_dump(mode="json", exclude={"code"}), 90)
        return construct_redirect_uri(str(params.redirect_uri), code=code, state=params.state)

    async def load_authorization_code(self, client, authorization_code):
        with self.db() as conn:
            payload = self._lookup(conn, "code", authorization_code)
        return AuthorizationCode(code=authorization_code, **payload) if payload else None

    def _issue(self, conn, client_id, scopes):
        access, refresh = secret_id(), secret_id()
        for kind, token, lifetime in (("access", access, 3600), ("refresh", refresh, 7 * 86400)):
            self._save(conn, kind, token, {
                "client_id": client_id, "scopes": scopes, "resource": self.resource,
                "expires_at": int(time.time()) + lifetime, "subject": "demo-workspace",
            }, lifetime)
        return OAuthToken(access_token=access, refresh_token=refresh, expires_in=3600, scope=" ".join(scopes))

    async def exchange_authorization_code(self, client, authorization_code):
        with self.db() as conn:
            if not self._lookup(conn, "code", authorization_code.code, consume=True):
                raise TokenError("invalid_grant", "Authorization code was already used or expired.")
            return self._issue(conn, client.client_id, authorization_code.scopes)

    async def load_refresh_token(self, client, refresh_token):
        with self.db() as conn:
            payload = self._lookup(conn, "refresh", refresh_token)
        return RefreshToken(token=refresh_token, **payload) if payload else None

    async def exchange_refresh_token(self, client, refresh_token, scopes):
        with self.db() as conn:
            if not self._lookup(conn, "refresh", refresh_token.token, consume=True):
                raise TokenError("invalid_grant", "Refresh token was already used or expired.")
            return self._issue(conn, client.client_id, scopes)

    async def load_access_token(self, token):
        if self.direct_local_access and secrets.compare_digest(token.encode(), self.demo_key.encode()):
            return AccessToken(token=token, client_id="direct-demo", scopes=[SCOPE], resource=self.resource)
        with self.db() as conn:
            payload = self._lookup(conn, "access", token)
        return AccessToken(token=token, **payload) if payload else None

    async def revoke_token(self, token):
        kind = "access" if isinstance(token, AccessToken) else "refresh"
        with self.db() as conn:
            self._lookup(conn, kind, token.token, consume=True)
