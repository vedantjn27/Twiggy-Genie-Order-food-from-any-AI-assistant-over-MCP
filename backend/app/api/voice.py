"""Authenticated multipart voice input with no disk-backed upload spool."""

from anyio import CapacityLimiter, to_thread
from fastapi import APIRouter, Request
from python_multipart.exceptions import MultipartParseError
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser

from app.api.auth import Auth, WebUser
from app.core.errors import ApiError
from app.core.middleware import VOICE_BODY_LIMIT
from app.services.voice import Transcription, decode, transcribe

router = APIRouter(prefix="/api/voice", tags=["voice"])
decoder_limit = CapacityLimiter(2)


class MemoryUpload(MultiPartParser):
    # The ASGI boundary rejects the entire request before a file can exceed this size.
    spool_max_size = VOICE_BODY_LIMIT


@router.post(
    "/transcribe",
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "multipart/form-data": {
                    "schema": {
                        "type": "object",
                        "required": ["file"],
                        "properties": {"file": {"type": "string", "format": "binary"}},
                    }
                }
            },
        }
    },
)
async def voice(request: Request, principal: WebUser, service: Auth) -> Transcription:
    await service.rate_limit("voice", principal.user_id, service.settings.voice_rate_limit)
    if request.headers.get("content-type", "").split(";")[0].lower() != "multipart/form-data":
        raise ApiError(415, "AUDIO_FORMAT", "Send multipart form data with a file field.")
    try:
        form = await MemoryUpload(
            request.headers, request.stream(), max_files=1, max_fields=0
        ).parse()
    except (MultiPartException, MultipartParseError, ValueError) as exc:
        raise ApiError(422, "INVALID_UPLOAD", "Send one audio file.") from exc
    try:
        file = form.get("file")
        if not isinstance(file, UploadFile):
            raise ApiError(422, "INVALID_UPLOAD", "A file field is required.")
        audio = await to_thread.run_sync(
            decode, await file.read(), file.content_type or "", limiter=decoder_limit
        )
    finally:
        await form.close()
    return await transcribe(request.app.state.llm, audio)
