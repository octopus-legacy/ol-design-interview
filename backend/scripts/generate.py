#!/usr/bin/env python3
"""Create the database afresh with the example applications.

    make generate    (make reset does the same)

The result is the same every time. Everything already in the database is lost.
The API can stay running while this happens.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from app import seed, storage


def main() -> None:
    path = storage.database_path()
    try:
        _replace_everything()
    except sqlite3.DatabaseError as error:
        # For a file that is not a database SQLite can read, the error is of this
        # class itself. An error of a class under it is a problem to report: a
        # database that is busy, a disk that is full, or an example that cannot be
        # saved. The file then stays as it was.
        if type(error) is not sqlite3.DatabaseError:
            raise
        # The API cannot be using a file that SQLite cannot read. Only then is the
        # file deleted, and SQLite's journal with it, as that must never outlive
        # its database.
        for leftover in (path, Path(f"{path}-journal")):
            leftover.unlink(missing_ok=True)
        _replace_everything()

    print(f"Wrote {len(seed.APPLICATIONS)} example applications to {path}")


def _replace_everything() -> None:
    """Replace every table, and everything in it, with the examples.

    The file itself is kept, and the whole change is one transaction. The API may
    have the file open. Deleting it then makes requests fail, and so can this
    script. In one transaction a request sees the old data or the examples, and
    nothing in between.

    Every table is made again, so nothing is left over from an older version of
    the tables.
    """
    with storage.connect() as connection:
        # The old tables go in no particular order, so the links between them are
        # not enforced while they do. The new rows are checked before the commit.
        connection.execute("PRAGMA foreign_keys = OFF")
        tables = connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
        ).fetchall()
        # A name is put in double quotes, and a double quote inside one is written twice.
        names = [row["name"].replace('"', '""') for row in tables]
        drops = "".join(f'DROP TABLE IF EXISTS "{name}";\n' for name in names)
        # executescript is the one way to run the schema, and it ends a transaction
        # that is already open. So the script opens the transaction itself, and it
        # stays open afterwards. If anything below fails, closing the connection
        # undoes all of it.
        connection.executescript(f"BEGIN IMMEDIATE;\n{drops}{storage.SCHEMA}")
        seed.add_examples(connection)
        if connection.execute("PRAGMA foreign_key_check").fetchall():
            raise RuntimeError("An example document points at an application that is not there.")
        connection.execute("COMMIT")


if __name__ == "__main__":
    main()
