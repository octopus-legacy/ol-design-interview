"""The example applications that `make generate` and `make reset` put in the database.

There is one in each status. Everyone here is invented. Ids and times are fixed,
so the result is the same every time.

The one key inside details and the kinds of document are only examples. The API
accepts any keys and any kind, and what to collect is for the app to decide.

No surname here is one that decides a result, so every example stays as it is
until something is done to it. The three with a decision were given it on demand,
the way `make result` does.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from app import storage

APPLICATIONS: list[dict[str, Any]] = [
    # Started and not submitted. It has one document (see below).
    {
        "id": "app_7c1e5a9d03b2",
        "status": "draft",
        "surname": "Arkwright",
        "details": {"first_name": "Tamsin"},
        "created_at": "2026-02-09T10:12:44.000Z",
        "updated_at": "2026-02-09T10:24:51.000Z",
        "submitted_at": None,
        "result_due_at": None,
        "decided_at": None,
    },
    # Submitted and still waiting. Two checks have passed and the third never
    # settles, so it stays in review until a result is delivered on demand.
    {
        "id": "app_2f8b6d4e91a7",
        "status": "in_review",
        "surname": "Okoro",
        "details": {"first_name": "Desmond"},
        "created_at": "2026-02-11T18:47:03.000Z",
        "updated_at": "2026-02-11T18:52:36.000Z",
        "submitted_at": "2026-02-11T18:52:36.000Z",
        "result_due_at": "2026-02-11T18:52:42.000Z",
        "decided_at": None,
    },
    # Asked for more information. The document uploaded before the submit was
    # rejected (see below).
    {
        "id": "app_e40a3c7f15d8",
        "status": "more_info_needed",
        "surname": "Marlowe",
        "details": {"first_name": "Ffion"},
        "created_at": "2026-02-12T08:05:19.000Z",
        "updated_at": "2026-02-12T08:14:02.000Z",
        "submitted_at": "2026-02-12T08:13:21.000Z",
        "result_due_at": "2026-02-12T08:13:27.000Z",
        "decided_at": "2026-02-12T08:14:02.000Z",
    },
    # Approved, so it has an account.
    {
        "id": "app_b58d2e6a47c1",
        "status": "approved",
        "surname": "Fairweather",
        "details": {"first_name": "Imogen"},
        "created_at": "2026-02-13T14:20:58.000Z",
        "updated_at": "2026-02-13T14:26:49.000Z",
        "submitted_at": "2026-02-13T14:26:10.000Z",
        "result_due_at": "2026-02-13T14:26:16.000Z",
        "decided_at": "2026-02-13T14:26:49.000Z",
    },
    # Declined, which is final.
    {
        "id": "app_09f3a1c6e2b4",
        "status": "declined",
        "surname": "Pettigrew",
        "details": {"first_name": "Lachlan"},
        "created_at": "2026-02-16T11:38:27.000Z",
        "updated_at": "2026-02-16T11:45:30.000Z",
        "submitted_at": "2026-02-16T11:44:05.000Z",
        "result_due_at": "2026-02-16T11:44:11.000Z",
        "decided_at": "2026-02-16T11:45:30.000Z",
    },
]


# Two of the files in sample-documents/. Both settled long ago. The file name
# decides the result, so the first shows as accepted and the second as rejected
# for being blurry.
DOCUMENTS: list[dict[str, Any]] = [
    {
        "id": "doc_91b4e07a2c5d",
        "application_id": "app_7c1e5a9d03b2",
        "kind": "any_kind",
        "filename": "clear.png",
        "content_type": "image/png",
        "size_bytes": 32210,
        "uploaded_at": "2026-02-09T10:24:51.000Z",
        "settles_at": "2026-02-09T10:24:55.000Z",
    },
    {
        "id": "doc_3d6f8a10c9e4",
        "application_id": "app_e40a3c7f15d8",
        "kind": "another_kind",
        "filename": "blurry.png",
        "content_type": "image/png",
        "size_bytes": 82606,
        "uploaded_at": "2026-02-12T08:11:47.000Z",
        "settles_at": "2026-02-12T08:11:51.000Z",
    },
]


def reset(connection: sqlite3.Connection) -> None:
    """Replace everything in the database with the examples."""
    with storage.transaction(connection):
        connection.execute("DELETE FROM documents")
        connection.execute("DELETE FROM applications")
        add_examples(connection)


def add_examples(connection: sqlite3.Connection) -> None:
    """Add the examples to tables that are empty. The caller has a transaction open."""
    connection.executemany(
        "INSERT INTO applications (id, status, surname, details, created_at, updated_at, "
        "submitted_at, result_due_at, decided_at) VALUES (:id, :status, :surname, "
        ":details, :created_at, :updated_at, :submitted_at, :result_due_at, :decided_at)",
        [
            {**application, "details": json.dumps(application["details"])}
            for application in APPLICATIONS
        ],
    )
    connection.executemany(
        "INSERT INTO documents (id, application_id, kind, filename, content_type, "
        "size_bytes, uploaded_at, settles_at) VALUES (:id, :application_id, :kind, "
        ":filename, :content_type, :size_bytes, :uploaded_at, :settles_at)",
        DOCUMENTS,
    )
