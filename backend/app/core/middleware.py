"""ASGI request boundaries that also support streaming responses."""

import logging
from time import perf_counter
from uuid import uuid4

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.errors import error_response

logger = logging.getLogger("twiggy.http")
VOICE_MAX_BYTES = 10 * 1024 * 1024
VOICE_BODY_LIMIT = VOICE_MAX_BYTES + 64 * 1024


class RequestBoundaryMiddleware:
    def __init__(self, app: ASGIApp, max_body_bytes: int) -> None:
        self.app = app
        self.max_body_bytes = max_body_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = perf_counter()
        request_id = uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id
        status = 500
        response_started = False

        async def safe_send(message: Message) -> None:
            nonlocal status, response_started
            if message["type"] == "http.response.start":
                status = message["status"]
                response_started = True
                headers = MutableHeaders(scope=message)
                headers["X-Request-ID"] = request_id
                headers["X-Content-Type-Options"] = "nosniff"
                headers["Cache-Control"] = "no-store"
            await send(message)

        try:
            headers = Headers(scope=scope)
            limit = (
                VOICE_BODY_LIMIT
                if scope["path"] == "/api/voice/transcribe" and scope["method"] == "POST"
                else self.max_body_bytes
            )
            lengths = headers.getlist("content-length")
            if len(lengths) > 1 or (
                lengths and (not lengths[0].isascii() or not lengths[0].isdigit())
            ):
                await error_response(400, "VALIDATION", "Invalid Content-Length.")(
                    scope, receive, safe_send
                )
                return
            if lengths and int(lengths[0]) > limit:
                await error_response(413, "REQUEST_TOO_LARGE", "Request body exceeds the limit.")(
                    scope, receive, safe_send
                )
                return

            # Bound streamed/chunked bodies too. Do not trust Content-Length alone.
            body = bytearray()
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    status = 499
                    return
                chunk = message.get("body", b"")
                if len(body) + len(chunk) > limit:
                    await error_response(
                        413, "REQUEST_TOO_LARGE", "Request body exceeds the limit."
                    )(scope, receive, safe_send)
                    return
                body.extend(chunk)
                if not message.get("more_body", False):
                    break
            if lengths and int(lengths[0]) != len(body):
                await error_response(400, "VALIDATION", "Content-Length does not match the body.")(
                    scope, receive, safe_send
                )
                return
            consumed = False

            async def replay() -> Message:
                nonlocal consumed
                if not consumed:
                    consumed = True
                    return {"type": "http.request", "body": bytes(body), "more_body": False}
                return await receive()

            await self.app(scope, replay, safe_send)
        except Exception as exc:
            logger.error(
                "request_failed", extra={"request_id": request_id, "error_type": type(exc).__name__}
            )
            if response_started:
                # Headers are already sent; abort rather than emit a second response.
                raise RuntimeError("Response stream interrupted; inspect the request ID.") from None
            await error_response(500, "INTERNAL_ERROR", "An internal error occurred.")(
                scope, receive, safe_send
            )
        finally:
            route = getattr(scope.get("route"), "path", "unmatched")
            logger.info(
                "request_completed",
                extra={
                    "request_id": request_id,
                    "method": scope["method"],
                    "route": route,
                    "status_code": status,
                    "duration_ms": round((perf_counter() - started) * 1000, 2),
                },
            )
