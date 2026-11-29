import secrets
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel
from python_multipart.exceptions import MultipartParseError
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser

from app.api.sessions import AppSettings, Store, bearer, require_token
from app.core.request_body import read_bounded_body
from app.schemas.session import Language
from app.services.audio_validation import MAX_AUDIO_SIZE, AudioValidationError, validate_audio
from app.services.deposit import mentions_secret
from app.services.provider_limits import ProviderBusy
from app.services.transcription import (
    MockSpeechProvider,
    SpeechNotRecognized,
    SpeechProviderError,
    SpeechTimedOut,
)


router = APIRouter(prefix="/speech", tags=["Speech"])
MAX_REQUEST_SIZE = MAX_AUDIO_SIZE + 64 * 1024


class InMemoryMultipartParser(MultiPartParser):
    spool_max_size = MAX_REQUEST_SIZE


class TranscriptionResponse(BaseModel):
    transcript: str
    language: Language
    requires_confirmation: Literal[True] = True
    simulated: bool


class SpeechCapabilities(BaseModel):
    available: bool
    simulated: bool
    languages: tuple[Language, Language] = ("hi", "en")
    auth: Literal["session", "legacy", "unavailable"]


@router.get("/capabilities", response_model=SpeechCapabilities)
def speech_capabilities(request: Request, settings: AppSettings):
    if request.app.state.speech_provider:
        return SpeechCapabilities(available=True, simulated=False, auth="session")
    if settings.speech_api_key and settings.app_env == "development":
        return SpeechCapabilities(available=False, simulated=True, auth="legacy")
    return SpeechCapabilities(available=False, simulated=False, auth="unavailable")


async def validated_upload(request: Request):
    content_type = request.headers.get("content-type", "")
    if content_type.split(";", 1)[0].strip().lower() != "multipart/form-data":
        raise HTTPException(415, "Expected multipart/form-data")
    body = await read_bounded_body(request, MAX_REQUEST_SIZE)

    async def stream():
        yield body
        yield b""

    try:
        form = await InMemoryMultipartParser(
            request.headers, stream(), max_files=1, max_fields=2, max_part_size=128,
        ).parse()
    except (MultiPartException, MultipartParseError):
        raise HTTPException(400, "Invalid multipart body") from None
    try:
        if len(form.multi_items()) != 2 or set(form.keys()) != {"file", "language"}:
            raise HTTPException(422, "Expected one file and one language")
        uploaded = form.get("file")
        language = form.get("language")
        if not isinstance(uploaded, UploadFile):
            raise HTTPException(422, "Valid audio file required")
        if language not in ("hi", "en"):
            raise HTTPException(422, "Language must be hi or en")
        if uploaded.size is not None and uploaded.size > MAX_AUDIO_SIZE:
            raise HTTPException(413, "Audio too large")
        audio = await uploaded.read(MAX_AUDIO_SIZE + 1)
        try:
            metadata = validate_audio(audio)
        except AudioValidationError as exc:
            raise HTTPException(422, str(exc)) from None
        return audio, language, metadata
    finally:
        await form.close()


@router.post(
    "/transcribe",
    response_model=TranscriptionResponse,
    openapi_extra={"requestBody": {"required": True, "content": {
        "multipart/form-data": {"schema": {
            "type": "object", "required": ["file", "language"], "additionalProperties": False,
            "properties": {
                "file": {"type": "string", "format": "binary"},
                "language": {"type": "string", "enum": ["hi", "en"]},
            },
        }},
    }}},
)
async def transcribe_audio(
    request: Request,
    settings: AppSettings,
    store: Store,
    x_api_key: Annotated[str | None, Header()] = None,
    x_session_id: Annotated[UUID | None, Header()] = None,
):
    provider = request.app.state.speech_provider
    if provider:
        token = require_token(await bearer(request))
        if x_session_id is None:
            raise HTTPException(401, "Session ID required")
        owner = str(x_session_id)

        def authorize():
            with store.open(owner, token):
                pass

        await run_in_threadpool(authorize)
    elif settings.speech_api_key:
        if not x_api_key or not secrets.compare_digest(
            x_api_key.encode(), settings.speech_api_key.get_secret_value().encode()
        ):
            raise HTTPException(401, "Unauthorized")
        if settings.app_env != "development":
            raise HTTPException(503, "Real speech provider is not configured")
        provider = MockSpeechProvider()
        owner = "legacy"
    else:
        raise HTTPException(503, "Speech recognition is unavailable. Continue with text.")

    try:
        with request.app.state.speech_limit.take(owner):
            audio, language, metadata = await validated_upload(request)
            result = await provider.transcribe(audio=audio, language=language, metadata=metadata)
    except ProviderBusy:
        raise HTTPException(429, "Speech request limit reached. Try again shortly.", headers={"Retry-After": "60"}) from None
    except SpeechTimedOut:
        raise HTTPException(504, "Speech recognition timed out") from None
    except SpeechNotRecognized:
        raise HTTPException(422, "No speech recognized. Try again or use text.") from None
    except SpeechProviderError:
        raise HTTPException(502, "Speech recognition failed. Try again or use text.") from None
    if mentions_secret(result.transcript):
        raise HTTPException(422, "Remove any OTP, PIN, password or CVV before continuing")
    return TranscriptionResponse(
        transcript=result.transcript,
        language=result.language,
        simulated=result.simulated,
    )
