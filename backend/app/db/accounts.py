"""Account data reads and atomic updates for credentials and request limits."""

from dataclasses import dataclass
from datetime import datetime

from pymongo import ReturnDocument
from pymongo.asynchronous.client_session import AsyncClientSession
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.db.catalog import Document
from app.services.accounts import Account, Scope, TokenInfo, TokenKind


@dataclass(frozen=True, slots=True)
class Grant:
    id: str
    user_id: str
    kind: TokenKind
    created_at: datetime
    expires_at: datetime
    label: str
    scopes: tuple[Scope, ...] = ()

    def document(self, digest: str) -> Document:
        return {
            "_id": self.id,
            "user_id": self.user_id,
            "kind": self.kind,
            "created_at": self.created_at,
            "expires_at": self.expires_at,
            "label": self.label,
            "scopes": list(self.scopes),
            "token_hash": digest,
            "revoked_at": None,
        }


def _account(row: Document) -> Account:
    return Account.model_validate({**row, "id": row["_id"]})


def _active(now: datetime) -> Document:
    return {"revoked_at": None, "expires_at": {"$gt": now}}


class AccountsRepository:
    def __init__(self, database: AsyncDatabase[Document]) -> None:
        self.database = database

    async def create_account_and_grant(self, account: Document, grant: Grant, digest: str) -> None:
        async def create(session: AsyncClientSession) -> None:
            await self.database.users.insert_one(account, session=session)
            await self.database.access_tokens.insert_one(grant.document(digest), session=session)

        async with self.database.client.start_session() as session:
            await session.with_transaction(create)

    async def by_email(self, email: str) -> Account | None:
        row = await self.database.users.find_one({"email": email, "is_eval": False})
        return _account(row) if row is not None else None

    async def account(self, user_id: str, now: datetime) -> Account | None:
        row = await self.database.users.find_one(
            {
                "_id": user_id,
                "$or": [{"expires_at": None}, {"expires_at": {"$gt": now}}],
            }
        )
        return _account(row) if row is not None else None

    async def update_password(self, user_id: str, previous: str, digest: str) -> None:
        await self.database.users.update_one(
            {"_id": user_id, "password_hash": previous, "is_eval": False},
            {"$set": {"password_hash": digest}},
        )

    async def update_profile(self, user_id: str, fields: Document) -> Account | None:
        row = await self.database.users.find_one_and_update(
            {"_id": user_id, "is_eval": False},
            {"$set": fields, "$inc": {"profile_version": 1}},
            return_document=ReturnDocument.AFTER,
        )
        return _account(row) if row is not None else None

    async def issue(self, grant: Grant, digest: str) -> None:
        await self.database.access_tokens.insert_one(grant.document(digest))

    async def rotate(self, previous: str, replacement: str, now: datetime) -> Document | None:
        return await self.database.access_tokens.find_one_and_update(
            {"token_hash": previous, "kind": "refresh", **_active(now)},
            {"$set": {"token_hash": replacement, "refreshed_at": now}},
            projection={"user_id": 1, "expires_at": 1},
            return_document=ReturnDocument.AFTER,
        )

    async def session_is_active(self, user_id: str, session_id: str, now: datetime) -> bool:
        row = await self.database.access_tokens.find_one(
            {"_id": session_id, "user_id": user_id, "kind": "refresh", **_active(now)},
            projection={"_id": 1},
        )
        return row is not None

    async def close_session(self, digest: str, now: datetime) -> None:
        await self.database.access_tokens.update_one(
            {"token_hash": digest, "kind": "refresh", **_active(now)},
            {"$set": {"revoked_at": now}},
        )

    async def bearer_grant(self, digest: str, scope: Scope, now: datetime) -> Document | None:
        kinds = {"mcp": ["mcp", "eval", "loopback"], "chat": ["eval"]}
        if scope not in kinds:
            return None
        return await self.database.access_tokens.find_one(
            {
                "token_hash": digest,
                "kind": {"$in": kinds[scope]},
                "scopes": scope,
                **_active(now),
                "$or": [{"access_expires_at": None}, {"access_expires_at": {"$gt": now}}],
            },
            projection={"user_id": 1, "kind": 1, "client_id": 1, "resource": 1},
        )

    async def list_mcp_tokens(
        self, user_id: str, now: datetime, *, before: str | None, limit: int
    ) -> list[TokenInfo]:
        query = {"user_id": user_id, "kind": "mcp", **_active(now)}
        if before is not None:
            query["_id"] = {"$lt": before}
        fields = {"label": 1, "created_at": 1, "expires_at": 1}
        rows = self.database.access_tokens.find(query, fields).sort("_id", -1).limit(limit)
        return [TokenInfo.model_validate({**row, "id": row["_id"]}) async for row in rows]

    async def revoke_mcp_token(self, user_id: str, token_id: str, now: datetime) -> bool:
        result = await self.database.access_tokens.update_one(
            {"_id": token_id, "user_id": user_id, "kind": "mcp", **_active(now)},
            {"$set": {"revoked_at": now}},
        )
        return result.modified_count == 1

    async def take_rate_limit(self, key: str, *, limit: int, expires_at: datetime) -> bool:
        query = {"_id": key, "count": {"$lt": limit}}
        collection = self.database.rate_limits
        try:
            result = await collection.update_one(
                query,
                {"$inc": {"count": 1}, "$setOnInsert": {"expires_at": expires_at}},
                upsert=True,
            )
        except DuplicateKeyError:
            # The same bucket either reached its limit or was created concurrently.
            result = await collection.update_one(query, {"$inc": {"count": 1}})
        return result.modified_count == 1 or result.upserted_id is not None
