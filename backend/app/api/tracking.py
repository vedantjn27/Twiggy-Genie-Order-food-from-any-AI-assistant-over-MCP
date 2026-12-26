"""Resumable simulated order events, derived from MongoDB schedules on every read."""

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Annotated, Literal

from fastapi import APIRouter, Header, Request
from fastapi.responses import StreamingResponse

from app.api.auth import Auth, WebUser
from app.api.chat import ChatUser
from app.api.commerce import Commerce
from app.core.errors import ApiError
from app.domain.lifecycle import OrderStatus
from app.mcp.schemas import OrderResult
from app.services.commerce_models import OrderView, PublicId

router = APIRouter(prefix="/api", tags=["tracking"])
type Cursor = Annotated[str | None, Header(alias="Last-Event-ID", max_length=80)]
TERMINAL = {OrderStatus.CANCELLED, OrderStatus.DELIVERED}


def event_id(order: OrderView) -> str:
    return f"{order.order_id}:{order.status.value}"


def delay(order: OrderView, commerce: Commerce) -> float:
    future = [event.at for event in order.timeline if not event.reached]
    if not future:
        return 1
    seconds = (min(future) - commerce.clock.now()).total_seconds()
    # Cancellations can occur before preparation. Afterwards the schedule is immutable.
    return max(0.05, min(seconds, 1 if order.cancellable else 15))


async def stream(
    request: Request,
    auth: Auth,
    commerce: Commerce,
    user_id: str,
    scope: Literal["chat", "web"],
    key: str,
    cursor: str | None,
) -> AsyncIterator[str]:
    token = request.headers.get("authorization", "").partition(" ")[2]
    last = cursor
    loop = asyncio.get_running_loop()
    heartbeat = loop.time() + 15
    while True:
        try:
            principal = await auth.authenticate(token, scope)
            if principal.user_id != user_id:
                return
            order_id: str | None = key
            if scope == "chat":
                state = await request.app.state.chats.get(user_id, key)
                order_id = state.tracked_order_id
            order = await commerce.track(user_id, order_id) if order_id else None
        except ApiError:
            return
        if order:
            current = event_id(order)
            if current != last:
                data = OrderResult.from_order(order).model_dump(mode="json")
                yield f"id: {current}\nevent: order_status\ndata: {json.dumps(data)}\n\n"
                last = current
                heartbeat = loop.time() + 15
            if scope == "web" and order.status in TERMINAL:
                return
        pause = delay(order, commerce) if order and scope == "web" else 1
        await asyncio.sleep(pause)
        if loop.time() >= heartbeat:
            yield ": heartbeat\n\n"
            heartbeat = loop.time() + 15


def response(events: AsyncIterator[str]) -> StreamingResponse:
    return StreamingResponse(
        events, media_type="text/event-stream", headers={"X-Accel-Buffering": "no"}
    )


@router.get("/orders/{order_id}/events")
async def order_events(
    request: Request,
    order_id: PublicId,
    principal: WebUser,
    auth: Auth,
    commerce: Commerce,
    cursor: Cursor = None,
) -> StreamingResponse:
    await commerce.track(principal.user_id, order_id)
    return response(stream(request, auth, commerce, principal.user_id, "web", order_id, cursor))


@router.get("/chat/sessions/{session_id}/events")
async def chat_events(
    request: Request,
    session_id: PublicId,
    account: ChatUser,
    auth: Auth,
    commerce: Commerce,
    cursor: Cursor = None,
) -> StreamingResponse:
    await request.app.state.chats.get(account.id, session_id)
    return response(stream(request, auth, commerce, account.id, "chat", session_id, cursor))
