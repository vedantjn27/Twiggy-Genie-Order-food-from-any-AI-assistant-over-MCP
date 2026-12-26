"""Issue and verify credentials and enforce the account trust boundaries."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from pymongo.errors import DuplicateKeyError

from app.core.clock import Clock
from app.core.config import Settings
from app.core.errors import ApiError
from app.core.security import (
    MCP_PREFIX,
    REFRESH_PREFIX,
    AccessTokens,
    Passwords,
    SessionClaims,
    opaque_token,
    token_digest,
)
from app.db.accounts import AccountsRepository, Grant
from app.db.catalog import CatalogRepository, Document
from app.domain.constraints import normalize_allergies
from app.domain.rules import AllergenRules, language_rules
from app.services.accounts import (
    AccessResponse,
    CreatedToken,
    EvalProfile,
    Login,
    Profile,
    ProfileUpdate,
    Scope,
    Signup,
    TokenKind,
    TokenPage,
)

BROWSER_ORIGIN_ERROR = "The request origin is not allowed for browser sessions."
PROHIBITED_TOKEN = "A valid bearer token with permission for this route is required."


def _unauthorized() -> ApiError:
    return ApiError(401, "UNAUTHORIZED", PROHIBITED_TOKEN, headers={"WWW-Authenticate": "Bearer"})


@dataclass(frozen=True, slots=True)
class Principal:
    user_id: str
    is_eval: bool
    external_grant_id: str | None = None
    client_id: str | None = None


@dataclass(frozen=True, slots=True)
class BrowserSession:
    response: AccessResponse
    refresh_token: str
    expires_at: datetime


class AuthService:
    def __init__(
        self,
        repo: AccountsRepository,
        catalog: CatalogRepository,
        settings: Settings,
        clock: Clock,
        allergen_rules: AllergenRules,
        passwords: Passwords,
    ) -> None:
        self.repo = repo
        self.catalog = catalog
        self.settings = settings
        self.clock = clock
        self.allergen_rules = allergen_rules
        self.passwords = passwords
        self.web_tokens = AccessTokens(
            settings.jwt_secret, settings.public_base_url, settings.access_token_ttl_seconds
        )

    def check_origin(self, origin: str | None, *, required: bool) -> None:
        allowed = {self.settings.public_base_url, *self.settings.cors_origins} - {"*"}
        if (origin is None and required) or (origin is not None and origin not in allowed):
            raise ApiError(403, "ORIGIN_NOT_ALLOWED", BROWSER_ORIGIN_ERROR)

    async def rate_limit(self, category: str, peer: str, limit: int) -> None:
        width = self.settings.rate_limit_window_seconds
        now = self.clock.now()
        start = int(now.timestamp()) // width * width
        end = datetime.fromtimestamp(start + width, UTC)
        key = token_digest(f"{category}:{start}:{peer}")
        if not await self.repo.take_rate_limit(key, limit=limit, expires_at=end):
            retry_after = start + width - int(now.timestamp())
            raise ApiError(
                429,
                "RATE_LIMITED",
                "Try again after the rate limit resets.",
                headers={"Retry-After": str(retry_after)},
            )

    async def _city(self, requested: str) -> str:
        choices = {city.casefold(): city for city in await self.catalog.cities()}
        city = requested.casefold()
        city = language_rules().city_aliases.get(city, city)
        if city not in choices:
            raise ApiError(422, "UNSUPPORTED_CITY", "Choose a city served by Twiggy.")
        return choices[city]

    def _grant(
        self,
        user_id: str,
        kind: TokenKind,
        expires: datetime,
        now: datetime,
        label: str,
        scopes: tuple[Scope, ...] = (),
    ) -> tuple[Grant, str]:
        prefix = REFRESH_PREFIX if kind == "refresh" else MCP_PREFIX
        return Grant(uuid4().hex, user_id, kind, now, expires, label, scopes), opaque_token(prefix)

    def _browser_session(
        self, user_id: str, session_id: str, raw: str, expiry: datetime, now: datetime
    ) -> BrowserSession:
        token = self.web_tokens.issue(SessionClaims(user_id, session_id), now)
        return BrowserSession(
            AccessResponse(access_token=token, expires_in=self.web_tokens.ttl_seconds), raw, expiry
        )

    async def signup(self, payload: Signup) -> BrowserSession:
        now = self.clock.now()
        user_id = uuid4().hex
        expiry = now + timedelta(days=self.settings.refresh_token_ttl_days)
        grant, raw = self._grant(user_id, "refresh", expiry, now, "Browser session")
        account: Document = {
            "_id": user_id,
            "email": payload.email.casefold(),
            "name": payload.name,
            "password_hash": await self.passwords.hash(payload.password.get_secret_value()),
            "created_at": now,
            "is_eval": False,
            "profile_version": 0,
        }
        try:
            await self.repo.create_account_and_grant(account, grant, token_digest(raw))
        except DuplicateKeyError:
            raise ApiError(409, "ACCOUNT_EXISTS", "An account already uses this email.") from None
        return self._browser_session(user_id, grant.id, raw, expiry, now)

    async def login(self, payload: Login) -> BrowserSession:
        row = await self.repo.by_email(payload.email.casefold())
        digest = row.password_hash if row is not None else None
        password = payload.password.get_secret_value()
        if not await self.passwords.verify(password, digest) or row is None or digest is None:
            raise ApiError(401, "UNAUTHORIZED", "Email or password is incorrect.")
        if self.passwords.needs_rehash(digest):
            await self.repo.update_password(
                row.id, digest.get_secret_value(), await self.passwords.hash(password)
            )
        now = self.clock.now()
        expiry = now + timedelta(days=self.settings.refresh_token_ttl_days)
        grant, raw = self._grant(row.id, "refresh", expiry, now, "Browser session")
        await self.repo.issue(grant, token_digest(raw))
        return self._browser_session(row.id, grant.id, raw, expiry, now)

    async def refresh(self, previous: str | None) -> BrowserSession:
        if previous is None or not previous.startswith(REFRESH_PREFIX) or len(previous) > 128:
            raise _unauthorized()
        now = self.clock.now()
        raw = opaque_token(REFRESH_PREFIX)
        row = await self.repo.rotate(token_digest(previous), token_digest(raw), now)
        if row is None or await self.repo.account(row["user_id"], now) is None:
            raise _unauthorized()
        return self._browser_session(row["user_id"], row["_id"], raw, row["expires_at"], now)

    async def logout(self, raw: str | None) -> None:
        if raw is not None and raw.startswith(REFRESH_PREFIX) and len(raw) <= 128:
            await self.repo.close_session(token_digest(raw), self.clock.now())

    async def authenticate(self, bearer: str, scope: Scope) -> Principal:
        if not bearer or len(bearer) > 2048:
            raise _unauthorized()
        now = self.clock.now()
        grant: Document | None = None
        if bearer.startswith(MCP_PREFIX):
            grant = await self.repo.bearer_grant(token_digest(bearer), scope, now)
            user_id = grant["user_id"] if grant else None
            if (
                grant
                and grant.get("resource")
                and (
                    grant["resource"] != self.settings.public_base_url + "/mcp"
                    or grant.get("client_id") not in self.settings.oauth_clients
                )
            ):
                raise _unauthorized()
        elif scope in {"web", "chat"}:
            claims = self.web_tokens.verify(bearer, now)
            if claims is None or not await self.repo.session_is_active(
                claims.user_id, claims.session_id, now
            ):
                raise _unauthorized()
            user_id = claims.user_id
        else:
            raise _unauthorized()
        account = await self.repo.account(user_id, now) if user_id is not None else None
        if account is None or (scope == "web" and account.is_eval):
            raise _unauthorized()
        if grant and grant["kind"] == "mcp":
            return Principal(account.id, account.is_eval, grant["_id"], grant.get("client_id"))
        return Principal(account.id, account.is_eval)

    async def profile(self, principal: Principal) -> Profile:
        account = await self.repo.account(principal.user_id, self.clock.now())
        if account is None or account.is_eval:
            raise _unauthorized()
        return Profile.model_validate(account.model_dump(include=set(Profile.model_fields)))

    async def update_profile(self, principal: Principal, payload: ProfileUpdate) -> Profile:
        if principal.is_eval:
            raise _unauthorized()
        city = await self._city(payload.city)
        allergy = normalize_allergies(payload.allergens, self.allergen_rules)
        address = payload.address.model_dump() if payload.address is not None else None
        if address is not None and address["lat"] is not None:
            address["source"] = "user_coordinates"
        fields: Document = {
            "diet": payload.diet,
            "city": city,
            "allergens": sorted(allergy.declared),
            "unverifiable_allergies": sorted(allergy.unverifiable),
            "address": address,
            "default_budget": payload.default_budget,
        }
        if payload.name is not None:
            fields["name"] = payload.name
        account = await self.repo.update_profile(principal.user_id, fields)
        if account is None:
            raise _unauthorized()
        return Profile.model_validate(account.model_dump(include=set(Profile.model_fields)))

    async def create_mcp_token(self, principal: Principal, label: str) -> CreatedToken:
        now = self.clock.now()
        expires = now + timedelta(days=self.settings.mcp_token_ttl_days)
        grant, raw = self._grant(principal.user_id, "mcp", expires, now, label, ("mcp",))
        await self.repo.issue(grant, token_digest(raw))
        return CreatedToken(id=grant.id, token=raw, label=label, created_at=now, expires_at=expires)

    async def list_tokens(self, principal: Principal, before: str | None, limit: int) -> TokenPage:
        rows = await self.repo.list_mcp_tokens(
            principal.user_id, self.clock.now(), before=before, limit=limit + 1
        )
        items = rows[:limit]
        return TokenPage(items=items, next_cursor=items[-1].id if len(rows) > limit else None)

    async def revoke_token(self, principal: Principal, token_id: str) -> None:
        if not await self.repo.revoke_mcp_token(principal.user_id, token_id, self.clock.now()):
            raise ApiError(404, "NOT_FOUND", "Token was not found.")

    async def create_eval_token(self, payload: EvalProfile) -> str:
        city = await self._city(payload.city)
        allergy = normalize_allergies(payload.allergens, self.allergen_rules)
        now = self.clock.now()
        expiry = now + timedelta(hours=self.settings.eval_token_ttl_hours)
        user_id = uuid4().hex
        grant, raw = self._grant(user_id, "eval", expiry, now, "Evaluation", ("mcp", "chat"))
        account: Document = {
            "_id": user_id,
            "name": "Evaluation user",
            "city": city,
            "diet": payload.diet,
            "allergens": sorted(allergy.declared),
            "unverifiable_allergies": sorted(allergy.unverifiable),
            "default_budget": payload.budget,
            "is_eval": True,
            "profile_version": 1,
            "created_at": now,
            "expires_at": expiry,
        }
        await self.repo.create_account_and_grant(account, grant, token_digest(raw))
        return raw
