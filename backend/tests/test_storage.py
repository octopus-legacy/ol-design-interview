"""The SQLite file: where it lives, that data lasts, and that writes do not collide."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import storage
from app.main import create_app

REPO_ROOT = Path(__file__).resolve().parents[2]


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
