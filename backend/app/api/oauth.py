"""MCP discovery, SDK OAuth endpoints and authenticated frontend consent."""

import re

from fastapi import APIRouter, Request
from mcp.server.auth.routes import create_auth_routes, create_protected_resource_routes
from mcp.server.auth.settings import ClientRegistrationOptions, RevocationOptions
from pydantic import AnyHttpUrl, BaseModel, Field
from starlette.responses import JSONResponse
from starlette.routing import Route
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.api.auth import WebUser
from app.core.errors import ApiError
from app.services.auth import AuthService
from app.services.commerce_models import PublicId, StrictBody
from app.services.oauth import OAuthProvider

router = APIRouter(prefix="/api/oauth", tags=["oauth"])


class ConsentRequest(BaseModel):
    client_id: str
    redirect_uri: str
    resource: str
    scope: str


class Decision(StrictBody):
    allow: bool = Field(strict=True)


class Redirect(BaseModel):
    redirect_uri: str


@router.get("/requests/{request_id}")
async def inspect_request(
    request: Request, request_id: PublicId, principal: WebUser
) -> ConsentRequest:
    provider: OAuthProvider = request.app.state.oauth
    row = await provider.request(request_id)
    return ConsentRequest(
        client_id=row["client_id"],
        redirect_uri=row["params"]["redirect_uri"],
        resource=provider.resource,
        scope="mcp",
    )


@router.post("/requests/{request_id}")
async def decide(
    request: Request, request_id: PublicId, principal: WebUser, payload: Decision
) -> Redirect:
    provider: OAuthProvider = request.app.state.oauth
    location = await provider.decide(request_id, principal.user_id, payload.allow)
    return Redirect(redirect_uri=location)


def oauth_routes(provider: OAuthProvider) -> list[Route]:
    issuer = AnyHttpUrl(provider.settings.public_base_url)
    routes = create_auth_routes(
        provider,
        issuer,
        client_registration_options=ClientRegistrationOptions(valid_scopes=["mcp"]),
        revocation_options=RevocationOptions(enabled=True),
    )
    routes.extend(
        create_protected_resource_routes(AnyHttpUrl(provider.resource), [issuer], ["mcp"])
    )
    for route in routes:
        if route.path in {"/authorize", "/token", "/revoke"}:
            route.app = guarded(route.app, provider)
    return routes


def guarded(endpoint: ASGIApp, provider: OAuthProvider) -> ASGIApp:
    async def handle(scope: Scope, receive: Receive, send: Send) -> None:
        request = Request(scope, receive)

        async def bad(error: str) -> None:
            await JSONResponse({"error": error}, status_code=400)(scope, receive, send)

        auth: AuthService = provider.service
        peer = request.client.host if request.client else "unknown"
        try:
            await auth.rate_limit("oauth", peer, auth.settings.auth_rate_limit)
        except ApiError as exc:
            await JSONResponse(
                {"error": "temporarily_unavailable"}, status_code=exc.status, headers=exc.headers
            )(scope, receive, send)
            return
        if (
            request.method == "POST"
            and request.headers.get("content-type", "").split(";")[0]
            != "application/x-www-form-urlencoded"
        ):
            return await bad("invalid_request")
        body = await request.body()
        params = request.query_params if request.method == "GET" else await request.form()
        if any(len(params.getlist(k)) > 1 for k in params):
            return await bad("invalid_request")
        if request.url.path == "/authorize" and params.get("code_challenge_method") != "S256":
            return await bad("invalid_request")
        if request.url.path == "/token":
            if params.get("resource") != provider.resource:
                return await bad("invalid_target")
            if params.get("grant_type") == "authorization_code" and not re.fullmatch(
                r"[A-Za-z0-9._~-]{43,128}", str(params.get("code_verifier", ""))
            ):
                return await bad("invalid_grant")
        consumed = False

        async def replay() -> Message:
            nonlocal consumed
            if consumed:
                return await receive()
            consumed = True
            return {"type": "http.request", "body": body, "more_body": False}

        await endpoint(scope, replay, send)

    return handle
