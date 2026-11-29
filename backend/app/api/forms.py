from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, Response
from starlette.concurrency import run_in_threadpool

from app.api.sessions import AppSettings, BoundedRoute, Store, Token
from app.services.deposit_pdf import generate_deposit_pdf


router = APIRouter(prefix="/forms", tags=["Forms"], route_class=BoundedRoute)


@router.post(
    "/{session_id}/generate",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}, "description": "Confirmed illustrative deposit-slip PDF"}},
)
async def generate_form(session_id: UUID, request: Request, store: Store, token: Token, settings: AppSettings):
    if await request.body():
        raise HTTPException(422, "Form generation does not accept a request body")

    def render():
        with store.open(str(session_id), token) as journey:
            return generate_deposit_pdf(journey, settings)

    return Response(
        await run_in_threadpool(render),
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="banksaathi-deposit-slip.pdf"'},
    )
