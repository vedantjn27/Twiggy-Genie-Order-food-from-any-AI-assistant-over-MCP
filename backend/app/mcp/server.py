"""Authenticated Streamable HTTP transport built with the official MCP SDK."""

from collections.abc import Callable
from urllib.parse import urlsplit

from mcp.server import MCPServer
from mcp.server.auth.middleware.auth_context import AuthContextMiddleware
from mcp.server.auth.middleware.bearer_auth import BearerAuthBackend, RequireAuthMiddleware
from mcp.server.auth.provider import AccessToken, TokenVerifier
from mcp.server.auth.routes import build_resource_metadata_url
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import AnyHttpUrl
from starlette.middleware.authentication import AuthenticationMiddleware
from starlette.routing import Route

from app.core.config import Settings
from app.core.errors import ApiError
from app.domain.rules import AllergenRules
from app.mcp.tools import commerce_tools
from app.services.auth import AuthService
from app.services.commerce import CommerceService

MCP_PATH = "/mcp"


class TwiggyTokenVerifier(TokenVerifier):
    def __init__(self, auth: Callable[[], AuthService | None]) -> None:
        self.auth = auth

    async def verify_token(self, token: str) -> AccessToken | None:
        service = self.auth()
        if service is None:
            return None
        try:
            principal = await service.authenticate(token, "mcp")
        except ApiError:
            return None
        return AccessToken(
            token=token,
            client_id=principal.client_id or principal.user_id,
            subject=principal.user_id,
            scopes=["mcp"],
            claims={"external_grant_id": principal.external_grant_id},
        )


def create_transport(
    settings: Settings,
    auth: Callable[[], AuthService | None],
    commerce: Callable[[], CommerceService | None],
    allergens: AllergenRules,
) -> tuple[MCPServer[None], Route]:
    mcp: MCPServer[None] = MCPServer(
        name=settings.app_name,
        instructions=(
            "Use the authenticated user's catalog and cart. Show the preview and obtain consent "
            "before placement. The receipt distinguishes declared checks from "
            "unverified allergies. "
            "Delivery tracking is simulated."
        ),
        tools=commerce_tools(commerce, allergens),
        subscriptions=False,
    )
    hosts = settings.mcp_allowed_hosts or ["localhost:*", "127.0.0.1:*"]
    public_host = urlsplit(settings.public_base_url).netloc
    transport = mcp.streamable_http_app(
        streamable_http_path=MCP_PATH,
        stateless_http=True,
        json_response=True,
        max_request_body_size=settings.max_request_body_bytes,
        transport_security=TransportSecuritySettings(
            allowed_hosts=list(dict.fromkeys([*hosts, public_host])),
            allowed_origins=list(
                dict.fromkeys([*settings.mcp_allowed_origins, settings.public_base_url])
            ),
        ),
    )
    metadata = (
        build_resource_metadata_url(AnyHttpUrl(settings.public_base_url + MCP_PATH))
        if settings.oauth_clients
        else None
    )
    protected = AuthenticationMiddleware(
        AuthContextMiddleware(
            RequireAuthMiddleware(transport, ["mcp"], resource_metadata_url=metadata)
        ),
        backend=BearerAuthBackend(TwiggyTokenVerifier(auth)),
    )
    return mcp, Route(MCP_PATH, endpoint=protected, name="twiggy_mcp")
