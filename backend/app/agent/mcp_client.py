"""A short-lived credential for one authenticated walk through the real MCP endpoint."""

from collections.abc import AsyncIterator, Generator
from contextlib import asynccontextmanager
from datetime import timedelta
from uuid import uuid4

import httpx2
from mcp import Client

from app.core.security import MCP_PREFIX, opaque_token, token_digest
from app.db.accounts import Grant
from app.services.auth import AuthService


class Bearer(httpx2.Auth):
    def __init__(self, token: str) -> None:
        self._token = token

    def auth_flow(
        self, request: httpx2.Request
    ) -> Generator[httpx2.Request, httpx2.Response, None]:
        request.headers["Authorization"] = "Bearer " + self._token
        yield request


@asynccontextmanager
async def loopback(auth: AuthService, user_id: str) -> AsyncIterator[Client]:
    raw = opaque_token(MCP_PREFIX)
    now = auth.clock.now()
    expires = now + timedelta(seconds=auth.settings.chat_turn_timeout_seconds)
    grant = Grant(uuid4().hex, user_id, "loopback", now, expires, "Genie turn", ("mcp",))
    await auth.repo.issue(grant, token_digest(raw))
    try:
        # Avoid turning an ordinary tool rejection into the SDK task group's ExceptionGroup.
        failure: Exception | None = None
        async with Client(
            f"http://127.0.0.1:{auth.settings.port}/mcp",
            auth=Bearer(raw),
            read_timeout_seconds=auth.settings.chat_turn_timeout_seconds,
        ) as client:
            try:
                yield client
            except Exception as exc:
                failure = exc
        if failure is not None:
            raise failure
    finally:
        await auth.repo.database.access_tokens.delete_one(
            {"_id": grant.id, "user_id": user_id, "kind": "loopback"}
        )
