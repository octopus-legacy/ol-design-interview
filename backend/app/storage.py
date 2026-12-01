"""The SQLite database. One file, opened afresh for each piece of work.

The file is data/app.db at the repo root, unless the APP_DB environment variable
names another. Nothing stays open between requests, so the file can be replaced
with `make reset` while the API is running.
"""

from __future__ import annotations

import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parents[2] / "data" / "app.db"

# One row for each application. Things an application has many of get a table of
# their own that points back here with application_id.
SCHEMA = """
CREATE TABLE IF NOT EXISTS applications (
    id              TEXT PRIMARY KEY,
    status          TEXT NOT NULL DEFAULT 'draft' CHECK (
                        status IN ('draft', 'in_review', 'more_info_needed', 'approved', 'declined')
                    ),
    surname         TEXT,
    details         TEXT NOT NULL DEFAULT '{}',
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL,
    submitted_at    TEXT,
    -- The plan, saved at each submit so that a later read never has to decide
    -- anything. result_due_at is the submit time plus RESULT_DELAY_SECONDS.
    -- planned_outcome is what the status becomes then. When it is NULL nothing is
    -- planned, and the application stays in review until a result is delivered.
    planned_outcome TEXT CHECK (
                        planned_outcome IN ('approved', 'declined', 'more_info_needed')
                    ),
    result_due_at   TEXT,
    -- When the result arrived. NULL while there is none.
    decided_at      TEXT
);

-- What describes an uploaded file. There is no column for its contents, which are
-- never stored. settles_at is when the status stops being processing.
CREATE TABLE IF NOT EXISTS documents (
    id             TEXT PRIMARY KEY,
    application_id TEXT NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
    kind           TEXT NOT NULL,
    filename       TEXT NOT NULL,
    content_type   TEXT NOT NULL,
    size_bytes     INTEGER NOT NULL,
    uploaded_at    TEXT NOT NULL,
    settles_at     TEXT NOT NULL
);
"""


def database_path() -> Path:
    return Path(os.environ.get("APP_DB") or DEFAULT_PATH)


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    """Open the database, creating the file and its tables if they are missing."""
    path = database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    # isolation_level=None stops the sqlite3 module starting transactions by itself.
    # A single statement is saved straight away, and transaction() groups several.
    connection = sqlite3.connect(path, isolation_level=None)
    try:
        connection.row_factory = sqlite3.Row
        # SQLite only enforces foreign keys on a connection that asks for it.
        connection.execute("PRAGMA foreign_keys = ON")
        # Left to itself, SQLite keeps the bytes of a row it has removed in the
        # file, in space it marks as free. With this, they are written over with
        # zeros, so what `make reset` removes is gone from the file as well.
        connection.execute("PRAGMA secure_delete = ON")
        connection.executescript(SCHEMA)
        yield connection
    finally:
        connection.close()


@contextmanager
def transaction(connection: sqlite3.Connection) -> Iterator[None]:
    """Group statements so that either all of them are saved or none are.

    IMMEDIATE takes the write lock at the start. A request that reads a row and
    then writes it back cannot have another request change the row in between.
    A request that reads from two tables sees both as they were at one moment.
    """
    connection.execute("BEGIN IMMEDIATE")
    try:
        yield
    except BaseException:
        # After some errors, such as a full disk, SQLite has already undone the
        # transaction. A second ROLLBACK would fail and hide the error that matters.
        if connection.in_transaction:
            connection.execute("ROLLBACK")
        raise
    connection.execute("COMMIT")
