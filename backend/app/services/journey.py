from app.schemas.session import Action, SessionResponse
from app.services.session_store import Journey


class JourneyConflict(Exception):
    pass


TRANSITIONS = {
    "CREATED": {"COLLECTING", "CANCELLED"},
    "COLLECTING": {"AWAITING_CONFIRMATION", "CANCELLED"},
    "AWAITING_CONFIRMATION": {"COLLECTING", "COMPLETED", "CANCELLED"},
    "COMPLETED": set(),
    "CANCELLED": set(),
}


def transition(journey: Journey, state: str):
    if journey.state != state:
        if state not in TRANSITIONS[journey.state]:
            raise JourneyConflict("This action is unavailable in the current state")
        journey.state = state


def localized(journey: Journey, en: str, hi: str) -> str:
    return hi if journey.language == "hi" else en


def snapshot(journey: Journey, message: str | None = None) -> SessionResponse:
    if message is None:
        message = localized(journey, "Simulation session started.", "Simulation session shuru ho gaya.")
        if journey.state == "CANCELLED":
            message = localized(journey, "Session cancelled.", "Session radd kar diya gaya.")
    return SessionResponse(
        session_id=journey.id,
        workflow_id=journey.workflow_id,
        state=journey.state,
        language=journey.language,
        current_step=journey.step,
        assistant_message=message,
        fields=journey.fields,
        missing_fields=[field for field, value in journey.fields.items() if value is None],
        requires_confirmation=journey.state == "AWAITING_CONFIRMATION",
    )


def act(journey: Journey, action: Action) -> SessionResponse:
    if action.action == "REPEAT":
        return snapshot(journey)
    if journey.state in ("COMPLETED", "CANCELLED"):
        raise JourneyConflict("The session has already ended")
    if action.action == "CANCEL":
        transition(journey, "CANCELLED")
        journey.step = None
        journey.fields = {}
        return snapshot(journey)
    raise JourneyConflict("This action is unavailable in the current state")
