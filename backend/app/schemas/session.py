from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


Language = Literal["en", "hi"]
WorkflowID = Literal["deposit-slip-demo", "passbook-update-demo", "debit-card-demo"]
State = Literal["CREATED", "COLLECTING", "AWAITING_CONFIRMATION", "COMPLETED", "CANCELLED"]
FieldName = Literal["amount", "account_holder", "account_number"]
ActionName = Literal["CONFIRM", "CORRECT", "BACK", "REPEAT", "CANCEL", "NEXT", "MACHINE_ERROR"]


class StrictInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class CreateSession(StrictInput):
    language: Language
    workflow_id: WorkflowID | None = None
    message: str | None = Field(default=None, min_length=1, max_length=500)

    @model_validator(mode="after")
    def require_workflow_or_message(self):
        if self.workflow_id is None and self.message is None:
            raise ValueError("A workflow or an opening message is required")
        return self


class SessionMessage(StrictInput):
    review_revision: int | None = Field(default=None, ge=0)
    message: str = Field(min_length=1, max_length=500)


class ConfirmAction(StrictInput):
    action: Literal["CONFIRM"]
    review_revision: int | None = Field(default=None, ge=0)


class SimpleAction(StrictInput):
    action: Literal["BACK", "REPEAT", "CANCEL", "NEXT", "MACHINE_ERROR"]


class CorrectAction(StrictInput):
    action: Literal["CORRECT"]
    field: FieldName
    value: str | None = Field(default=None, min_length=1, max_length=120)


Action = Annotated[ConfirmAction | SimpleAction | CorrectAction, Field(discriminator="action")]


class SessionResponse(BaseModel):
    review_revision: int
    session_id: UUID
    workflow_id: WorkflowID
    state: State
    language: Language
    current_step: str | None
    assistant_message: str
    fields: dict[FieldName, str | None]
    missing_fields: list[FieldName]
    requires_confirmation: bool
    simulation: Literal[True] = True


class CreatedSession(SessionResponse):
    session_token: str


class DepositReview(BaseModel):
    review_revision: int
    account_number: str
