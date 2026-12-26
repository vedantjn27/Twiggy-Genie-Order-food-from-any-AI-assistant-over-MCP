"""Owner-scoped persistence for carts, confirmations, and orders."""

from collections.abc import Awaitable, Callable
from datetime import datetime

from pymongo import ReturnDocument
from pymongo.asynchronous.client_session import AsyncClientSession
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.core.errors import ApiError
from app.db.catalog import Document
from app.services.accounts import Account
from app.services.commerce_models import CartState, Confirmation, StoredOrder


class CommerceRepository:
    def __init__(self, database: AsyncDatabase[Document]) -> None:
        self.database = database

    async def audit_block(
        self, user_id: str, action: str, code: str, now: datetime, expires_at: datetime
    ) -> None:
        await self.database.audit_events.insert_one(
            {
                "user_id": user_id,
                "type": "commerce_blocked",
                "rule": code,
                "detail": action,
                "ts": now,
                "expires_at": expires_at,
            }
        )

    async def transact[T](self, callback: Callable[[AsyncClientSession], Awaitable[T]]) -> T:
        async with self.database.client.start_session() as session:
            return await session.with_transaction(callback)

    async def account(
        self,
        user_id: str,
        now: datetime,
        session: AsyncClientSession | None = None,
        *,
        lock_profile: bool = False,
    ) -> Account | None:
        criteria = {"_id": user_id, "$or": [{"expires_at": None}, {"expires_at": {"$gt": now}}]}
        projection = {"password_hash": 0, "email": 0}
        if lock_profile:
            # A profile PUT writes the same document, so checkout and profile changes serialize.
            row = await self.database.users.find_one_and_update(
                criteria,
                {"$inc": {"commerce_revision": 1}},
                projection=projection,
                session=session,
                return_document=ReturnDocument.AFTER,
            )
        else:
            row = await self.database.users.find_one(criteria, projection, session=session)
        return Account.model_validate({**row, "id": row["_id"]}) if row is not None else None

    async def ensure_cart(self, user_id: str) -> None:
        account = await self.database.users.find_one({"_id": user_id}, {"expires_at": 1})
        if account is None:
            raise ApiError(401, "UNAUTHORIZED", "Account is unavailable.")
        initial = CartState(user_id=user_id).model_dump(mode="json")
        if account.get("expires_at"):
            initial["expires_at"] = account["expires_at"]
        try:
            await self.database.carts.update_one(
                {"_id": user_id, "user_id": user_id},
                {"$setOnInsert": initial},
                upsert=True,
            )
        except DuplicateKeyError:
            if await self.database.carts.find_one({"_id": user_id, "user_id": user_id}) is None:
                raise

    async def cart(self, user_id: str, session: AsyncClientSession | None = None) -> CartState:
        row = await self.database.carts.find_one(
            {"_id": user_id, "user_id": user_id}, session=session
        )
        return CartState.model_validate(row) if row is not None else CartState(user_id=user_id)

    async def save_cart(self, cart: CartState, session: AsyncClientSession) -> None:
        result = await self.database.carts.update_one(
            {"_id": cart.user_id, "user_id": cart.user_id},
            {"$set": cart.model_dump(mode="json")},
            session=session,
        )
        if result.matched_count != 1:
            raise RuntimeError("Cart was missing during its transaction.")

    async def confirmation(
        self, user_id: str, digest: str, session: AsyncClientSession | None
    ) -> Confirmation | None:
        row = await self.database.confirmations.find_one(
            {"id_hash": digest, "user_id": user_id}, session=session
        )
        return Confirmation.model_validate(row) if row is not None else None

    async def create_confirmation(
        self, digest: str, confirmation: Confirmation, session: AsyncClientSession
    ) -> None:
        await self.database.confirmations.insert_one(
            {"id_hash": digest, **confirmation.model_dump()}, session=session
        )

    async def approval_grant(
        self, user_id: str, grant_id: str, now: datetime, session: AsyncClientSession | None = None
    ) -> str | None:
        query = {
            "_id": grant_id,
            "user_id": user_id,
            "kind": "mcp",
            "scopes": "mcp",
            "revoked_at": None,
            "expires_at": {"$gt": now},
            "$or": [{"access_expires_at": None}, {"access_expires_at": {"$gt": now}}],
        }
        if session:
            row = await self.database.access_tokens.find_one_and_update(
                query, {"$inc": {"checkout_revision": 1}}, projection={"label": 1}, session=session
            )
        else:
            row = await self.database.access_tokens.find_one(query, {"label": 1})
        return str(row["label"]) if row else None

    async def request_approval(
        self,
        user_id: str,
        digest: str,
        approval_id: str,
        grant_id: str,
        session: AsyncClientSession,
    ) -> None:
        await self.database.confirmations.update_one(
            {"user_id": user_id, "id_hash": digest, "used_at": None},
            {"$set": {"approval_id": approval_id, "approval_grant_id": grant_id}},
            session=session,
        )

    async def approval_digest(
        self, user_id: str, approval_id: str, session: AsyncClientSession
    ) -> str:
        row = await self.database.confirmations.find_one(
            {"user_id": user_id, "approval_id": approval_id}, {"id_hash": 1}, session=session
        )
        if row is None:
            raise ApiError(404, "NOT_FOUND", "Approval was not found.")
        return str(row["id_hash"])

    async def use_confirmation(
        self,
        user_id: str,
        digest: str,
        order_id: str,
        now: datetime,
        session: AsyncClientSession,
    ) -> None:
        result = await self.database.confirmations.update_one(
            {"id_hash": digest, "user_id": user_id, "used_at": None},
            {"$set": {"used_at": now, "order_id": order_id}},
            session=session,
        )
        if result.modified_count != 1:
            raise RuntimeError("Confirmation was not available during its transaction.")

    async def insert_order(
        self,
        order: StoredOrder,
        digest: str,
        session: AsyncClientSession,
        *,
        expires_at: datetime | None,
    ) -> None:
        await self.database.orders.insert_one(
            {
                "_id": order.id,
                "confirmation_id_hash": digest,
                "placed_at": order.schedule.placed_at,
                "expires_at": expires_at,
                **order.model_dump(exclude={"id"}),
            },
            session=session,
        )

    async def order(self, user_id: str, order_id: str | None) -> StoredOrder | None:
        query = {"user_id": user_id}
        if order_id is not None:
            query["_id"] = order_id
        row = await self.database.orders.find_one(query, sort=[("placed_at", -1), ("_id", -1)])
        return StoredOrder.model_validate({**row, "id": row["_id"]}) if row is not None else None

    async def orders(
        self, user_id: str, *, before: StoredOrder | None, limit: int
    ) -> list[StoredOrder]:
        query: Document = {"user_id": user_id}
        if before is not None:
            at = before.schedule.placed_at
            query["$or"] = [
                {"placed_at": {"$lt": at}},
                {"placed_at": at, "_id": {"$lt": before.id}},
            ]
        result = (
            self.database.orders.find(query).sort([("placed_at", -1), ("_id", -1)]).limit(limit)
        )
        return [StoredOrder.model_validate({**row, "id": row["_id"]}) async for row in result]

    async def cancel(self, user_id: str, order_id: str, now: datetime) -> StoredOrder | None:
        row = await self.database.orders.find_one_and_update(
            {
                "_id": order_id,
                "user_id": user_id,
                "cancelled_at": None,
                "placed_at": {"$lte": now},
                "schedule.preparing_at": {"$gt": now},
            },
            {"$set": {"cancelled_at": now}},
            return_document=ReturnDocument.AFTER,
        )
        return StoredOrder.model_validate({**row, "id": row["_id"]}) if row is not None else None
