"""The shapes the API sends and accepts."""

from __future__ import annotations

import json
from typing import Annotated, Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator
from pydantic_core import to_json

Status = Literal["draft", "in_review", "more_info_needed", "approved", "declined"]
# The three results a review can end in.
Outcome = Literal["approved", "declined", "more_info_needed"]


class ApplicationInput(BaseModel):
    """The body for starting an application and for saving progress.

    Anything other than surname and details is refused, so a field sent at the top
    level by mistake is not silently dropped. It belongs inside details.
    """

    model_config = ConfigDict(extra="forbid")

    surname: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _can_be_sent_back(self) -> Self:
        """Refuse the few values that could be saved but never sent back as JSON.

        Saving one would break every later read of the application.
        """
        values = {"surname": self.surname, "details": self.details}
        try:
            # NaN and Infinity, which JSON has no way to write.
            json.dumps(values, allow_nan=False)
            # Everything else, found by writing the values the way a response does.
            to_json(values)
        except (ValueError, RecursionError) as error:
            raise ValueError(
                "surname and details cannot hold NaN, Infinity, broken Unicode (such as "
                "half of an emoji) or values nested hundreds of levels deep"
            ) from error
        return self


class Rejection(BaseModel):
    reason_code: Literal["blurry", "expired"]
    message: str


class Document(BaseModel):
    """What is known about an uploaded file. The file itself is never stored."""

    id: str
    # Free text chosen by the app, such as any_kind. The API has no list of kinds.
    kind: str
    filename: str
    content_type: str
    size_bytes: int
    # Every upload starts as processing and settles a few seconds later.
    status: Literal["processing", "accepted", "rejected"]
    # Null unless the status is rejected.
    rejection: Rejection | None
    uploaded_at: str
    # Null while the status is processing.
    processed_at: str | None


class Check(BaseModel):
    name: Literal["identity", "address", "screening"]
    status: Literal["pending", "passed", "failed", "needs_attention"]


class DocumentRequest(BaseModel):
    """One thing the customer is asked for when more information is needed."""

    # The kind of document asked for. This backend always sends any_kind. The kind
    # of the document uploaded in answer is not checked against it.
    document_kind: str
    reason_code: Literal["address_not_confirmed"]
    message: str


class ApprovedDecision(BaseModel):
    outcome: Literal["approved"]
    decided_at: str


class DeclinedDecision(BaseModel):
    """Final. Nothing about the application can change afterwards."""

    outcome: Literal["declined"]
    decided_at: str
    message: str


class MoreInfoNeededDecision(BaseModel):
    """The customer can change details and documents, then submit again."""

    outcome: Literal["more_info_needed"]
    decided_at: str
    requests: list[DocumentRequest]


# One of three shapes, told apart by the outcome.
type Decision = Annotated[
    ApprovedDecision | DeclinedDecision | MoreInfoNeededDecision, Field(discriminator="outcome")
]


class Account(BaseModel):
    """The account an approved application gets. Every part of it is invented."""

    account_name: str
    # Always 00-00-00, which no real bank uses.
    sort_code: str
    # Eight digits, worked out from the application's id.
    account_number: str


class Application(BaseModel):
    id: str
    status: Status
    surname: str | None
    # Free-form. The API stores whatever the app sends and never checks what is inside.
    details: dict[str, Any]
    # Oldest first.
    documents: list[Document]
    # Empty until the application is submitted. Then identity, address and screening.
    checks: list[Check]
    # Null until a result arrives, and null again while a later submit is in review.
    decision: Decision | None
    # Null unless the status is approved.
    account: Account | None
    created_at: str
    updated_at: str
    submitted_at: str | None


class ApplicationList(BaseModel):
    items: list[Application]


class ResultInput(BaseModel):
    """The body for delivering a result on demand."""

    model_config = ConfigDict(extra="forbid")

    outcome: Outcome


class FieldError(BaseModel):
    field: str
    message: str


class ErrorDetail(BaseModel):
    code: str
    message: str
    # Only validation errors have this.
    fields: list[FieldError] | None = None


class ErrorResponse(BaseModel):
    error: ErrorDetail
