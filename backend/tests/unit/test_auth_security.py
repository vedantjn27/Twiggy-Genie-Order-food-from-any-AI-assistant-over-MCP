from datetime import UTC, datetime, timedelta
from secrets import token_urlsafe

import jwt
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.security import AccessTokens, Passwords, SessionClaims
from app.main import create_app


def test_access_jwt_rejects_invalid_signature_audience_algorithm_and_expiry(
    settings: Settings,
) -> None:
    tokens = AccessTokens(settings.jwt_secret, "https://issuer.example", 900)
    now = datetime(2026, 12, 23, tzinfo=UTC)
    claims = SessionClaims("person", "session")
    value = tokens.issue(claims, now)
    assert tokens.verify(value, now) == claims
    assert tokens.verify(value, now + timedelta(seconds=899)) == claims
    assert tokens.verify(value, now + timedelta(seconds=900)) is None
    assert tokens.verify(value, now - timedelta(seconds=1)) is None
    assert (
        AccessTokens(settings.jwt_secret, "https://untrusted.example", 900).verify(value, now)
        is None
    )
    decoded = jwt.decode(value, options={"verify_signature": False})
    decoded["aud"] = "another-client"
    wrong_audience = jwt.encode(decoded, settings.jwt_secret.get_secret_value(), algorithm="HS256")
    assert tokens.verify(wrong_audience, now) is None
    forged = jwt.encode(decoded, token_urlsafe(64), algorithm="HS256")
    assert tokens.verify(forged, now) is None
    wrong_algorithm = jwt.encode(decoded, settings.jwt_secret.get_secret_value(), algorithm="HS512")
    assert tokens.verify(wrong_algorithm, now) is None


async def test_passwords_are_argon2id_with_unique_salts() -> None:
    passwords = Passwords(concurrency=1)
    await passwords.initialize()
    password = token_urlsafe(24)
    first = await passwords.hash(password)
    second = await passwords.hash(password)
    assert first.startswith("$argon2id$")
    assert first != second
    from pydantic import SecretStr

    assert await passwords.verify(password, SecretStr(first))
    assert not await passwords.verify(password + "x", SecretStr(first))
    assert not await passwords.verify(password, None)


def test_eval_endpoint_can_be_disabled(settings: Settings) -> None:
    with TestClient(
        create_app(settings.model_copy(update={"eval_endpoint_enabled": False}))
    ) as client:
        assert client.post("/api/eval/token", json={}).status_code == 404


def test_auth_validation_hides_password_and_rejects_overflow(settings: Settings) -> None:
    with TestClient(create_app(settings)) as client:
        # Validation can be exercised without a DB by injecting a sentinel for the service.
        client.app.state.auth = object()
        secret = "too-short"
        response = client.post(
            "/api/auth/signup",
            json={"email": "case@example.com", "name": "Case", "password": secret},
        )
        assert response.status_code == 422
        assert secret not in response.text
        response = client.post(
            "/api/eval/token", json={"city": "Delhi", "diet": "veg", "budget": 2**63}
        )
        assert response.status_code == 422
