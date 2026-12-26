"""Authenticated chat sessions and streamed turn events."""

import asyncio
import json
import logging
import re
from collections.abc import AsyncIterator
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import ValidationError

from app.agent.consent import ConsentRules
from app.agent.loop import Turn
from app.agent.mcp_client import loopback
from app.agent.state import ChatView, Message, MessageInput
from app.api.auth import Auth, bearer_scheme
from app.core.errors import ApiError, ErrorDetail
from app.db.catalog import Document
from app.db.chat import Chats
from app.llm.router import Router
from app.services.accounts import Account
from app.services.auth import AuthService
from app.services.commerce_models import PublicId

router = APIRouter(prefix="/api/chat/sessions", tags=["chat"])
logger = logging.getLogger("twiggy.chat")


async def chat_account(
    service: Auth,
    bearer: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> Account:
    principal = await service.authenticate(bearer.credentials if bearer else "", "chat")
    account = await service.repo.account(principal.user_id, service.clock.now())
    if account is None:
        raise ApiError(401, "UNAUTHORIZED", "An active account is required.")
    return account


type ChatUser = Annotated[Account, Depends(chat_account)]


@router.post("", status_code=201)
async def create_session(request: Request, account: ChatUser, service: Auth) -> ChatView:
    await service.rate_limit("chat", account.id, service.settings.chat_rate_limit)
    chats: Chats = request.app.state.chats
    return ChatView.from_state(await chats.create(account))


@router.get("/{session_id}")
async def session(request: Request, session_id: PublicId, account: ChatUser) -> ChatView:
    chats: Chats = request.app.state.chats
    return ChatView.from_state(await chats.get(account.id, session_id))


def encode(event: str, data: Document) -> str:
    return (
        f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, separators=(',', ':'))}\n\n"
    )


async def stream(
    request: Request, auth: AuthService, account: Account, session_id: str, message: MessageInput
) -> AsyncIterator[str]:
    chats: Chats = request.app.state.chats
    router: Router = request.app.state.llm
    consent: ConsentRules = request.app.state.consent
    lease = uuid4().hex
    queue: asyncio.Queue[str | None] = asyncio.Queue()
    usage: Document = {"tool_calls": 0, "tokens_in": 0, "tokens_out": 0, "providers": []}

    def emit(event: str, data: Document) -> None:
        queue.put_nowait(encode(event, data))

    async def produce() -> None:
        try:
            state = await chats.reserve(account.id, session_id, lease)
            try:
                async with asyncio.timeout(auth.settings.chat_turn_timeout_seconds):
                    async with loopback(auth, account.id) as client:
                        turn = Turn(
                            client,
                            router,
                            request.app.state.commerce,
                            account,
                            state,
                            consent,
                            request.app.state.commerce.rules,
                            auth.allergen_rules,
                            emit,
                            usage,
                            request.state.request_id,
                        )
                        reply = await turn.run(message)
                user_text = message.text or (
                    "Acknowledged allergy warning"
                    if message.acknowledge_unverifiable
                    else f"Approved ₹{message.acknowledged_total}"
                )
                state.messages = [
                    *state.messages,
                    Message(role="user", text=user_text),
                    Message(role="assistant", text=reply),
                ][-auth.settings.chat_history_limit :]
            except BaseException:
                state.pending = None
                state.state = "IDLE"
                raise
            finally:
                await chats.finish(account.id, state, lease)
            for fragment in re.findall(r"\S+\s*", reply):
                emit("token", {"text": fragment})
            speech = re.sub(
                r"\b(?:[DR]\d{3,4}|[a-f0-9]{32}|(?:twg_|tgr_|tgg_)\S+)\b", "", reply, flags=re.I
            )
            speech = " ".join(speech.replace("₹", "rupees ").replace("×", "times").split())
            if len(speech) > 240:
                speech = speech[:240].rsplit(" ", 1)[0] + "…"
            emit("speech_text", {"text": speech})
        except ApiError as exc:
            emit(
                "error",
                ErrorDetail(
                    code=exc.code, message=exc.message, details=exc.details or {}
                ).model_dump(mode="json"),
            )
        except ValidationError:
            emit("error", {"code": "VALIDATION", "message": "Please clarify your order limits."})
        except TimeoutError:
            emit(
                "error",
                {
                    "code": "TURN_TIMEOUT",
                    "message": "The request timed out. Check your cart before retrying.",
                },
            )
        except Exception as exc:
            logger.error(
                "chat_failure",
                extra={
                    "request_id": request.state.request_id,
                    "error_type": type(exc).__name__,
                },
            )
            emit(
                "error",
                {
                    "code": "CHAT_UNAVAILABLE",
                    "message": "Check your cart and order history before retrying.",
                },
            )
        finally:
            emit("done", {"usage": usage, "request_id": request.state.request_id})
            queue.put_nowait(None)

    task = asyncio.create_task(produce())
    try:
        while True:
            try:
                event = await asyncio.wait_for(queue.get(), timeout=15)
            except TimeoutError:
                yield ": heartbeat\n\n"
                continue
            if event is None:
                break
            yield event
    finally:
        if not task.done():
            task.cancel()
        await asyncio.gather(task, return_exceptions=True)


@router.post("/{session_id}/messages", response_class=StreamingResponse)
async def messages(
    request: Request,
    session_id: PublicId,
    payload: MessageInput,
    account: ChatUser,
    service: Auth,
) -> StreamingResponse:
    await service.rate_limit("chat", account.id, service.settings.chat_rate_limit)
    chats: Chats = request.app.state.chats
    await chats.get(account.id, session_id)
    return StreamingResponse(
        stream(request, service, account, session_id, payload),
        media_type="text/event-stream",
        headers={"X-Accel-Buffering": "no"},
    )
