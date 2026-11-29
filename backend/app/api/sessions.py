import asyncio
import re
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.routing import APIRoute
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.schemas.session import Action, CreatedSession, CreateSession, SessionResponse
from app.services.journey import act, snapshot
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


Store = Annotated[SessionStore, Depends(get_store)]
Token = Annotated[str, Depends(require_token)]


@router.post("", status_code=201, response_model=CreatedSession)
def create_session(data: CreateSession, store: Store):
    journey, token = store.create(data.workflow_id, data.language, None, {})
    return CreatedSession(**snapshot(journey).model_dump(), session_token=token)


@router.get("/{session_id}", response_model=SessionResponse)
def get_session(session_id: UUID, store: Store, token: Token):
    with store.open(str(session_id), token) as journey:
        return snapshot(journey)


@router.post("/{session_id}/action", response_model=SessionResponse)
def session_action(session_id: UUID, action: Action, store: Store, token: Token):
    with store.open(str(session_id), token, write=True) as journey:
        return act(journey, action)
