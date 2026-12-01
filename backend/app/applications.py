"""Applications: starting one, reading it back, saving progress, its documents,
submitting it and the result.

Nothing runs in the background. A result that is due is given to its application
the next time any application is read. Every route reads before it does anything
else, so a result is never missed.
"""

from __future__ import annotations

import json
import secrets
import sqlite3
from datetime import datetime
from typing import Any

from app import clock, documents, review, storage
from app.errors import ApiError
from app.models import Application, ApplicationInput, Document, Outcome
from app.uploads import Upload

# Surname, details and documents can only change in these statuses.
EDITABLE_STATUSES = {"draft", "more_info_needed"}


def create(given: ApplicationInput) -> Application:
    application_id = f"app_{secrets.token_hex(6)}"
    moment = clock.timestamp(clock.now())
    # One transaction, so a reset cannot remove the application before it is read back.
    with storage.connect() as connection, storage.transaction(connection):
        connection.execute(
            "INSERT INTO applications (id, surname, details, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (application_id, given.surname, json.dumps(_merge({}, given.details)), moment, moment),
        )
        return _find(connection, application_id)


def list_all() -> list[Application]:
    """Every application, newest first."""
    # One transaction, so a reset cannot land between reading the applications and
    # reading their documents. The answer is all from before it or all from after.
    with storage.connect() as connection, storage.transaction(connection):
        _deliver_due_results(connection)
        # rowid settles the order of applications started in the same millisecond.
        rows = connection.execute(
            "SELECT * FROM applications ORDER BY created_at DESC, rowid DESC"
        ).fetchall()
        return [_to_application(connection, row) for row in rows]


def get(application_id: str) -> Application:
    # One transaction, for the same reason as in list_all.
    with storage.connect() as connection, storage.transaction(connection):
        return _find(connection, application_id)


def update(application_id: str, changes: ApplicationInput) -> Application:
    """Save progress. A surname that is left out stays as it is. Details are merged."""
    with storage.connect() as connection, storage.transaction(connection):
        current = _find(connection, application_id)
        _check_editable(current)
        surname = changes.surname if "surname" in changes.model_fields_set else current.surname
        connection.execute(
            "UPDATE applications SET surname = ?, details = ?, updated_at = ? WHERE id = ?",
            (
                surname,
                json.dumps(_merge(current.details, changes.details)),
                clock.timestamp(clock.now()),
                application_id,
            ),
        )
        return _find(connection, application_id)


def add_document(application_id: str, upload: Upload) -> Document:
    """Add an uploaded file. Only what describes it is saved, never its contents."""
    documents.check(upload)
    with storage.connect() as connection, storage.transaction(connection):
        _check_editable(_find(connection, application_id))
        moment = clock.now()
        document = documents.add(connection, application_id, upload, moment)
        _touch(connection, application_id, moment)
        return document


def remove_document(application_id: str, document_id: str) -> None:
    with storage.connect() as connection, storage.transaction(connection):
        _check_editable(_find(connection, application_id))
        documents.remove(connection, application_id, document_id)
        _touch(connection, application_id, clock.now())


def submit(application_id: str) -> Application:
    """Send the application for review. What will happen, and when, is decided here."""
    with storage.connect() as connection, storage.transaction(connection):
        current = _find(connection, application_id)
        _check_editable(current)
        if not (current.surname or "").strip():
            raise ApiError(
                422,
                "surname_required",
                f"Application {application_id} has no surname, and it needs one to be "
                f"submitted. Save one with PATCH /api/applications/{application_id} first.",
            )
        # After a request for more, a new document that is accepted is enough to be
        # approved, whatever the surname. Without one the surname decides again.
        answered = current.status == "more_info_needed" and documents.accepted_since(
            connection, application_id, since=current.decision.decided_at
        )
        moment = clock.now()
        connection.execute(
            "UPDATE applications SET status = 'in_review', submitted_at = ?, "
            "planned_outcome = ?, result_due_at = ?, decided_at = NULL, updated_at = ? "
            "WHERE id = ?",
            (
                clock.timestamp(moment),
                "approved" if answered else review.outcome_for(current.surname),
                clock.timestamp(review.due_at(moment)),
                clock.timestamp(moment),
                application_id,
            ),
        )
        return _find(connection, application_id)


def deliver_result(application_id: str, outcome: Outcome) -> Application:
    """Give an application in review this result now, whatever was planned for it."""
    with storage.connect() as connection, storage.transaction(connection):
        current = _find(connection, application_id)
        if current.status != "in_review":
            raise ApiError(
                409,
                "not_in_review",
                f"Application {application_id} is {current.status}. A result can only be "
                "delivered while the status is in_review.",
            )
        moment = clock.timestamp(clock.now())
        connection.execute(
            "UPDATE applications SET status = ?, decided_at = ?, updated_at = ? WHERE id = ?",
            (outcome, moment, moment, application_id),
        )
        return _find(connection, application_id)


def _deliver_due_results(connection: sqlite3.Connection) -> None:
    """Give every application in review the result that is due by now.

    The result and the time it is due were both saved at the submit. So decided_at
    is the time the result was due, however much later this runs.
    """
    connection.execute(
        "UPDATE applications SET status = planned_outcome, decided_at = result_due_at, "
        "updated_at = result_due_at "
        "WHERE status = 'in_review' AND planned_outcome IS NOT NULL AND result_due_at <= ?",
        (clock.timestamp(clock.now()),),
    )


def _check_editable(application: Application) -> None:
    if application.status not in EDITABLE_STATUSES:
        raise ApiError(
            409,
            "application_locked",
            f"Application {application.id} is {application.status}, so it cannot change. "
            "Changes are only allowed while the status is draft or more_info_needed.",
        )


def _touch(connection: sqlite3.Connection, application_id: str, moment: datetime) -> None:
    """Move updated_at, for a change that is not to the application's own row."""
    connection.execute(
        "UPDATE applications SET updated_at = ? WHERE id = ?",
        (clock.timestamp(moment), application_id),
    )


def _merge(current: dict[str, Any], changes: dict[str, Any]) -> dict[str, Any]:
    """Merge at the top level only. A key sent as null is removed.

    A nested value is replaced whole, and a null inside one is kept as it is.
    """
    merged = current | changes
    return {key: value for key, value in merged.items() if value is not None}


def _find(connection: sqlite3.Connection, application_id: str) -> Application:
    # A result that is due arrives before the application is looked at.
    _deliver_due_results(connection)
    row = connection.execute(
        "SELECT * FROM applications WHERE id = ?", (application_id,)
    ).fetchone()
    if row is None:
        raise ApiError(
            404,
            "application_not_found",
            f"No application has the id {application_id}. "
            "A reset removes every application except the examples.",
        )
    return _to_application(connection, row)


def _to_application(connection: sqlite3.Connection, row: sqlite3.Row) -> Application:
    return Application(
        id=row["id"],
        status=row["status"],
        surname=row["surname"],
        details=json.loads(row["details"]),
        documents=documents.list_for(connection, row["id"]),
        checks=review.checks(row),
        decision=review.decision(row),
        account=review.account(row),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        submitted_at=row["submitted_at"],
    )
