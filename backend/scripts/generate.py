#!/usr/bin/env python3
"""Create the database afresh with the example applications.

    make generate    (make reset does the same)

The result is the same every time. Everything already in the database is lost.
The API can stay running while this happens.
"""

from __future__ import annotations

from pathlib import Path

from app import seed, storage


def main() -> None:
    path = storage.database_path()
    # Start from an empty file, so nothing is left over from an older version of the
    # tables. SQLite's journal goes too, as it must never outlive its database.
    for leftover in (path, Path(f"{path}-journal")):
        leftover.unlink(missing_ok=True)

    with storage.connect() as connection:
        seed.reset(connection)

    print(f"Wrote {len(seed.APPLICATIONS)} example applications to {path}")


if __name__ == "__main__":
    main()
