import secrets

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_missing_secret_fails_without_leaking_input(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("JWT_SECRET", raising=False)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)
    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None, jwt_secret="private-but-too-short")
    assert "private-but-too-short" not in str(error.value)


@pytest.mark.parametrize(
    "overrides",
    [
        {"trusted_hosts": ["*"]},
        {"trusted_hosts": []},
        {"cors_origins": ["*"]},
        {"cors_origins": ["*", "https://frontend.example"]},
        {"mcp_allowed_origins": ["*"]},
        {"cors_origins": ["https://frontend.example/path"]},
        {"cors_origins": ["https://user:password@frontend.example"]},
        {"mongodb_uri": "https://invalid.example"},
        {"avg_speed_kmph": 0},
        {"road_factor": float("nan")},
        {"confirmation_ttl_seconds": 0},
        {"mongodb_db": "invalid/name"},
        {"public_base_url": "https://api.example/?secret=value"},
        {"oauth_clients": {"desktop": ["https://client.example/callback"]}},
        {
            "oauth_clients": {"desktop": ["http://client.example/callback"]},
            "oauth_consent_url": "https://frontend.example/consent",
            "cors_origins": ["https://frontend.example"],
        },
    ],
)
def test_invalid_configuration_fails(overrides: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, env="test", jwt_secret=secrets.token_urlsafe(64), **overrides)


def test_production_requires_database_and_https() -> None:
    values = {
        "env": "production",
        "jwt_secret": secrets.token_urlsafe(64),
        "public_base_url": "https://api.example",
        "trusted_hosts": ["api.example"],
    }
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **values)
    Settings(_env_file=None, mongodb_uri="mongodb+srv://user:password@cluster.example", **values)
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            mongodb_uri="mongodb+srv://user:password@cluster.example",
            cors_origins=["http://frontend.example"],
            **values,
        )
