"""Submitting: what it needs, when it is allowed and what it sets."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from tests.conftest import (
    FakeClock,
    check_statuses,
    start,
    submit,
    submitted,
    take_to,
    upload,
    uploaded,
    url,
)

PENDING = [
    {"name": "identity", "status": "pending"},
    {"name": "address", "status": "pending"},
    {"name": "screening", "status": "pending"},
]


# Before submitting


def test_the_checks_are_empty_until_the_application_is_submitted(client: TestClient) -> None:
    started = start(client, surname="Arkwright")
    assert started["checks"] == []

    saved = client.patch(url(started), json={"details": {"first_name": "Tamsin"}})
    assert saved.json()["checks"] == []

    upload(client, started)
    assert client.get(url(started)).json()["checks"] == []
    assert client.get("/api/applications").json()["items"][0]["checks"] == []


# Submitting


def test_submitting_puts_the_application_in_review(
    client: TestClient, fake_clock: FakeClock
) -> None:
    started = start(client, surname="Arkwright", details={"first_name": "Tamsin"})

    fake_clock.advance(90)
    response = submit(client, started)

    assert response.status_code == 202
    assert response.json() == {
        **started,
        "status": "in_review",
        "checks": PENDING,
        "decision": None,
        "account": None,
        "updated_at": "2026-03-04T09:31:30.000Z",
        "submitted_at": "2026-03-04T09:31:30.000Z",
    }
    assert client.get(url(started)).json() == response.json()
    assert client.get("/api/applications").json() == {"items": [response.json()]}


def test_submitting_needs_nothing_but_a_surname(client: TestClient) -> None:
    started = start(client, surname="Arkwright")

    application = submitted(client, started)

    assert application["status"] == "in_review"
    assert application["details"] == {}
    assert application["documents"] == []


def test_submitting_changes_neither_the_surname_nor_the_details(client: TestClient) -> None:
    details = {"first_name": "Tamsin", "anything": ["the", "app", {"chose": True}]}
    started = start(client, surname="  Arkwright ", details=details)

    application = submitted(client, started)

    assert application["surname"] == "  Arkwright "
    assert application["details"] == details


def test_a_body_sent_with_a_submit_is_ignored(client: TestClient) -> None:
    started = start(client, surname="Arkwright")

    response = client.post(f"{url(started)}/submit", json={"surname": "Okoro", "status": "draft"})

    assert response.status_code == 202
    assert response.json()["surname"] == "Arkwright"
    assert response.json()["status"] == "in_review"


def test_submitting_while_a_document_is_still_processing(
    client: TestClient, fake_clock: FakeClock
) -> None:
    started = start(client, surname="Arkwright")
    uploaded(client, started, filename="clear.png")

    fake_clock.advance(1)
    application = submitted(client, started)

    assert application["status"] == "in_review"
    assert [document["status"] for document in application["documents"]] == ["processing"]

    # The document settles at its own time, and the review carries on at its own.
    fake_clock.advance(3)
    read = client.get(url(started)).json()
    assert [document["status"] for document in read["documents"]] == ["accepted"]
    assert read["documents"][0]["processed_at"] == "2026-03-04T09:30:04.000Z"
    assert read["status"] == "in_review"
    assert check_statuses(read) == ["passed", "pending", "pending"]


# The surname


@pytest.mark.parametrize("surname", [None, "", " ", " \t\r\n "])
def test_submitting_needs_a_surname(client: TestClient, surname: str | None) -> None:
    started = start(client, surname=surname, details={"first_name": "Tamsin"})

    response = submit(client, started)

    assert response.status_code == 422
    assert set(response.json()) == {"error"}
    error = response.json()["error"]
    assert set(error) == {"code", "message"}
    assert error["code"] == "surname_required"
    assert error["message"]
    assert client.get(url(started)).json() == started


def test_an_application_started_with_no_body_cannot_be_submitted_yet(client: TestClient) -> None:
    started = client.post("/api/applications").json()

    assert submit(client, started).json()["error"]["code"] == "surname_required"

    client.patch(url(started), json={"surname": "Arkwright"})
    assert submit(client, started).status_code == 202


# When it is allowed


@pytest.mark.parametrize("status", ["draft", "more_info_needed"])
def test_submitting_is_allowed_from_draft_and_more_info_needed(
    client: TestClient, fake_clock: FakeClock, status: str
) -> None:
    started = start(client, surname="Arkwright")
    take_to(client, started, status)

    fake_clock.advance(30)
    response = submit(client, started)

    assert response.status_code == 202
    assert response.json()["status"] == "in_review"
    assert response.json()["checks"] == PENDING
    assert response.json()["decision"] is None
    assert response.json()["submitted_at"] == "2026-03-04T09:30:30.000Z"


@pytest.mark.parametrize("status", ["in_review", "approved", "declined"])
def test_submitting_is_refused_in_any_other_status(client: TestClient, status: str) -> None:
    started = start(client, surname="Arkwright")
    before = take_to(client, started, status)

    response = submit(client, started)

    assert response.status_code == 409
    error = response.json()["error"]
    assert set(error) == {"code", "message"}
    assert error["code"] == "application_locked"
    assert status in error["message"]
    assert client.get(url(started)).json() == before


def test_submitting_twice_does_not_start_the_review_again(
    client: TestClient, fake_clock: FakeClock
) -> None:
    started = start(client, surname="pass")
    submitted(client, started)

    fake_clock.advance(5)
    assert submit(client, started).status_code == 409

    fake_clock.advance(1)
    read = client.get(url(started)).json()
    assert read["status"] == "approved"
    assert read["submitted_at"] == "2026-03-04T09:30:00.000Z"


def test_submitting_an_unknown_application_is_not_found(client: TestClient) -> None:
    response = client.post("/api/applications/app_missing/submit")

    assert response.status_code == 404
    error = response.json()["error"]
    assert set(error) == {"code", "message"}
    assert error["code"] == "application_not_found"
    assert "app_missing" in error["message"]
