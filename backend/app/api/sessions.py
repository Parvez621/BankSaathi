import asyncio
import re
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.routing import APIRoute
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import Settings
from app.schemas.session import Action, CreatedSession, CreateSession, DepositReview, SessionMessage, SessionResponse
from app.services.intent import classify
from app.services.journey import JourneyConflict, act, initial_fields, receive_message, snapshot
from app.services.session_store import SessionStore


async def read_bounded_body(request: Request, limit: int) -> bytes:
    length = request.headers.get("content-length")
    if length is not None:
        if not re.fullmatch(r"[0-9]{1,18}", length):
            raise HTTPException(400, "Invalid Content-Length")
        if int(length) > limit:
            raise HTTPException(413, "Request too large")
    body = bytearray()
    try:
        async with asyncio.timeout(15):
            async for chunk in request.stream():
                if len(body) + len(chunk) > limit:
                    raise HTTPException(413, "Request too large")
                body.extend(chunk)
    except TimeoutError:
        raise HTTPException(408, "Request body timed out") from None
    return bytes(body)


class BoundedRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def handle(request: Request):
            if request.method == "POST":
                body = await read_bounded_body(request, 4096)

                async def receive():
                    return {"type": "http.request", "body": body, "more_body": False}

                request = Request(request.scope, receive)
            return await handler(request)

        return handle


router = APIRouter(prefix="/sessions", tags=["Sessions"], route_class=BoundedRoute)
bearer = HTTPBearer(auto_error=False)


def require_token(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]) -> str:
    if not credentials or not re.fullmatch(r"[A-Za-z0-9_-]{43}", credentials.credentials):
        raise HTTPException(401, "Session token required", headers={"WWW-Authenticate": "Bearer"})
    return credentials.credentials


def get_store(request: Request) -> SessionStore:
    return request.app.state.session_store


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


Store = Annotated[SessionStore, Depends(get_store)]
Token = Annotated[str, Depends(require_token)]
AppSettings = Annotated[Settings, Depends(get_app_settings)]


@router.post("", status_code=201, response_model=CreatedSession)
def create_session(data: CreateSession, store: Store, settings: AppSettings):
    opening = classify(data.message) if data.message else None
    workflow_id = data.workflow_id or (opening.workflow_id if opening else None)
    if not workflow_id:
        detail = "Choose one workflow or describe one banking task."
        if data.language == "hi":
            detail = "Ek workflow chunein ya banking ka ek kaam batayein."
        raise HTTPException(422, detail)
    step, fields = initial_fields(workflow_id)
    with store.create(workflow_id, data.language, step, fields) as (journey, token):
        result = snapshot(journey)
        if opening and not opening.action:
            result = receive_message(journey, data.message, settings)
        return CreatedSession(**result.model_dump(), session_token=token)


@router.get("/{session_id}", response_model=SessionResponse)
def get_session(session_id: UUID, store: Store, token: Token):
    with store.open(str(session_id), token) as journey:
        return snapshot(journey)


@router.post("/{session_id}/action", response_model=SessionResponse)
def session_action(session_id: UUID, action: Action, store: Store, token: Token, settings: AppSettings):
    with store.open(str(session_id), token, write=True) as journey:
        return act(journey, action, settings)


@router.post("/{session_id}/message", response_model=SessionResponse)
def session_message(session_id: UUID, data: SessionMessage, store: Store, token: Token, settings: AppSettings):
    with store.open(str(session_id), token, write=True) as journey:
        return receive_message(journey, data.message, settings)


@router.get("/{session_id}/review", response_model=DepositReview)
def review_deposit(session_id: UUID, store: Store, token: Token):
    with store.open(str(session_id), token) as journey:
        account = journey.fields.get("account_number")
        if not account:
            raise JourneyConflict("An account number is unavailable for review")
        return DepositReview(account_number=account)
