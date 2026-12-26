"""Authorization code and rotating MCP credentials for registered public clients."""

import re
from collections.abc import Callable
from datetime import timedelta
from typing import Final
from urllib.parse import urlencode
from uuid import uuid4

from mcp.server.auth.provider import (
    AccessToken,
    AuthorizationCode,
    AuthorizationParams,
    AuthorizeError,
    OAuthAuthorizationServerProvider,
    RefreshToken,
    RegistrationError,
    TokenError,
    construct_redirect_uri,
)
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken
from pymongo.asynchronous.client_session import AsyncClientSession

from app.core.config import Settings
from app.core.errors import ApiError
from app.core.security import MCP_PREFIX, opaque_token, token_digest
from app.db.accounts import Grant
from app.db.catalog import Document
from app.services.auth import AuthService

SCOPE: Final = "mcp"
INVALID_GRANT = "The authorization grant is invalid or expired."


class OAuthProvider(OAuthAuthorizationServerProvider[AuthorizationCode, RefreshToken, AccessToken]):
    def __init__(self, settings: Settings, auth: Callable[[], AuthService | None]):
        self.settings = settings
        self.auth = auth
        self.resource = settings.public_base_url + "/mcp"
        self.clients = {
            key: OAuthClientInformationFull.model_validate(
                {
                    "client_id": key,
                    "redirect_uris": uris,
                    "token_endpoint_auth_method": "none",
                    "scope": SCOPE,
                    "grant_types": ["authorization_code", "refresh_token"],
                    "response_types": ["code"],
                }
            )
            for key, uris in settings.oauth_clients.items()
        }

    @property
    def service(self) -> AuthService:
        auth = self.auth()
        if auth is None:
            raise ApiError(503, "NOT_READY", "Account storage is unavailable.")
        return auth

    async def get_client(self, client_id: str) -> OAuthClientInformationFull | None:
        return self.clients.get(client_id)

    async def register_client(self, client_info: OAuthClientInformationFull) -> None:
        raise RegistrationError(
            "invalid_client_metadata", "Clients are registered through the server configuration."
        )

    async def authorize(
        self, client: OAuthClientInformationFull, params: AuthorizationParams
    ) -> str:
        if params.resource != self.resource:
            raise AuthorizeError("invalid_target", "Use the configured MCP resource.")
        if not params.redirect_uri_provided_explicitly or not re.fullmatch(
            r"[\w-]{43}", params.code_challenge, flags=re.ASCII
        ):
            raise AuthorizeError("invalid_request", "A callback and S256 challenge are required.")
        if params.scopes and params.scopes != [SCOPE]:
            raise AuthorizeError("invalid_scope", "Only MCP access is available.")
        auth = self.service
        key = uuid4().hex
        await auth.repo.database.oauth_requests.insert_one(
            {
                "_id": key,
                "client_id": client.client_id,
                "params": params.model_dump(mode="json"),
                "expires_at": auth.clock.now()
                + timedelta(seconds=self.settings.confirmation_ttl_seconds),
            }
        )
        return self.settings.oauth_consent_url + "?" + urlencode({"request_id": key})

    async def request(self, key: str) -> Document:
        auth = self.service
        row = await auth.repo.database.oauth_requests.find_one(
            {"_id": key, "code_hash": None, "expires_at": {"$gt": auth.clock.now()}}
        )
        if not row or row["client_id"] not in self.clients:
            raise ApiError(404, "NOT_FOUND", "Authorization request was not found or has expired.")
        return row

    async def decide(self, key: str, owner: str, allow: bool) -> str:
        auth = self.service
        row = await self.request(key)
        params = AuthorizationParams.model_validate(row["params"])
        client = self.clients[row["client_id"]]
        if params.resource != self.resource or params.redirect_uri not in (
            client.redirect_uris or []
        ):
            raise ApiError(409, "INVALID_CLIENT", "The client configuration changed.")
        query = {"_id": key, "code_hash": None, "expires_at": {"$gt": auth.clock.now()}}
        if allow:
            code = opaque_token("tgc_")
            result = await auth.repo.database.oauth_requests.update_one(
                query,
                {
                    "$set": {
                        "subject": owner,
                        "code_hash": token_digest(code),
                        "expires_at": auth.clock.now() + timedelta(seconds=60),
                    }
                },
            )
            applied = result.modified_count
            response = {"code": code}
        else:
            deleted = await auth.repo.database.oauth_requests.delete_one(query)
            applied = deleted.deleted_count
            response = {"error": "access_denied"}
        if not applied:
            raise ApiError(409, "REQUEST_USED", "The authorization request is no longer active.")
        if params.state is not None:
            response["state"] = params.state
        return construct_redirect_uri(str(params.redirect_uri), **response)

    async def load_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: str
    ) -> AuthorizationCode | None:
        auth = self.service
        row = await auth.repo.database.oauth_requests.find_one(
            {
                "code_hash": token_digest(authorization_code),
                "client_id": client.client_id,
                "expires_at": {"$gt": auth.clock.now()},
            }
        )
        if not row or row["params"]["resource"] != self.resource:
            return None
        if AuthorizationParams.model_validate(row["params"]).redirect_uri not in (
            client.redirect_uris or []
        ):
            return None
        return AuthorizationCode.model_validate(
            {
                **row["params"],
                "scopes": [SCOPE],
                "subject": row["subject"],
                "code": authorization_code,
                "expires_at": row["expires_at"].timestamp(),
                "client_id": client.client_id,
            }
        )

    def credentials(self) -> tuple[OAuthToken, Document]:
        now = self.service.clock.now()
        access = opaque_token(MCP_PREFIX)
        refresh = opaque_token("tgo_")
        ttl = self.settings.access_token_ttl_seconds
        return OAuthToken(
            access_token=access, refresh_token=refresh, expires_in=ttl, scope=SCOPE
        ), {
            "token_hash": token_digest(access),
            "oauth_refresh_hash": token_digest(refresh),
            "access_expires_at": now + timedelta(seconds=ttl),
        }

    async def exchange_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: AuthorizationCode
    ) -> OAuthToken:
        auth = self.service
        tokens, fields = self.credentials()
        now = auth.clock.now()
        owner = authorization_code.subject
        if not owner or not client.client_id:
            raise TokenError("invalid_grant", INVALID_GRANT)
        grant = Grant(
            uuid4().hex,
            owner,
            "mcp",
            now,
            now + timedelta(days=self.settings.mcp_token_ttl_days),
            f"OAuth · {client.client_id}",
            (SCOPE,),
        )

        async def exchange(session: AsyncClientSession) -> None:
            row = await auth.repo.database.oauth_requests.find_one_and_delete(
                {
                    "code_hash": token_digest(authorization_code.code),
                    "client_id": client.client_id,
                    "subject": owner,
                    "expires_at": {"$gt": auth.clock.now()},
                },
                session=session,
            )
            if not row:
                raise TokenError("invalid_grant", INVALID_GRANT)
            await auth.repo.database.access_tokens.insert_one(
                {
                    **grant.document(fields["token_hash"]),
                    **fields,
                    "resource": self.resource,
                    "client_id": client.client_id,
                },
                session=session,
            )

        async with auth.repo.database.client.start_session() as session:
            await session.with_transaction(exchange)
        return tokens

    async def load_refresh_token(
        self, client: OAuthClientInformationFull, refresh_token: str
    ) -> RefreshToken | None:
        auth = self.service
        row = await auth.repo.database.access_tokens.find_one(
            {
                "oauth_refresh_hash": token_digest(refresh_token),
                "client_id": client.client_id,
                "resource": self.resource,
                "revoked_at": None,
                "expires_at": {"$gt": auth.clock.now()},
            }
        )
        if not row:
            return None
        return RefreshToken(
            token=refresh_token,
            client_id=row["client_id"],
            scopes=[SCOPE],
            subject=row["user_id"],
            resource=self.resource,
            expires_at=int(row["expires_at"].timestamp()),
        )

    async def exchange_refresh_token(
        self, client: OAuthClientInformationFull, refresh_token: RefreshToken, scopes: list[str]
    ) -> OAuthToken:
        auth = self.service
        tokens, fields = self.credentials()
        updated = await auth.repo.database.access_tokens.update_one(
            {
                "oauth_refresh_hash": token_digest(refresh_token.token),
                "client_id": client.client_id,
                "resource": self.resource,
                "revoked_at": None,
                "expires_at": {"$gt": auth.clock.now()},
            },
            {"$set": fields},
        )
        if not updated.modified_count:
            raise TokenError("invalid_grant", INVALID_GRANT)
        return tokens

    async def load_access_token(self, token: str) -> AccessToken | None:
        auth = self.service
        row = await auth.repo.bearer_grant(token_digest(token), "mcp", auth.clock.now())
        if not row or not row.get("client_id") or row.get("resource") != self.resource:
            return None
        return AccessToken(
            token=token,
            client_id=row["client_id"],
            scopes=[SCOPE],
            resource=self.resource,
            subject=row["user_id"],
        )

    async def revoke_token(self, token: AccessToken | RefreshToken) -> None:
        auth = self.service
        field = "token_hash" if isinstance(token, AccessToken) else "oauth_refresh_hash"
        await auth.repo.database.access_tokens.update_one(
            {
                field: token_digest(token.token),
                "client_id": token.client_id,
                "resource": self.resource,
            },
            {"$set": {"revoked_at": auth.clock.now()}},
        )
