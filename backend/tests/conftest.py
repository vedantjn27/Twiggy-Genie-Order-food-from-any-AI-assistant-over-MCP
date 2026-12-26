"""Tests use explicit settings and never read developer credentials."""

import secrets

import pytest
from pydantic import SecretStr

from app.core.config import Settings


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None,
        env="test",
        jwt_secret=SecretStr(secrets.token_urlsafe(64)),
        mongodb_uri=SecretStr(""),
        trusted_hosts=["testserver", "localhost"],
        cors_origins=["https://frontend.example"],
        max_request_body_bytes=1024,
        api_docs_enabled=False,
    )
