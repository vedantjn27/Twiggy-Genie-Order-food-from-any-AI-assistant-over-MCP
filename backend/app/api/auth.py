"""Browser account and profile routes, plus scoped MCP/evaluation credentials."""

from datetime import UTC
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from app.core.errors import ApiError
from app.domain.catalog import Allergen
from app.domain.constraints import CANONICAL_ALLERGENS
from app.domain.policy import DIETS, Diet
from app.services.accounts import (
    AccessResponse,
    CreatedToken,
    EvalProfile,
    EvalToken,
    Login,
    PhoneApproval,
    Profile,
    ProfileUpdate,
    Revocation,
    Signup,
    TokenLabel,
    TokenPage,
)
from app.services.auth import AuthService, BrowserSession, Principal

router = APIRouter(prefix="/api")
eval_router = APIRouter(prefix="/api/eval", tags=["evaluation"])
REFRESH_COOKIE = "twiggy_refresh"
COOKIE_PATH = "/api/auth"
bearer_scheme = HTTPBearer(auto_error=False)


def get_auth(request: Request) -> AuthService:
    service: AuthService | None = request.app.state.auth
    if service is None:
        raise ApiError(503, "NOT_READY", "Account storage is unavailable.")
    return service


type Auth = Annotated[AuthService, Depends(get_auth)]


async def web_principal(
    service: Auth,
    bearer: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> Principal:
    return await service.authenticate(bearer.credentials if bearer else "", "web")


type WebUser = Annotated[Principal, Depends(web_principal)]


def _peer(request: Request) -> str:
    return request.client.host if request.client is not None else "unknown"


async def _auth_limit(request: Request, service: AuthService) -> None:
    await service.rate_limit("auth", _peer(request), service.settings.auth_rate_limit)


def _session_cookie(response: Response, session: BrowserSession) -> AccessResponse:
    response.set_cookie(
        REFRESH_COOKIE,
        session.refresh_token,
        expires=session.expires_at.astimezone(UTC),
        path=COOKIE_PATH,
        httponly=True,
        secure=True,
        samesite="none",
    )
    return session.response


@router.post("/auth/signup", status_code=201, tags=["auth"])
async def signup(
    request: Request, payload: Signup, response: Response, service: Auth
) -> AccessResponse:
    service.check_origin(request.headers.get("origin"), required=False)
    await _auth_limit(request, service)
    return _session_cookie(response, await service.signup(payload))


@router.post("/auth/login", tags=["auth"])
async def login(
    request: Request, payload: Login, response: Response, service: Auth
) -> AccessResponse:
    service.check_origin(request.headers.get("origin"), required=False)
    await _auth_limit(request, service)
    return _session_cookie(response, await service.login(payload))


@router.post("/auth/refresh", tags=["auth"])
async def refresh(request: Request, response: Response, service: Auth) -> AccessResponse:
    service.check_origin(request.headers.get("origin"), required=True)
    await _auth_limit(request, service)
    return _session_cookie(response, await service.refresh(request.cookies.get(REFRESH_COOKIE)))


@router.post("/auth/logout", status_code=204, tags=["auth"])
async def logout(request: Request, service: Auth) -> Response:
    service.check_origin(request.headers.get("origin"), required=True)
    await service.logout(request.cookies.get(REFRESH_COOKIE))
    response = Response(status_code=204)
    response.delete_cookie(
        REFRESH_COOKIE, path=COOKIE_PATH, httponly=True, secure=True, samesite="none"
    )
    return response


@router.get("/profile", tags=["profile"])
async def profile(service: Auth, principal: WebUser) -> Profile:
    return await service.profile(principal)


@router.put("/profile", tags=["profile"])
async def update_profile(payload: ProfileUpdate, service: Auth, principal: WebUser) -> Profile:
    return await service.update_profile(principal, payload)


@router.put("/profile/phone-approval", tags=["profile"])
async def phone_approval(payload: PhoneApproval, service: Auth, principal: WebUser) -> Profile:
    account = await service.repo.update_profile(
        principal.user_id, {"settings.phone_approval": payload.phone_approval}
    )
    if account is None:
        raise ApiError(401, "UNAUTHORIZED", "An active web account is required.")
    return Profile.model_validate(account.model_dump(include=set(Profile.model_fields)))


@router.post("/tokens", status_code=201, tags=["tokens"])
async def issue_token(payload: TokenLabel, service: Auth, principal: WebUser) -> CreatedToken:
    await service.rate_limit("mcp_issue", principal.user_id, service.settings.auth_rate_limit)
    return await service.create_mcp_token(principal, payload.label)


@router.get("/tokens", tags=["tokens"])
async def list_tokens(
    service: Auth,
    principal: WebUser,
    before: Annotated[str | None, Query(pattern=r"^[a-f0-9]{32}$")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> TokenPage:
    return await service.list_tokens(principal, before, limit)


@router.delete("/tokens", status_code=204, tags=["tokens"])
async def revoke_token(payload: Revocation, service: Auth, principal: WebUser) -> Response:
    await service.revoke_token(principal, payload.id)
    return Response(status_code=204)


@eval_router.post("/token")
async def evaluation_token(request: Request, payload: EvalProfile, service: Auth) -> EvalToken:
    await service.rate_limit("eval", _peer(request), service.settings.eval_rate_limit)
    return EvalToken(token=await service.create_eval_token(payload))


class Metadata(BaseModel):
    cities: list[str]
    cuisines: list[str]
    allergens: list[Allergen]
    diets: list[Diet]
    high_value_threshold: int
    confirmation_ttl_seconds: int


@router.get("/meta", tags=["catalog"])
async def metadata(service: Auth) -> Metadata:
    return Metadata(
        cities=await service.catalog.cities(),
        cuisines=await service.catalog.cuisines(),
        allergens=sorted(CANONICAL_ALLERGENS.values()),
        diets=list(DIETS),
        high_value_threshold=service.settings.high_value_threshold,
        confirmation_ttl_seconds=service.settings.confirmation_ttl_seconds,
    )
