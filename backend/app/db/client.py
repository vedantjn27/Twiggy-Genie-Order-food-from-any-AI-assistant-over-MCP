"""One bounded asynchronous connection pool per application lifespan."""

import logging
from typing import Any

from pymongo import AsyncMongoClient
from pymongo.errors import PyMongoError

from app.core.config import Settings

logger = logging.getLogger("twiggy.database")


class MongoConnection:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.client: AsyncMongoClient[dict[str, Any]] | None = None

    async def open(self) -> None:
        uri = self.settings.mongodb_uri.get_secret_value()
        if not uri:
            return
        options: dict[str, Any] = {}
        if self.settings.env == "production":
            options.update(
                tls=True, tlsAllowInvalidCertificates=False, tlsAllowInvalidHostnames=False
            )
        try:
            self.client = AsyncMongoClient(
                uri,
                appname=self.settings.app_name,
                serverSelectionTimeoutMS=self.settings.mongodb_timeout_ms,
                connectTimeoutMS=self.settings.mongodb_timeout_ms,
                timeoutMS=self.settings.mongodb_timeout_ms,
                maxPoolSize=self.settings.mongodb_max_pool_size,
                tz_aware=True,
                connect=False,
                **options,
            )
        except (PyMongoError, ValueError):
            # Never propagate a URI, credentials, or a driver error string into startup output.
            raise RuntimeError(
                "Invalid MongoDB connection configuration; check MONGODB_URI."
            ) from None

    async def ping(self) -> bool:
        if self.client is None:
            return False
        try:
            await self.client[self.settings.mongodb_db].command("ping")
            return True
        except (PyMongoError, TimeoutError) as exc:
            logger.warning("database_unavailable", extra={"error_type": type(exc).__name__})
            return False

    async def close(self) -> None:
        if self.client is not None:
            await self.client.close()
            self.client = None
