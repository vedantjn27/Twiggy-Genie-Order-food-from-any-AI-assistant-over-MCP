"""Per-user sessions with an expiring, fenced lease for each turn."""

from base64 import urlsafe_b64encode
from datetime import timedelta
from uuid import uuid4

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from pymongo.asynchronous.database import AsyncDatabase

from app.agent.state import ChatState
from app.core.clock import Clock
from app.core.errors import ApiError
from app.db.catalog import Document
from app.services.accounts import Account


class Chats:
    def __init__(
        self, db: AsyncDatabase[Document], clock: Clock, timeout: int, secret: str
    ) -> None:
        self.db, self.clock, self.timeout = db, clock, timeout
        key = HKDF(
            algorithm=hashes.SHA256(), length=32, salt=None, info=b"twiggy-chat-confirmation-v1"
        ).derive(secret.encode())
        self.cipher = Fernet(urlsafe_b64encode(key))

    async def create(self, account: Account) -> ChatState:
        state = ChatState(id=uuid4().hex, updated_at=self.clock.now())
        row = {"_id": state.id, "user_id": account.id, **state.model_dump(exclude={"id"})}
        if account.expires_at is not None:
            row["expires_at"] = account.expires_at
        await self.db.chat_sessions.insert_one(row)
        return state

    async def get(self, user_id: str, session_id: str) -> ChatState:
        row = await self.db.chat_sessions.find_one({"_id": session_id, "user_id": user_id})
        if row is None:
            raise ApiError(404, "NOT_FOUND", "Chat session was not found.")
        return ChatState.model_validate({**row, "id": session_id})

    async def reserve(self, user_id: str, session_id: str, lease: str) -> ChatState:
        now = self.clock.now()
        row = await self.db.chat_sessions.find_one_and_update(
            {
                "_id": session_id,
                "user_id": user_id,
                "$or": [{"busy_until": None}, {"busy_until": {"$lte": now}}],
            },
            {
                "$set": {
                    "busy_until": now + timedelta(seconds=self.timeout + 5),
                    "lease": lease,
                    "state": "BUILDING",
                    "pending": None,
                }
            },
        )
        if row is None:
            await self.get(user_id, session_id)
            raise ApiError(409, "TURN_IN_PROGRESS", "Wait for the current reply to finish.")
        state = ChatState.model_validate({**row, "id": session_id})
        if state.pending and state.pending.confirmation_id:
            state.pending.confirmation_id = self.cipher.decrypt(
                state.pending.confirmation_id.encode()
            ).decode()
        return state

    async def finish(self, user_id: str, state: ChatState, lease: str) -> None:
        state.updated_at = self.clock.now()
        fields = state.model_dump(exclude={"id"})
        if state.pending and state.pending.confirmation_id:
            fields["pending"]["confirmation_id"] = self.cipher.encrypt(
                state.pending.confirmation_id.encode()
            ).decode()
        result = await self.db.chat_sessions.update_one(
            {"_id": state.id, "user_id": user_id, "lease": lease},
            {"$set": fields, "$unset": {"busy_until": "", "lease": ""}},
        )
        if not result.matched_count:
            raise ApiError(409, "TURN_EXPIRED", "The chat turn has expired.")
