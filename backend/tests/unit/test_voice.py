"""Voice upload limits and transcription fallback, without any provider credentials."""

import io
import wave
from types import SimpleNamespace
from unittest.mock import AsyncMock

import av
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.agent.state import MessageInput
from app.api.auth import get_auth, web_principal
from app.core.config import Settings
from app.core.errors import ApiError
from app.core.middleware import VOICE_MAX_BYTES
from app.main import create_app
from app.services.auth import Principal
from app.services.voice import decode, transcribe


def wav_payload(seconds: int) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as stream:
        stream.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
        stream.writeframes(bytes(8000 * 2 * seconds))
    return buffer.getvalue()


def test_audio_boundaries() -> None:
    valid = wav_payload(60)
    with wave.open(io.BytesIO(decode(valid, "audio/wav")), "rb") as result:
        assert result.getframerate() == 16000 and result.getnframes() == 960000
    for data, kind, code in (
        (valid, "audio/ogg", "AUDIO_FORMAT"),
        (b"invalid", "audio/wav", "AUDIO_FORMAT"),
        (wav_payload(61), "audio/wav", "AUDIO_DURATION"),
        (bytes(VOICE_MAX_BYTES + 1), "audio/wav", "AUDIO_TOO_LARGE"),
    ):
        with pytest.raises(ApiError) as caught:
            decode(data, kind)
        assert caught.value.code == code


@pytest.mark.parametrize(
    ("container", "codec", "mime"),
    [("webm", "libopus", "audio/webm;codecs=opus"), ("mp4", "aac", "audio/mp4")],
)
def test_browser_recording_containers(container: str, codec: str, mime: str) -> None:
    buffer = io.BytesIO()
    with av.open(buffer, "w", format=container) as output:
        stream = output.add_stream(codec, rate=48000)
        frame = av.AudioFrame(format="s16", layout="mono", samples=48000)
        frame.sample_rate = 48000
        for plane in frame.planes:
            plane.update(bytes(plane.buffer_size))
        for packet in stream.encode(frame):
            output.mux(packet)
        for packet in stream.encode(None):
            output.mux(packet)
    with wave.open(io.BytesIO(decode(buffer.getvalue(), mime)), "rb") as result:
        assert result.getframerate() == 16000
        assert 15000 < result.getnframes() < 18000


def test_voice_mode_rejects_amount_field() -> None:
    with pytest.raises(ValidationError):
        MessageInput(input_mode="voice", acknowledged_total=5000)


def test_voice_upload_is_bounded_and_requires_file(settings: Settings) -> None:
    app = create_app(settings)
    auth = SimpleNamespace(settings=settings, rate_limit=AsyncMock())
    app.dependency_overrides[web_principal] = lambda: Principal("owner", False)
    app.dependency_overrides[get_auth] = lambda: auth
    with TestClient(app) as client:
        url = "/api/voice/transcribe"
        assert (
            client.post(url, files={"file": ("a.wav", wav_payload(61), "audio/wav")}).status_code
            == 413
        )
        assert (
            client.post(url, files={"other": ("a.wav", wav_payload(1), "audio/wav")}).status_code
            == 422
        )
        assert (
            client.post(
                url, files={"file": ("a.wav", bytes(VOICE_MAX_BYTES + 1), "audio/wav")}
            ).status_code
            == 413
        )
        assert client.post(url, files={"file": ("a.wav", b"bad", "audio/wav")}).status_code == 415
        assert auth.rate_limit.await_count == 4


@pytest.mark.asyncio
async def test_transcription_falls_back_on_timeout(settings: Settings) -> None:
    settings.groq_stt_model = "stt"
    settings.gemini_lite_model = "audio"
    primary = AsyncMock(side_effect=TimeoutError())
    secondary = AsyncMock(
        return_value=SimpleNamespace(text='{"text":"  namaste  ","language":"hi"}')
    )
    router = SimpleNamespace(
        settings=settings,
        groq=SimpleNamespace(audio=SimpleNamespace(transcriptions=SimpleNamespace(create=primary))),
        gemini=SimpleNamespace(
            aio=SimpleNamespace(models=SimpleNamespace(generate_content=secondary))
        ),
    )
    result = await transcribe(router, wav_payload(1))
    assert result.provider == "gemini" and result.text == "namaste"
    primary.assert_awaited_once()
    secondary.assert_awaited_once()
