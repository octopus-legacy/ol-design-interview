"""Documents: what can be uploaded, and how an upload settles.

Only what describes a file is saved. Its contents are never stored.

An upload starts as processing and settles DOCUMENT_DELAY_SECONDS later. Nothing
runs in the background to do that. The time it will settle is saved with the
upload, and the status is worked out from the clock each time it is read.

Adding and removing go through applications.py, which checks first that the
application can still change.
"""

from __future__ import annotations

import secrets
import sqlite3
from datetime import datetime

from app import clock
from app.errors import ApiError
from app.models import Document, Rejection
from app.uploads import Upload

ALLOWED_TYPES = ("image/png", "image/jpeg", "application/pdf")
MAX_BYTES = 10 * 1024 * 1024

# The file name decides the result, ignoring capitals. A name containing one of
# these words is rejected for that reason, looked for in this order. Any other
# name is accepted.
REJECTIONS = {
    "blurry": "The file name contains blurry, so the document is treated as too blurry to read.",
    "expired": "The file name contains expired, so the document is treated as out of date.",
}


def check(upload: Upload) -> None:
    """Refuse a file of the wrong type, or one over the size limit."""
    if upload.content_type not in ALLOWED_TYPES:
        sent = f"as {upload.content_type}" if upload.content_type else "with no content type"
        raise ApiError(
            415,
            "unsupported_file_type",
            f"The file was sent {sent}. The types accepted are {', '.join(ALLOWED_TYPES)}.",
        )
    if upload.size_bytes > MAX_BYTES:
        raise ApiError(
            413,
            "file_too_large",
            f"The file is {upload.size_bytes} bytes. "
            f"The most a file can be is 10 MB, which is {MAX_BYTES} bytes.",
        )


def add(
    connection: sqlite3.Connection, application_id: str, upload: Upload, moment: datetime
) -> Document:
    """Save what describes an upload, and when it will settle."""
    document_id = f"doc_{secrets.token_hex(6)}"
    # The delay is read at each upload.
    settles_at = clock.after_delay(moment, "DOCUMENT_DELAY_SECONDS", default="4")
    connection.execute(
        "INSERT INTO documents "
        "(id, application_id, kind, filename, content_type, size_bytes, uploaded_at, settles_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (
            document_id,
            application_id,
            upload.kind,
            upload.filename,
            upload.content_type,
            upload.size_bytes,
            clock.timestamp(moment),
            clock.timestamp(settles_at),
        ),
    )
    row = connection.execute("SELECT * FROM documents WHERE id = ?", (document_id,)).fetchone()
    return _to_document(row)


def remove(connection: sqlite3.Connection, application_id: str, document_id: str) -> None:
    removed = connection.execute(
        "DELETE FROM documents WHERE id = ? AND application_id = ?", (document_id, application_id)
    )
    if removed.rowcount == 0:
        raise ApiError(
            404,
            "document_not_found",
            f"Application {application_id} has no document with the id {document_id}.",
        )


def list_for(connection: sqlite3.Connection, application_id: str) -> list[Document]:
    """An application's documents, oldest first."""
    # rowid settles the order of documents uploaded in the same millisecond.
    rows = connection.execute(
        "SELECT * FROM documents WHERE application_id = ? ORDER BY uploaded_at, rowid",
        (application_id,),
    ).fetchall()
    return [_to_document(row) for row in rows]


def accepted_since(connection: sqlite3.Connection, application_id: str, since: str) -> bool:
    """Whether a document uploaded at this time or later is accepted.

    One that is still processing counts if it will be accepted once it settles.
    """
    rows = connection.execute(
        "SELECT filename FROM documents WHERE application_id = ? AND uploaded_at >= ?",
        (application_id, since),
    ).fetchall()
    return any(_rejection_reason(row["filename"]) is None for row in rows)


def _to_document(row: sqlite3.Row) -> Document:
    """Build the response. The status comes from the clock, and nothing is saved."""
    status, rejection, processed_at = "processing", None, None
    # Timestamps all have one form, so comparing them as text compares the times.
    if clock.timestamp(clock.now()) >= row["settles_at"]:
        reason = _rejection_reason(row["filename"])
        status = "rejected" if reason else "accepted"
        rejection = Rejection(reason_code=reason, message=REJECTIONS[reason]) if reason else None
        processed_at = row["settles_at"]
    return Document(
        id=row["id"],
        kind=row["kind"],
        filename=row["filename"],
        content_type=row["content_type"],
        size_bytes=row["size_bytes"],
        status=status,
        rejection=rejection,
        uploaded_at=row["uploaded_at"],
        processed_at=processed_at,
    )


def _rejection_reason(filename: str) -> str | None:
    name = filename.lower()
    return next((reason for reason in REJECTIONS if reason in name), None)
