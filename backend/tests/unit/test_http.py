import logging
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient
from starlette.types import Message

from app.core.config import Settings
from app.core.logging import JsonFormatter
from app.main import create_app


def test_health_is_live_but_unconfigured_database_is_not_ready(settings: Settings) -> None:
    with TestClient(create_app(settings)) as client:
        response = client.get("/healthz")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}
        assert len(response.headers["x-request-id"]) == 32
        assert response.headers["cache-control"] == "no-store"
        response = client.get("/readyz")
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "NOT_READY"


def test_successful_database_ping_enables_readiness(settings: Settings) -> None:
    app = create_app(settings)
    app.state.database.ping = AsyncMock(return_value=True)
    with TestClient(app) as client:
        response = client.get("/readyz")
        assert response.status_code == 200
        assert response.json() == {"status": "ready"}
    app.state.database.ping.assert_awaited_once()


def test_cors_and_host_restrictions(settings: Settings) -> None:
    with TestClient(create_app(settings)) as client:
        response = client.options(
            "/healthz",
            headers={"Origin": "https://frontend.example", "Access-Control-Request-Method": "GET"},
        )
        assert response.headers["access-control-allow-origin"] == "https://frontend.example"
        response = client.get("/healthz", headers={"Origin": "https://untrusted.example"})
        assert "access-control-allow-origin" not in response.headers
        assert client.get("/healthz", headers={"Host": "untrusted.example"}).status_code == 400


def test_development_wildcard_cors_disables_credentials(settings: Settings) -> None:
    settings = Settings.model_validate(
        {**settings.model_dump(), "env": "development", "cors_origins": ["*"]}
    )
    with TestClient(create_app(settings)) as client:
        response = client.options(
            "/healthz",
            headers={"Origin": "https://arbitrary.example", "Access-Control-Request-Method": "GET"},
        )
        assert response.status_code == 200
        assert response.headers["access-control-allow-origin"] == "*"
        assert "access-control-allow-credentials" not in response.headers


def test_body_limit_and_unimplemented_routes(settings: Settings) -> None:
    with TestClient(create_app(settings)) as client:
        response = client.post("/api/cart/items", content=b"a" * 1025)
        assert response.status_code == 413
        assert response.json()["error"]["code"] == "REQUEST_TOO_LARGE"
        response = client.get("/api/nonexistent-route")
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "NOT_FOUND"
        assert client.get("/docs").status_code == 404


def test_internal_error_does_not_disclose_details(settings: Settings) -> None:
    app = create_app(settings)

    @app.get("/failure")
    async def failure() -> None:
        raise RuntimeError("mongodb://private-password@example")

    with TestClient(app) as client:
        response = client.get("/failure", headers={"Origin": "https://frontend.example"})
        assert response.status_code == 500
        assert "private-password" not in response.text
        assert response.json()["error"]["code"] == "INTERNAL_ERROR"
        assert response.headers["access-control-allow-origin"] == "https://frontend.example"


async def test_chunked_body_cannot_bypass_limit(settings: Settings) -> None:
    app = create_app(settings)
    messages = iter(
        [
            {"type": "http.request", "body": b"a" * 600, "more_body": True},
            {"type": "http.request", "body": b"b" * 600, "more_body": False},
        ]
    )
    sent: list[Message] = []

    async def receive() -> Message:
        return next(messages)

    async def send(message: Message) -> None:
        sent.append(message)

    await app(
        {
            "type": "http",
            "asgi": {"version": "3.0"},
            "method": "POST",
            "path": "/healthz",
            "raw_path": b"/healthz",
            "query_string": b"",
            "headers": [(b"host", b"testserver")],
            "scheme": "http",
            "server": ("testserver", 80),
            "client": ("127.0.0.1", 1000),
            "http_version": "1.1",
        },
        receive,
        send,
    )
    assert sent[0]["status"] == 413


def test_logs_omit_exception_text_and_non_allowlisted_fields() -> None:
    record = logging.LogRecord("twiggy.http", logging.ERROR, "", 0, "request_failed", (), None)
    record.authorization = "Bearer private-token"
    record.address = "private-address"
    record.request_id = "test-request"
    output = JsonFormatter().format(record)
    assert "private-token" not in output
    assert "private-address" not in output
    assert "test-request" in output


@pytest.mark.parametrize("content_length", ["-1", "abc"])
def test_invalid_content_length(settings: Settings, content_length: str) -> None:
    with TestClient(create_app(settings)) as client:
        assert client.get("/healthz", headers={"Content-Length": content_length}).status_code == 400
