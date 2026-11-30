from decimal import Decimal

from app.core.config import Settings
from app.schemas.session import Action, ConfirmAction, CorrectAction, FieldName, SessionResponse, SimpleAction
from app.services import deposit, intent, passbook
from app.services.session_store import Journey


class JourneyConflict(Exception):
    pass


class ReviewChanged(JourneyConflict):
    pass


TRANSITIONS = {
    "CREATED": {"COLLECTING", "CANCELLED"},
    "COLLECTING": {"AWAITING_CONFIRMATION", "COMPLETED", "CANCELLED"},
    "AWAITING_CONFIRMATION": {"COLLECTING", "COMPLETED", "CANCELLED"},
    "COMPLETED": set(),
    "CANCELLED": set(),
}


def transition(journey: Journey, state: str):
    if journey.state != state:
        if state not in TRANSITIONS[journey.state]:
            raise JourneyConflict("This action is unavailable in the current state")
        journey.review_revision += 1
        journey.state = state


def localized(journey: Journey, en: str, hi: str) -> str:
    return hi if journey.language == "hi" else en


def snapshot(journey: Journey, message: str | None = None) -> SessionResponse:
    if message is None:
        message = current_message(journey)
    fields = journey.fields.copy()
    if fields.get("account_number"):
        fields["account_number"] = f"••••{fields['account_number'][-4:]}"
    step = journey.step
    if journey.workflow_id == "passbook-update-demo" and journey.state not in ("COMPLETED", "CANCELLED"):
        step = passbook.public_step(step or "intro")
    return SessionResponse(
        session_id=journey.id,
        review_revision=journey.review_revision,
        workflow_id=journey.workflow_id,
        state=journey.state,
        language=journey.language,
        current_step=step,
        assistant_message=message,
        fields=fields,
        missing_fields=[field for field, value in journey.fields.items() if value is None],
        requires_confirmation=journey.state == "AWAITING_CONFIRMATION",
    )


def initial_fields(workflow_id: str) -> tuple[str | None, dict]:
    if workflow_id == "deposit-slip-demo":
        return "amount", dict.fromkeys(deposit.FIELDS)
    if workflow_id == "passbook-update-demo":
        return "intro", {}
    return None, {}


def current_message(journey: Journey) -> str:
    if journey.state == "CANCELLED":
        return localized(journey, "Session cancelled.", "Session radd kar diya gaya.")
    if journey.workflow_id == "passbook-update-demo":
        if journey.state == "COMPLETED":
            return localized(journey, *passbook.DONE_MESSAGE)
        # Older sessions may have been created before the guided steps were added.
        return localized(journey, *passbook.STEPS[passbook.public_step(journey.step or "intro")])
    if journey.workflow_id == "debit-card-demo":
        return localized(
            journey,
            "Debit card simulation preview. For a real card request, contact bank staff through an official channel.",
            "Debit card simulation ka preview. Asli card request ke liye bank ke official channel se staff se sampark karein.",
        )
    if journey.state == "COMPLETED":
        return localized(journey, "The demo deposit slip is ready to download.", "Demo deposit slip download ke liye taiyar hai.")
    if journey.state == "AWAITING_CONFIRMATION":
        amount = deposit.indian_format(Decimal(journey.fields["amount"]))
        holder = journey.fields["account_holder"]
        ending = journey.fields["account_number"][-4:]
        return localized(
            journey,
            f"Demo deposit: INR {amount}, {holder}, account ending in {ending}. Please confirm the details.",
            f"Demo jama: {amount} rupaye, {holder}, khata {ending} par khatam hota hai. Jankari confirm karein.",
        )
    if journey.workflow_id == "deposit-slip-demo" and journey.step in deposit.PROMPTS:
        return localized(journey, *deposit.PROMPTS[journey.step])
    return localized(journey, "Simulation session started.", "Simulation session shuru ho gaya.")


def ensure_active(journey: Journey):
    if journey.state in ("COMPLETED", "CANCELLED"):
        raise JourneyConflict("The session has already ended")


def set_deposit_field(journey: Journey, field: FieldName, value: str | None, settings: Settings):
    if value is not None and deposit.mentions_secret(value):
        return snapshot(journey, localized(journey, *deposit.SECRET_WARNING))
    if value is not None and intent.INJECTION.search(intent.clean(value)):
        return snapshot(journey, localized(journey, *deposit.PROMPTS[field]))
    if value and intent.needs_help(value):
        return snapshot(journey, localized(journey, *deposit.PROMPTS[field]))
    validated = deposit.validate(field, value, settings) if value is not None else None
    journey.review_revision += 1
    journey.fields = {**journey.fields, field: validated}
    missing = next((item for item in deposit.FIELDS if journey.fields[item] is None), None)
    if journey.state == "CREATED":
        transition(journey, "COLLECTING")
    transition(journey, "COLLECTING" if missing else "AWAITING_CONFIRMATION")
    journey.step = (field if validated is None else missing) or "confirmation"
    if value is not None and validated is None:
        messages = {
            "amount": ("I couldn't determine one valid amount. Enter an exact amount, such as 5000.",
                       "Ek saaf rakam batayein, jaise 5000."),
            "account_holder": ("Enter a fictional name using letters and ordinary name punctuation.",
                               "Kalpanik naam aksharon mein batayein."),
            "account_number": (
                f"Enter a synthetic number starting with {settings.demo_account_prefix}, with "
                f"{settings.demo_account_min_length} to {settings.demo_account_max_length} digits.",
                f"{settings.demo_account_prefix} se shuru hone wala {settings.demo_account_min_length} se "
                f"{settings.demo_account_max_length} ankon ka demo khata number batayein.",
            ),
        }
        return snapshot(journey, localized(journey, *messages[field]))
    return snapshot(journey)


