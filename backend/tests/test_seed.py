"""The example applications behind `make generate` and `make reset`."""

from __future__ import annotations

import json
import os
import re
import runpy
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import clock, seed, storage
from tests.conftest import FakeClock, check_statuses, deliver, submitted, uploaded

BACKEND = Path(__file__).resolve().parents[1]
STATUSES = ["draft", "in_review", "more_info_needed", "approved", "declined"]
DRAFT = "app_7c1e5a9d03b2"
IN_REVIEW = "app_2f8b6d4e91a7"
MORE_INFO_NEEDED = "app_e40a3c7f15d8"
APPROVED = "app_b58d2e6a47c1"
DECLINED = "app_09f3a1c6e2b4"
TIMESTAMP = r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z"


def run_generate(path: Path) -> str:
    """Run the script the way `make generate` does, against a temporary file."""
    result = subprocess.run(
        [sys.executable, "scripts/generate.py"],
        cwd=BACKEND,
        env={**os.environ, "APP_DB": str(path)},
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout


def dump(path: Path) -> list[str]:
    with closing(sqlite3.connect(path)) as connection:
        return list(connection.iterdump())


@pytest.fixture
def seeded(client: TestClient) -> dict[str, dict]:
    """The examples as the API sends them, read with the real clock, by id."""
    with storage.connect() as connection:
        seed.reset(connection)
    return {item["id"]: item for item in client.get("/api/applications").json()["items"]}


# Generating


def test_generate_writes_five_examples_one_in_each_status(
    client: TestClient, db_path: Path
) -> None:
    output = run_generate(db_path)

    items = client.get("/api/applications").json()["items"]
    assert len(items) == 5
    assert {item["id"] for item in items} == {
        DRAFT,
        IN_REVIEW,
        MORE_INFO_NEEDED,
        APPROVED,
        DECLINED,
    }
    assert sorted(item["status"] for item in items) == sorted(STATUSES)
    assert str(db_path) in output


def test_generate_gives_the_same_result_every_time(tmp_path: Path) -> None:
    first, second = tmp_path / "first.db", tmp_path / "second.db"

    run_generate(first)
    run_generate(second)
    run_generate(second)

    assert dump(first) == dump(second)


def change_everything(client: TestClient) -> None:
    """Add an application, change the draft and its documents, and move three others on."""
    client.post("/api/applications", json={"surname": "Extra"})
    client.patch(f"/api/applications/{DRAFT}", json={"surname": "Changed"})
    seeded_document = client.get(f"/api/applications/{DRAFT}").json()["documents"][0]
    removed = client.delete(f"/api/applications/{DRAFT}/documents/{seeded_document['id']}")
    assert removed.status_code == 204
    uploaded(client, {"id": DRAFT}, filename="expired.png")
    submitted(client, {"id": DRAFT})
    assert deliver(client, {"id": IN_REVIEW}, "approved").status_code == 200
    submitted(client, {"id": MORE_INFO_NEEDED})


def test_generate_starts_afresh(client: TestClient, db_path: Path) -> None:
    run_generate(db_path)
    seeded = client.get("/api/applications").json()
    change_everything(client)
    assert client.get("/api/applications").json() != seeded

    run_generate(db_path)

    assert client.get("/api/applications").json() == seeded


def test_generate_replaces_a_file_left_by_an_older_version(
    client: TestClient, db_path: Path
) -> None:
    with closing(sqlite3.connect(db_path)) as connection:
        connection.execute("CREATE TABLE applications (id TEXT PRIMARY KEY, old_column TEXT)")
        connection.commit()

    run_generate(db_path)

    assert len(client.get("/api/applications").json()["items"]) == 5


def test_generate_leaves_nothing_from_an_older_version_behind(tmp_path: Path) -> None:
    fresh, older = tmp_path / "fresh.db", tmp_path / "older.db"
    with closing(sqlite3.connect(older)) as connection:
        connection.execute("CREATE TABLE applications (id TEXT PRIMARY KEY, old_column TEXT)")
        connection.execute("CREATE TABLE notes (application_id TEXT REFERENCES applications(id))")
        connection.execute("INSERT INTO applications VALUES ('app_old', 'old')")
        connection.execute("INSERT INTO notes VALUES ('app_old')")
        connection.commit()

    run_generate(fresh)
    run_generate(older)

    assert dump(older) == dump(fresh)


def test_generate_keeps_the_file_so_the_api_can_have_it_open(
    client: TestClient, db_path: Path
) -> None:
    """Deleting the file under a request that is using it makes that request fail."""
    run_generate(db_path)
    before = db_path.stat().st_ino
    change_everything(client)

    with closing(sqlite3.connect(db_path)) as reader:
        # A request that is part of the way through reading.
        reader.execute("BEGIN")
        assert reader.execute("SELECT count(*) FROM applications").fetchone() == (6,)
        reader.execute("COMMIT")
        run_generate(db_path)
        # The same connection sees the examples, with nothing to reopen.
        assert reader.execute("SELECT count(*) FROM applications").fetchone() == (5,)

    assert db_path.stat().st_ino == before


def test_generate_replaces_a_file_that_is_not_a_database(client: TestClient, db_path: Path) -> None:
    db_path.write_bytes(b"This is not a database. " * 100)

    run_generate(db_path)

    assert len(client.get("/api/applications").json()["items"]) == 5


def test_generate_keeps_the_database_when_an_example_cannot_be_saved(
    client: TestClient, db_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only a file that is not a database is deleted. Any other failure changes nothing."""
    run_generate(db_path)
    change_everything(client)
    before = client.get("/api/applications").json()
    broken = [{**seed.APPLICATIONS[0], "status": "not_a_status"}, *seed.APPLICATIONS[1:]]
    monkeypatch.setattr(seed, "APPLICATIONS", broken)
    generate = runpy.run_path(str(BACKEND / "scripts" / "generate.py"))

    with pytest.raises(sqlite3.IntegrityError):
        generate["main"]()

    assert client.get("/api/applications").json() == before


def test_reset_puts_the_examples_back_without_a_restart(client: TestClient) -> None:
    with storage.connect() as connection:
        seed.reset(connection)
    seeded = client.get("/api/applications").json()
    change_everything(client)
    assert client.get("/api/applications").json() != seeded

    with storage.connect() as connection:
        seed.reset(connection)

    assert client.get("/api/applications").json() == seeded


# What the examples are


def test_there_is_exactly_one_example_in_each_status(seeded: dict[str, dict]) -> None:
    assert [example["status"] for example in seed.APPLICATIONS] == STATUSES
    assert {application["status"]: key for key, application in seeded.items()} == {
        "draft": DRAFT,
        "in_review": IN_REVIEW,
        "more_info_needed": MORE_INFO_NEEDED,
        "approved": APPROVED,
        "declined": DECLINED,
    }


def test_each_example_reads_back_in_the_full_shape(
    client: TestClient, seeded: dict[str, dict]
) -> None:
    assert len(seeded) == 5
    for application in seeded.values():
        assert client.get(f"/api/applications/{application['id']}").json() == application
        assert set(application) == {
            "id",
            "status",
            "surname",
            "details",
            "documents",
            "checks",
            "decision",
            "account",
            "created_at",
            "updated_at",
            "submitted_at",
        }


def test_the_examples_read_the_same_whenever_they_are_read(
    client: TestClient, seeded: dict[str, dict], fake_clock: FakeClock
) -> None:
    """Read above with the real clock. Here a month after the examples, then years on."""
    for seconds in (0, 6, 5 * 365 * 86_400):
        fake_clock.advance(seconds)
        items = client.get("/api/applications").json()["items"]
        assert {item["id"]: item for item in items} == seeded


def test_the_draft_has_an_accepted_document(seeded: dict[str, dict]) -> None:
    assert seeded[DRAFT] == {
        "id": DRAFT,
        "status": "draft",
        "surname": "Arkwright",
        "details": {"first_name": "Tamsin"},
        "documents": [
            {
                "id": "doc_91b4e07a2c5d",
                "kind": "any_kind",
                "filename": "clear.png",
                "content_type": "image/png",
                "size_bytes": 32210,
                "status": "accepted",
                "rejection": None,
                "uploaded_at": "2026-02-09T10:24:51.000Z",
                "processed_at": "2026-02-09T10:24:55.000Z",
            }
        ],
        "checks": [],
        "decision": None,
        "account": None,
        "created_at": "2026-02-09T10:12:44.000Z",
        "updated_at": "2026-02-09T10:24:51.000Z",
        "submitted_at": None,
    }


def test_the_one_in_review_is_still_waiting_on_its_last_check(seeded: dict[str, dict]) -> None:
    assert seeded[IN_REVIEW] == {
        "id": IN_REVIEW,
        "status": "in_review",
        "surname": "Okoro",
        "details": {"first_name": "Desmond"},
        "documents": [],
        "checks": [
            {"name": "identity", "status": "passed"},
            {"name": "address", "status": "passed"},
            {"name": "screening", "status": "pending"},
        ],
        "decision": None,
        "account": None,
        "created_at": "2026-02-11T18:47:03.000Z",
        "updated_at": "2026-02-11T18:52:36.000Z",
        "submitted_at": "2026-02-11T18:52:36.000Z",
    }


def test_the_one_in_review_never_gets_a_result_by_itself(
    client: TestClient, seeded: dict[str, dict], fake_clock: FakeClock
) -> None:
    for seconds in (6, 3600, 50 * 365 * 86_400):
        fake_clock.advance(seconds)
        assert client.get(f"/api/applications/{IN_REVIEW}").json() == seeded[IN_REVIEW]

    # It is there to be given one on demand.
    delivered = deliver(client, seeded[IN_REVIEW], "approved")
    assert delivered.status_code == 200
    assert delivered.json()["status"] == "approved"


def test_the_one_that_needs_more_has_its_request_and_a_rejected_document(
    seeded: dict[str, dict],
) -> None:
    application = seeded[MORE_INFO_NEEDED]
    [request] = application["decision"]["requests"]
    [document] = application["documents"]

    assert application == {
        "id": MORE_INFO_NEEDED,
        "status": "more_info_needed",
        "surname": "Marlowe",
        "details": {"first_name": "Ffion"},
        "documents": [
            {
                "id": "doc_3d6f8a10c9e4",
                "kind": "another_kind",
                "filename": "blurry.png",
                "content_type": "image/png",
                "size_bytes": 82606,
                "status": "rejected",
                "rejection": {"reason_code": "blurry", "message": document["rejection"]["message"]},
                "uploaded_at": "2026-02-12T08:11:47.000Z",
                "processed_at": "2026-02-12T08:11:51.000Z",
            }
        ],
        "checks": [
            {"name": "identity", "status": "passed"},
            {"name": "address", "status": "needs_attention"},
            {"name": "screening", "status": "passed"},
        ],
        "decision": {
            "outcome": "more_info_needed",
            "decided_at": "2026-02-12T08:14:02.000Z",
            "requests": [
                {
                    "document_kind": "any_kind",
                    "reason_code": "address_not_confirmed",
                    "message": request["message"],
                }
            ],
        },
        "account": None,
        "created_at": "2026-02-12T08:05:19.000Z",
        "updated_at": "2026-02-12T08:14:02.000Z",
        "submitted_at": "2026-02-12T08:13:21.000Z",
    }
    assert request["message"]
    assert document["rejection"]["message"]


def test_the_one_that_needs_more_can_be_answered(
    client: TestClient, seeded: dict[str, dict], fake_clock: FakeClock
) -> None:
    application = seeded[MORE_INFO_NEEDED]

    uploaded(client, application, filename="clear.png", kind="another_kind")
    again = submitted(client, application)
    assert again["status"] == "in_review"
    assert check_statuses(again) == ["pending", "pending", "pending"]

    fake_clock.advance(6)
    assert client.get(f"/api/applications/{MORE_INFO_NEEDED}").json()["status"] == "approved"


def test_the_approved_one_has_its_account(seeded: dict[str, dict]) -> None:
    assert seeded[APPROVED] == {
        "id": APPROVED,
        "status": "approved",
        "surname": "Fairweather",
        "details": {"first_name": "Imogen"},
        "documents": [],
        "checks": [
            {"name": "identity", "status": "passed"},
            {"name": "address", "status": "passed"},
            {"name": "screening", "status": "passed"},
        ],
        "decision": {"outcome": "approved", "decided_at": "2026-02-13T14:26:49.000Z"},
        # Invented. The number is worked out from the id, so it never changes.
        "account": {
            "account_name": "Example Current Account",
            "sort_code": "00-00-00",
            "account_number": "10182385",
        },
        "created_at": "2026-02-13T14:20:58.000Z",
        "updated_at": "2026-02-13T14:26:49.000Z",
        "submitted_at": "2026-02-13T14:26:10.000Z",
    }


def test_the_declined_one_has_its_decision(seeded: dict[str, dict]) -> None:
    application = seeded[DECLINED]

    assert application == {
        "id": DECLINED,
        "status": "declined",
        "surname": "Pettigrew",
        "details": {"first_name": "Lachlan"},
        "documents": [],
        "checks": [
            {"name": "identity", "status": "passed"},
            {"name": "address", "status": "passed"},
            {"name": "screening", "status": "failed"},
        ],
        "decision": {
            "outcome": "declined",
            "decided_at": "2026-02-16T11:45:30.000Z",
            "message": application["decision"]["message"],
        },
        "account": None,
        "created_at": "2026-02-16T11:38:27.000Z",
        "updated_at": "2026-02-16T11:45:30.000Z",
        "submitted_at": "2026-02-16T11:44:05.000Z",
    }
    assert application["decision"]["message"]


@pytest.mark.parametrize("example", [APPROVED, DECLINED])
def test_the_approved_and_declined_examples_cannot_change(
    client: TestClient, seeded: dict[str, dict], example: str
) -> None:
    responses = [
        client.patch(f"/api/applications/{example}", json={"surname": "Changed"}),
        client.post(f"/api/applications/{example}/submit"),
        deliver(client, seeded[example], "more_info_needed"),
    ]

    assert [response.status_code for response in responses] == [409, 409, 409]
    assert client.get(f"/api/applications/{example}").json() == seeded[example]


# What the examples leave for the app to decide


def test_the_details_hold_a_first_name_and_nothing_else(
    seeded: dict[str, dict], db_path: Path
) -> None:
    """What else to collect is for the app to decide, so no example suggests a list."""
    for example in seed.APPLICATIONS:
        assert set(example["details"]) == {"first_name"}
        assert isinstance(example["details"]["first_name"], str)
        assert example["details"]["first_name"].strip()
        assert seeded[example["id"]]["details"] == example["details"]

    with closing(sqlite3.connect(db_path)) as connection:
        saved = [
            json.loads(row[0]) for row in connection.execute("SELECT details FROM applications")
        ]
    assert len(saved) == 5
    assert all(set(details) == {"first_name"} for details in saved)


def test_the_database_holds_the_examples_and_nothing_else(tmp_path: Path) -> None:
    """Read from the file itself, so nothing can sit in a table or column the API leaves out."""
    path = tmp_path / "generated.db"
    run_generate(path)

    with closing(sqlite3.connect(path)) as connection:
        connection.row_factory = sqlite3.Row
        tables = {
            row["name"]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        applications = [
            dict(row) for row in connection.execute("SELECT * FROM applications ORDER BY rowid")
        ]
        documents = [
            dict(row) for row in connection.execute("SELECT * FROM documents ORDER BY rowid")
        ]

    assert tables == {"applications", "documents"}
    assert documents == seed.DOCUMENTS
    assert [{**row, "details": json.loads(row["details"])} for row in applications] == [
        # No result is planned for an example, so the clock never gives it one.
        {**example, "planned_outcome": None}
        for example in seed.APPLICATIONS
    ]


def test_every_example_has_a_surname_that_decides_nothing(seeded: dict[str, dict]) -> None:
    """The examples stay as they are. None is waiting for the clock to give it a result."""
    surnames = [example["surname"] for example in seed.APPLICATIONS]

    assert all(surname and surname.strip() for surname in surnames)
    assert len(set(surnames)) == 5
    assert not {surname.strip().lower() for surname in surnames} & {"pass", "fail", "info"}


# Ids and times


def test_the_ids_are_fixed_and_prefixed() -> None:
    application_ids = [example["id"] for example in seed.APPLICATIONS]
    document_ids = [document["id"] for document in seed.DOCUMENTS]

    assert len(set(application_ids)) == len(application_ids) == 5
    assert all(re.fullmatch(r"app_[0-9a-f]{12}", item) for item in application_ids)
    assert len(set(document_ids)) == len(document_ids) == 2
    assert all(re.fullmatch(r"doc_[0-9a-f]{12}", item) for item in document_ids)
    assert {document["application_id"] for document in seed.DOCUMENTS} == {DRAFT, MORE_INFO_NEEDED}


def test_every_time_is_fixed_in_the_past_and_in_order() -> None:
    now = clock.timestamp(clock.now())

    for example in seed.APPLICATIONS:
        times = [
            example[key]
            for key in ("created_at", "submitted_at", "result_due_at", "decided_at")
            if example[key] is not None
        ]
        assert all(re.fullmatch(TIMESTAMP, time) for time in [*times, example["updated_at"]])
        assert times == sorted(set(times))
        assert example["created_at"] <= example["updated_at"] < now
        if example["status"] == "draft":
            assert times == [example["created_at"]]
        elif example["status"] == "in_review":
            assert example["decided_at"] is None
            assert example["updated_at"] == example["submitted_at"]
        else:
            assert example["updated_at"] == example["decided_at"]


def test_the_example_documents_were_uploaded_before_any_submit() -> None:
    applications = {example["id"]: example for example in seed.APPLICATIONS}

    for document in seed.DOCUMENTS:
        application = applications[document["application_id"]]
        assert re.fullmatch(TIMESTAMP, document["uploaded_at"])
        assert re.fullmatch(TIMESTAMP, document["settles_at"])
        assert application["created_at"] < document["uploaded_at"] < document["settles_at"]
        assert document["uploaded_at"] <= application["updated_at"]
        if application["submitted_at"] is not None:
            assert document["settles_at"] < application["submitted_at"]
