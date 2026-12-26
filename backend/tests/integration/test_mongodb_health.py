"""Opt-in real database verification. Never substitutes a mock for live evidence."""

import os
import secrets

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


@pytest.mark.integration
def test_real_mongodb_readiness() -> None:
    uri = os.environ.get("TEST_MONGODB_URI")
    if not uri:
        pytest.skip("Set TEST_MONGODB_URI to run real database readiness verification")
    settings = Settings(
        _env_file=None,
        env="test",
        jwt_secret=secrets.token_urlsafe(64),
        mongodb_uri=uri,
        mongodb_db=os.environ.get("TEST_MONGODB_DB", "twiggy_test"),
        trusted_hosts=["testserver"],
    )
    with TestClient(create_app(settings)) as client:
        assert client.get("/readyz").status_code == 200