def receive_message(journey: Journey, text: str, settings: Settings, review_revision: int | None = None) -> SessionResponse:
    parsed = intent.classify(text)
    if parsed.action == "REPEAT":
        return snapshot(journey)
    if parsed.action == "CONFIRM" or intent.is_affirmative(text):
        if journey.state == "AWAITING_CONFIRMATION" or parsed.action == "CONFIRM" or (review_revision is not None and review_revision != journey.review_revision):
            return act(journey, ConfirmAction(action="CONFIRM", review_revision=review_revision), settings)
        return snapshot(journey)
    ensure_active(journey)
    if deposit.mentions_secret(text):
        return snapshot(journey, localized(journey, *deposit.SECRET_WARNING))
    if parsed.blocked:
        return snapshot(journey, localized(journey, "Please enter the requested detail or a session command.", "Maangi hui jankari ya session command batayein."))
    if parsed.action:
        if parsed.action == "CORRECT":
            return act(journey, CorrectAction(action="CORRECT", field=parsed.field), settings)
        return act(journey, SimpleAction(action=parsed.action), settings)
    if journey.workflow_id == "passbook-update-demo":
        if parsed.workflow_id == journey.workflow_id:
            return snapshot(journey)
        return snapshot(journey, localized(journey, "For this simulation, say next, back, repeat, machine error, or cancel.",
                                           "Simulation mein aage, pichhe, dobara batao, machine error, ya cancel bolein."))
    if journey.workflow_id != "deposit-slip-demo":
        return snapshot(journey)
    field, value = deposit.labeled_field(text)
    if field is None and parsed.ambiguous and journey.step == "confirmation" and deposit.resembles_amount(text):
        return set_deposit_field(journey, "amount", text, settings)
    if field is None and (parsed.ambiguous or parsed.workflow_id):
        if parsed.workflow_id == journey.workflow_id and not deposit.resembles_amount(text):
            return snapshot(journey)
        if parsed.workflow_id != journey.workflow_id and journey.step != "amount":
            return snapshot(journey, localized(journey, "Please answer the current question or specify a field to correct.", "Abhi poochhi gayi jankari ya badalne wala field batayein."))
    if field is None and deposit.NEGATION.search(intent.clean(text)) and deposit.parse_amount(text) is not None:
        field = "amount"
    if field is None and parsed.workflow_id == journey.workflow_id and deposit.resembles_amount(text):
        field = "amount"
    if field is None and journey.step == "confirmation" and deposit.resembles_amount(text):
        field = "amount"
    if field is None and journey.step in deposit.FIELDS:
        field = journey.step
    if field is None:
        return snapshot(journey, localized(journey, "Confirm, or specify which field to change.", "Confirm karein ya batayein kaunsi jankari badalni hai."))
    return set_deposit_field(journey, field, value, settings)


def act(journey: Journey, action: Action, settings: Settings) -> SessionResponse:
    if action.action == "REPEAT":
        return snapshot(journey)
    if isinstance(action, ConfirmAction) and action.review_revision != journey.review_revision:
        raise ReviewChanged("Review details changed. Review the latest details and confirm again.")
    ensure_active(journey)
    if action.action == "CANCEL":
        transition(journey, "CANCELLED")
        journey.step = None
        journey.fields = {}
        return snapshot(journey)
    if journey.workflow_id == "deposit-slip-demo":
        if action.action == "CONFIRM":
            if journey.state != "AWAITING_CONFIRMATION":
                raise JourneyConflict("Complete the deposit details before confirming")
            transition(journey, "COMPLETED")
            journey.step = None
            return snapshot(journey)
        if action.action == "CORRECT":
            return set_deposit_field(journey, action.field, action.value, settings)
        if action.action == "BACK":
            index = 3 if journey.step == "confirmation" else deposit.FIELDS.index(journey.step)
            if index:
                return set_deposit_field(journey, deposit.FIELDS[index - 1], None, settings)
    if journey.workflow_id == "passbook-update-demo":
        move = passbook.navigate(journey.step or "intro", action.action)
        if move:
            transition(journey, move.state)
            journey.step = move.step
            return snapshot(journey)
    raise JourneyConflict("This action is unavailable in the current state")
