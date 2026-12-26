"""Password hashing, access JWTs, and random opaque credentials."""

import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta

import jwt
from anyio import CapacityLimiter, to_thread
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from pydantic import SecretStr

JWT_AUDIENCE = "twiggy-web"
JWT_ALGORITHM = "HS256"
MCP_PREFIX = "twg_"
REFRESH_PREFIX = "tgr_"


class Passwords:
    def __init__(self, concurrency: int) -> None:
        self.hasher = PasswordHasher()
        self.limiter = CapacityLimiter(concurrency)
        self.dummy_hash: str | None = None

    async def initialize(self) -> None:
        self.dummy_hash = await self.hash(secrets.token_urlsafe(32))

    async def hash(self, value: str) -> str:
        return await to_thread.run_sync(self.hasher.hash, value, limiter=self.limiter)

    async def verify(self, value: str, digest: SecretStr | None) -> bool:
        candidate = digest.get_secret_value() if digest is not None else self.dummy_hash
        if candidate is None:
            raise RuntimeError("Password verification has not been initialized.")
        try:
            await to_thread.run_sync(self.hasher.verify, candidate, value, limiter=self.limiter)
        except (InvalidHashError, VerificationError):
            return False
        return digest is not None

    def needs_rehash(self, digest: SecretStr) -> bool:
        return self.hasher.check_needs_rehash(digest.get_secret_value())


def opaque_token(prefix: str) -> str:
    return prefix + secrets.token_urlsafe(32)


def token_digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class SessionClaims:
    user_id: str
    session_id: str


@dataclass(frozen=True, slots=True)
class AccessTokens:
    secret: SecretStr
    issuer: str
    ttl_seconds: int

    def issue(self, claims: SessionClaims, now: datetime) -> str:
        return jwt.encode(
            {
                "sub": claims.user_id,
                "sid": claims.session_id,
                "iss": self.issuer,
                "aud": JWT_AUDIENCE,
                "iat": int(now.timestamp()),
                "exp": int((now + timedelta(seconds=self.ttl_seconds)).timestamp()),
            },
            self.secret.get_secret_value(),
            algorithm=JWT_ALGORITHM,
        )

    def verify(self, value: str, now: datetime) -> SessionClaims | None:
        try:
            claims = jwt.decode(
                value,
                self.secret.get_secret_value(),
                algorithms=[JWT_ALGORITHM],
                issuer=self.issuer,
                audience=JWT_AUDIENCE,
                options={
                    "require": ["sub", "sid", "iss", "aud", "iat", "exp"],
                    "verify_exp": False,
                    "verify_iat": False,
                },
            )
        except jwt.InvalidTokenError:
            return None
        issued, expires, session_id = claims["iat"], claims["exp"], claims["sid"]
        if (
            type(issued) is not int
            or type(expires) is not int
            or not issued <= now.timestamp() < expires
            or not 0 < expires - issued <= self.ttl_seconds
            or not isinstance(session_id, str)
            or not session_id
        ):
            return None
        return SessionClaims(claims["sub"], session_id)
