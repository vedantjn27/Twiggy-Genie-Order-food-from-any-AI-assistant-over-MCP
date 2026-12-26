"""Persistent chat state and its public projection."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.domain.sanitize import display_text
from app.services.commerce_models import PublicId, Quantity

type Stage = Literal[
    "IDLE",
    "CLARIFYING",
    "BUILDING",
    "AWAITING_ALLERGY_ACK",
    "AWAITING_CONFIRMATION",
    "AWAITING_HIGH_VALUE_ACK",
    "PLACED",
]


class MessageInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(default="", max_length=2000)
    input_mode: Literal["text", "voice"] = "text"
    acknowledged_total: Quantity | None = None
    acknowledge_unverifiable: bool = Field(default=False, strict=True)

    @model_validator(mode="after")
    def validate_action(self) -> "MessageInput":
        self.text = display_text(self.text)
        if not self.text and self.acknowledged_total is None and not self.acknowledge_unverifiable:
            raise ValueError("Enter a message or acknowledge the pending prompt.")
        if self.acknowledged_total is not None and (self.text or self.acknowledge_unverifiable):
            raise ValueError("Send an amount acknowledgement as a separate action.")
        if self.acknowledge_unverifiable and self.text:
            raise ValueError("Send the allergy acknowledgement separately.")
        if self.input_mode == "voice" and self.acknowledged_total is not None:
            raise ValueError("Use the amount confirmation control separately.")
        return self


class Message(BaseModel):
    role: Literal["user", "assistant"]
    text: str


class Choice(BaseModel):
    id: str
    name: str
    price: int
    restaurant_id: str
    restaurant: str


class Pending(BaseModel):
    version: int
    confirmation_id: str | None = None
    total: int | None = None
    expires_at: datetime | None = None
    high_value: bool = False
    tap_required: bool = False


class ChatState(BaseModel):
    id: PublicId
    tracked_order_id: PublicId | None = None
    hinglish: bool = False
    state: Stage = "IDLE"
    messages: list[Message] = Field(default_factory=list)
    focus: list[Choice] = Field(default_factory=list)
    last_changed_dish_id: str | None = None
    focus_quantity: int = Field(default=1, ge=1, le=1000)
    pending: Pending | None = None
    clarifications: int = 0
    updated_at: datetime


class ChatView(BaseModel):
    id: PublicId
    tracked_order_id: PublicId | None
    state: Stage
    messages: list[Message]
    focus_dish_ids: list[str]
    updated_at: datetime
    pending_total: int | None
    expires_at: datetime | None

    @classmethod
    def from_state(cls, state: ChatState) -> "ChatView":
        return cls(
            id=state.id,
            tracked_order_id=state.tracked_order_id,
            state=state.state,
            messages=state.messages,
            focus_dish_ids=[choice.id for choice in state.focus]
            or ([state.last_changed_dish_id] if state.last_changed_dish_id else []),
            updated_at=state.updated_at,
            pending_total=state.pending.total if state.pending else None,
            expires_at=state.pending.expires_at if state.pending else None,
        )
