from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from app.api.sessions import BoundedRoute, Store, bearer, require_token
from app.schemas.session import ActionName, FieldName, Language, StrictInput, WorkflowID
from app.services import deposit, intent
from app.services.provider_limits import ProviderBusy


router = APIRouter(prefix="/intents", tags=["Language"], route_class=BoundedRoute)


class IntentRequest(StrictInput):
    message: str = Field(min_length=1, max_length=500)
    language: Language = "hi"
    use_ai: bool = False


class IntentResponse(BaseModel):
    workflow_id: WorkflowID | None = None
    action: ActionName | None = None
    field: FieldName | None = None
    suggestion: WorkflowID | None = None
    source: Literal["deterministic", "gemini"] = "deterministic"
    requires_clarification: bool = False
    assistant_message: str | None = None


@router.post("", response_model=IntentResponse)
async def resolve_intent(
    data: IntentRequest,
    request: Request,
    store: Store,
    x_session_id: Annotated[UUID | None, Header()] = None,
):
    parsed = intent.classify(data.message)
    if parsed.workflow_id or parsed.action:
        return IntentResponse(workflow_id=parsed.workflow_id, action=parsed.action, field=parsed.field)
    hi = data.language == "hi"
    if deposit.mentions_secret(data.message):
        return IntentResponse(requires_clarification=True, assistant_message=deposit.SECRET_WARNING[hi])
    fallback = IntentResponse(
        requires_clarification=True,
        assistant_message="Banking ka ek kaam batayein." if hi else "Please describe one banking task.",
    )
    provider = request.app.state.intent_provider
    if not (
        data.use_ai and provider and not parsed.blocked and not parsed.ambiguous
        and intent.safe_for_gemini(data.message)
    ):
        return fallback
    token = require_token(await bearer(request))
    if x_session_id is None:
        raise HTTPException(401, "Session ID required")
    owner = str(x_session_id)

    def authorize():
        with store.open(owner, token):
            pass

    await run_in_threadpool(authorize)
    try:
        with request.app.state.intent_limit.take(owner):
            suggestion = await provider.suggest(intent.clean(data.message))
    except ProviderBusy:
        return fallback
    if suggestion and suggestion.workflow_id:
        return IntentResponse(
            suggestion=suggestion.workflow_id, source="gemini", requires_clarification=True,
            assistant_message="Suggested demo ko confirm karein." if hi else "Please confirm the suggested demo.",
        )
    return fallback
