"""The SQLite file: where it lives, that data lasts, and that writes do not collide."""

from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import storage
from app.main import create_app
from tests.conftest import start, uploaded, url

REPO_ROOT = Path(__file__).resolve().parents[2]
# Made up, and unlike anything else that is ever written to the file.
MARKER = "Zyxwvutsrq"


def test_the_database_is_data_app_db_unless_app_db_says_otherwise(
    db_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert storage.database_path() == db_path

    monkeypatch.setenv("APP_DB", "")
    assert storage.database_path() == REPO_ROOT / "data" / "app.db"

    monkeypatch.delenv("APP_DB")
    assert storage.database_path() == REPO_ROOT / "data" / "app.db"


def test_data_survives_a_restart() -> None:
    first_run = TestClient(create_app())
    started = first_run.post(
        "/api/applications", json={"surname": "Arkwright", "details": {"first_name": "Tamsin"}}
    ).json()

    second_run = TestClient(create_app())

    assert second_run.get(f"/api/applications/{started['id']}").json() == started
    assert second_run.get("/api/applications").json() == {"items": [started]}


def test_the_file_is_created_when_it_is_missing(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "not" / "there" / "yet.db"
    monkeypatch.setenv("APP_DB", str(path))

    assert client.get("/api/applications").json() == {"items": []}
    assert path.exists()


def test_the_api_carries_on_when_the_file_is_replaced_while_it_runs(
    client: TestClient, db_path: Path
) -> None:
    client.post("/api/applications")

    db_path.unlink()

    assert client.get("/api/applications").json() == {"items": []}
    assert client.post("/api/applications").status_code == 201


def test_a_transaction_takes_the_write_lock_straight_away() -> None:
    """Two requests that read, then write, must not overwrite each other."""
    with storage.connect() as first, storage.connect() as second:
        second.execute("PRAGMA busy_timeout = 0")

        with (
            storage.transaction(first),
            pytest.raises(sqlite3.OperationalError, match="locked"),
        ):
            second.execute("BEGIN IMMEDIATE")

        # The lock is free again once the first transaction ends.
        with storage.transaction(second):
            pass


def test_a_transaction_that_fails_changes_nothing() -> None:
    with storage.connect() as connection:
        with pytest.raises(RuntimeError), storage.transaction(connection):
            connection.execute(
                "INSERT INTO applications (id, details, created_at, updated_at) "
                "VALUES ('app_test', '{}', '2026-03-04T09:30:00.000Z', '2026-03-04T09:30:00.000Z')"
            )
            raise RuntimeError("stop half way")

        assert connection.execute("SELECT count(*) FROM applications").fetchone()[0] == 0


def test_a_transaction_that_sqlite_already_undid_reports_the_first_error() -> None:
    """After some errors, such as a full disk, SQLite undoes the transaction by itself."""
    with (
        storage.connect() as connection,
        pytest.raises(RuntimeError, match="the error that matters"),
        storage.transaction(connection),
    ):
        connection.execute("ROLLBACK")
        raise RuntimeError("the error that matters")


# What a reset removes is gone from the file itself, not only from the tables.
# Left to itself, SQLite marks the space as free and leaves the old bytes there,
# where anything that reads the file can still find them.


def reset_through_the_api(client: TestClient, path: Path) -> None:
    assert client.post("/api/dev/reset").status_code == 200


def reset_with_make_generate(client: TestClient, path: Path) -> None:
    """Run the script behind `make generate` and `make reset`, in a process of its own."""
    subprocess.run(
        [sys.executable, "scripts/generate.py"],
        cwd=REPO_ROOT / "backend",
        env={**os.environ, "APP_DB": str(path)},
        capture_output=True,
        check=True,
    )


def files_holding_the_marker(path: Path) -> list[str]:
    """The database, and any file SQLite keeps beside it, that still has the marker in it."""
    beside = sorted(path.parent.glob(f"{path.name}*"))
    return [file.name for file in beside if MARKER.encode() in file.read_bytes()]


@pytest.mark.parametrize("reset", [reset_through_the_api, reset_with_make_generate])
def test_a_reset_leaves_nothing_that_was_typed_in_the_file(
    client: TestClient, db_path: Path, reset: Callable[[TestClient, Path], None]
) -> None:
    reset(client, db_path)
    for number in range(5):
        application = start(
            client,
            surname=f"{MARKER} surname {number}",
            # The last one is too long for one page of the file, so it is spread over several.
            details={"anything": f"{MARKER} detail {number} " * (20 if number < 4 else 2000)},
        )
        uploaded(client, application, filename=f"{MARKER} {number}.png", kind=f"{MARKER} kind")
        # Typed over, as well as removed by the reset below.
        saved = client.patch(url(application), json={"details": {"more": f"{MARKER} more"}})
        assert saved.status_code == 200
    assert files_holding_the_marker(db_path) == [db_path.name]

    reset(client, db_path)

    assert files_holding_the_marker(db_path) == []
    assert len(client.get("/api/applications").json()["items"]) == 5


def test_a_document_that_is_removed_leaves_nothing_in_the_file(
    client: TestClient, db_path: Path
) -> None:
    application = start(client)
    document = uploaded(client, application, filename=f"{MARKER}.png", kind=f"{MARKER} kind")
    assert files_holding_the_marker(db_path) == [db_path.name]

    assert client.delete(f"{url(application)}/documents/{document['id']}").status_code == 204

    assert files_holding_the_marker(db_path) == []
