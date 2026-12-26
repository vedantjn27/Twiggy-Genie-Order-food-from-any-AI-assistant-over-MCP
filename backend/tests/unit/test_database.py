from unittest.mock import AsyncMock, MagicMock

from pymongo.errors import ServerSelectionTimeoutError

from app.core.config import Settings
from app.db.client import MongoConnection


async def test_failed_ping_is_not_readiness(settings: Settings) -> None:
    database = MongoConnection(settings)
    client = MagicMock()
    client.__getitem__.return_value.command = AsyncMock(
        side_effect=ServerSelectionTimeoutError("private connection details")
    )
    client.close = AsyncMock()
    database.client = client
    assert await database.ping() is False
    await database.close()
    client.close.assert_awaited_once()
    assert database.client is None


async def test_client_closes_at_shutdown(settings: Settings) -> None:
    from fastapi.testclient import TestClient

    from app.main import create_app

    app = create_app(settings)
    app.state.database.open = AsyncMock()
    app.state.database.close = AsyncMock()
    with TestClient(app):
        app.state.database.open.assert_awaited_once()
    app.state.database.close.assert_awaited_once()
