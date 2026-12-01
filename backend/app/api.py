"""The HTTP routes. Everything is under /api."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Response

from app import applications, seed, storage, uploads
from app.models import (
    Application,
    ApplicationInput,
    ApplicationList,
    Document,
    ErrorResponse,
    ResultInput,
)

router = APIRouter(
    prefix="/api",
    # Declaring this also stops FastAPI adding a 422 in a shape of its own to every
    # route that has a parameter. The routes that can send a 422 say so themselves.
    responses={
        "default": {
            "model": ErrorResponse,
            "description": "Any other error. Every error has this shape",
        }
    },
)

INVALID = {422: {"model": ErrorResponse, "description": "The request is not valid"}}
NO_SURNAME = {422: {"model": ErrorResponse, "description": "The application has no surname"}}
NOT_FOUND = {404: {"model": ErrorResponse, "description": "No application has this id"}}
LOCKED = {409: {"model": ErrorResponse, "description": "The status does not allow changes"}}
NOT_IN_REVIEW = {409: {"model": ErrorResponse, "description": "The status is not in_review"}}
NO_DOCUMENT = {
    404: {"model": ErrorResponse, "description": "No application or no document has this id"}
}
TOO_LARGE = {413: {"model": ErrorResponse, "description": "The file is over 10 MB"}}
WRONG_TYPE = {415: {"model": ErrorResponse, "description": "The file is not a PNG, JPEG or PDF"}}

# The upload is read by hand (see uploads.py), so FastAPI cannot describe the form
# in the interactive docs by itself. This does it.
UPLOAD_FORM = {
    "requestBody": {
        "required": True,
        "content": {
            "multipart/form-data": {
                "schema": {
                    "type": "object",
                    "required": ["file", "kind"],
                    "properties": {
                        "file": {
                            "type": "string",
                            "contentMediaType": "application/octet-stream",
                            "description": "A PNG, JPEG or PDF of up to 10 MB. Its name "
                            f"can be at most {uploads.MAX_FILENAME_LENGTH} characters. "
                            "One file per request.",
                        },
                        "kind": {
                            "type": "string",
                            "maxLength": uploads.MAX_KIND_LENGTH,
                            "description": "What the document is. Free text chosen by "
                            "the app, such as any_kind. The API has no list of kinds. "
                            "One kind per request.",
                        },
                    },
                }
            }
        },
    }
}


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.post("/applications", status_code=201, responses=INVALID)
def start_application(body: ApplicationInput | None = None) -> Application:
    """Start an application. The body is optional."""
    return applications.create(body or ApplicationInput())


@router.get("/applications")
def list_applications() -> ApplicationList:
    """Every application, newest first."""
    return ApplicationList(items=applications.list_all())


@router.get("/applications/{application_id}", responses=NOT_FOUND)
def get_application(application_id: str) -> Application:
    return applications.get(application_id)


@router.patch("/applications/{application_id}", responses=INVALID | NOT_FOUND | LOCKED)
def save_progress(application_id: str, body: ApplicationInput) -> Application:
    """Save progress while the status is draft or more_info_needed.

    A surname that is left out stays as it is, and null clears it. Details are
    merged at the top level, and a key sent as null is removed.
    """
    return applications.update(application_id, body)


@router.post(
    "/applications/{application_id}/documents",
    status_code=201,
    responses=INVALID | NOT_FOUND | LOCKED | TOO_LARGE | WRONG_TYPE,
    openapi_extra=UPLOAD_FORM,
)
def upload_document(
    application_id: str, upload: Annotated[uploads.Upload, Depends(uploads.read)]
) -> Document:
    """Upload a document while the status is draft or more_info_needed.

    Send a multipart form with two parts: file, and kind as text. That is one
    file per request, and a form with more than one part named file is refused.
    So is a form with more than one part named kind. The file is measured and
    then discarded. It is never stored, only described.

    The document starts as processing and settles a few seconds later. Its file
    name decides the result: a name containing blurry or expired is rejected for
    that reason, and any other name is accepted. Read the application to see it.
    """
    return applications.add_document(application_id, upload)


@router.delete(
    "/applications/{application_id}/documents/{document_id}",
    status_code=204,
    # A 204 has no body. This stops it being sent with a header that says it is JSON.
    response_class=Response,
    responses=NO_DOCUMENT | LOCKED,
)
def remove_document(application_id: str, document_id: str) -> None:
    """Remove a document while the status is draft or more_info_needed."""
    applications.remove_document(application_id, document_id)


@router.post(
    "/applications/{application_id}/submit",
    status_code=202,
    responses=NOT_FOUND | LOCKED | NO_SURNAME,
)
def submit_application(application_id: str) -> Application:
    """Submit while the status is draft or more_info_needed. There is no body.

    The application needs a surname and nothing else. The status becomes
    in_review and the identity, address and screening checks start as pending.

    The surname decides what happens next, ignoring capitals and the spaces
    around it. The checks settle one after another over a few seconds, and the
    result arrives with the last. Read the application again to see it happen:

    - pass: approved
    - fail: declined
    - info: more_info_needed
    - anything else: the last check stays pending, so the status stays
      in_review and no result arrives by itself

    After more_info_needed, upload a new document that is accepted and submit
    again to be approved, whatever the surname. Without one the surname decides
    again.
    """
    return applications.submit(application_id)


# The two routes below are tools for building and testing the app. A customer
# would never reach them.


@router.post(
    "/dev/applications/{application_id}/result",
    responses=INVALID | NOT_FOUND | NOT_IN_REVIEW,
)
def deliver_result(application_id: str, body: ResultInput) -> Application:
    """A developer tool. Deliver a result now to an application that is in_review.

    The result arrives at once and stays, whatever the surname would have given.
    `make result OUTCOME=approved` does the same from the terminal.
    """
    return applications.deliver_result(application_id, body.outcome)


@router.post("/dev/reset")
def reset() -> ApplicationList:
    """A developer tool. Put back the example applications and remove everything else.

    There is no body. `make reset` does the same from the terminal.
    """
    with storage.connect() as connection:
        seed.reset(connection)
    return ApplicationList(items=applications.list_all())
