from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError

from app.api import forms, health, intents, sessions, speech, workflows
from app.core.config import Settings, get_settings
from app.services.gemini import GeminiIntentProvider
from app.services.journey import JourneyConflict, ReviewChanged
from app.services.provider_limits import ProviderLimit
from app.services.session_store import SessionCapacityReached, SessionStore, SessionUnavailable
from app.services.transcription import AzureSpeechProvider


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    store = SessionStore(settings.database_path, settings.session_ttl_seconds)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        store.initialize()
        try:
            yield
        finally:
            store.engine.dispose()

    development = settings.app_env == "development"
    app = FastAPI(
        title=settings.app_name,
        version="0.2.0",
        description="BankSaathi simulated banking guidance API",
        docs_url="/docs" if development else None,
        redoc_url=None,
        openapi_url="/openapi.json" if development else None,
        lifespan=lifespan,
    )
    app.state.session_store = store
    app.state.settings = settings
    app.state.intent_provider = (
        GeminiIntentProvider(settings.gemini_api_key.get_secret_value(), settings.gemini_model)
        if settings.gemini_api_key and settings.gemini_model else None
    )
    app.state.intent_limit = ProviderLimit(concurrency=2, per_minute=12, per_owner=4)
    app.state.speech_provider = (
        AzureSpeechProvider(settings.azure_speech_resource, settings.azure_speech_key.get_secret_value())
        if settings.azure_speech_resource and settings.azure_speech_key else None
    )
    app.state.speech_limit = ProviderLimit(concurrency=3, per_minute=30, per_owner=12)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "Authorization", "X-API-Key", "X-Session-ID"],
        expose_headers=["Content-Disposition", "Retry-After"],
    )

    @app.middleware("http")
    async def security_headers(request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, exc: RequestValidationError):
        # Pydantic errors can contain both customer values and arbitrary keys.
        return JSONResponse({"detail": "Invalid request"}, status_code=422)

    @app.exception_handler(SessionCapacityReached)
    async def session_capacity(request: Request, exc: SessionCapacityReached):
        return JSONResponse({"detail": "Session capacity reached. Try later."}, status_code=429)

    @app.exception_handler(SessionUnavailable)
    async def unavailable_session(request: Request, exc: SessionUnavailable):
        return JSONResponse({"detail": "Session unavailable"}, status_code=404)

    @app.exception_handler(ReviewChanged)
    async def stale_review(request: Request, exc: ReviewChanged):
        return JSONResponse({"detail": {"code": "review_changed", "message": str(exc)}}, status_code=409)

    @app.exception_handler(JourneyConflict)
    async def invalid_transition(request: Request, exc: JourneyConflict):
        return JSONResponse({"detail": str(exc)}, status_code=409)

    @app.exception_handler(OperationalError)
    async def database_unavailable(request: Request, exc: OperationalError):
        return JSONResponse({"detail": "Session storage unavailable"}, status_code=503)

    for api in (health, workflows, speech, sessions, forms, intents):
        app.include_router(api.router, prefix="/api")
    return app


app = create_app()
