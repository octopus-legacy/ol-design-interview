"""Applications: starting one, reading it back, saving progress and the locked rule."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from app import applications, documents, seed, storage
from app.models import ApplicationInput, Document
from tests.conftest import FakeClock, deliver, start, submit, take_to, url

# Starting and reading


def test_a_new_application_has_the_full_shape(client: TestClient, fake_clock: FakeClock) -> None:
    response = client.post("/api/applications")

    assert response.status_code == 201
    body = response.json()
    assert body["id"].startswith("app_")
    assert body == {
        "id": body["id"],
        "status": "draft",
        "surname": None,
        "details": {},
        "documents": [],
        "checks": [],
        "decision": None,
        "account": None,
        "created_at": "2026-03-04T09:30:00.000Z",
        "updated_at": "2026-03-04T09:30:00.000Z",
        "submitted_at": None,
    }


def test_an_application_can_start_with_a_surname_and_details(client: TestClient) -> None:
    response = client.post(
        "/api/applications", json={"surname": "Arkwright", "details": {"first_name": "Tamsin"}}
    )

    assert response.status_code == 201
    assert response.json()["surname"] == "Arkwright"
    assert response.json()["details"] == {"first_name": "Tamsin"}


def test_every_application_gets_its_own_id(client: TestClient) -> None:
    ids = {start(client)["id"] for _ in range(25)}

    assert len(ids) == 25


def test_an_application_is_started_and_read_back_in_one_transaction(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A reset between the two would answer the start with a 404."""

    def fail(*_: object) -> None:
        raise RuntimeError("The application could not be read back.")

    with monkeypatch.context() as patch:
        patch.setattr(applications, "_find", fail)
        with pytest.raises(RuntimeError):
            applications.create(ApplicationInput(surname="Arkwright"))

    assert client.get("/api/applications").json() == {"items": []}


# A reset while the API is running
#
# `make reset` runs in a process of its own and can land at any moment. An
# application is put together in two steps: its own row is read, then its
# documents. A reset between the two would give an answer that was never true,
# with the application from before the reset and the documents from after it.


def example(status: str) -> dict:
    """The example application that a reset leaves in this status."""
    return next(item for item in seed.APPLICATIONS if item["status"] == status)


@contextmanager
def a_reset_tried_in_the_middle(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[str]]:
    """Try a reset at the worst moment, part of the way through putting an application together.

    That is after the application's own row has been read and before its
    documents are. The reset comes from a second connection, as it does from
    `make reset`. The list says what became of the try. A reset that cannot
    start at that moment waits for its turn. Here it gives up at once
    instead, so that no test waits with it.
    """
    read_documents = documents.list_for
    tries: list[str] = []

    def reset_then_read(connection: sqlite3.Connection, application_id: str) -> list[Document]:
        if not tries:
            with storage.connect() as second:
                second.execute("PRAGMA busy_timeout = 0")
                try:
                    seed.reset(second)
                except sqlite3.OperationalError as error:
                    assert "locked" in str(error)
                    tries.append("had to wait")
                else:
                    tries.append("went through")
        return read_documents(connection, application_id)

    with monkeypatch.context() as patch:
        patch.setattr(documents, "list_for", reset_then_read)
        yield tries


def read_one(client: TestClient) -> Response:
    return client.get(url(example("draft")))


def read_the_list(client: TestClient) -> Response:
    return client.get("/api/applications")


def start_one(client: TestClient) -> Response:
    return client.post("/api/applications", json={"surname": "Arkwright"})


def save(client: TestClient) -> Response:
    return client.patch(url(example("draft")), json={"details": {"first_name": "Tamsin"}})


def send(client: TestClient) -> Response:
    return submit(client, example("draft"))


def deliver_a_result(client: TestClient) -> Response:
    return deliver(client, example("in_review"), "approved")


def reset_through_the_api(client: TestClient) -> Response:
    return client.post("/api/dev/reset")


@pytest.mark.parametrize("read", [read_one, read_the_list])
def test_a_read_never_mixes_what_was_there_before_a_reset_with_what_is_there_after(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, read: Callable[[TestClient], Response]
) -> None:
    with storage.connect() as connection:
        seed.reset(connection)
    # The example draft is changed in both steps: its own row, and its documents.
    draft = client.get(url(example("draft"))).json()
    assert client.patch(url(draft), json={"surname": "Changed"}).status_code == 200
    [document] = draft["documents"]
    assert client.delete(f"{url(draft)}/documents/{document['id']}").status_code == 204
    before = read(client).json()

    with a_reset_tried_in_the_middle(monkeypatch) as tries:
        during = read(client).json()

    # All of the answer is from before the reset, which had to wait for the read.
    assert during == before
    assert tries == ["had to wait"]


@pytest.mark.parametrize(
    "answer",
    [read_one, read_the_list, start_one, save, send, deliver_a_result, reset_through_the_api],
)
def test_a_reset_has_to_wait_for_any_answer_that_holds_an_application(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, answer: Callable[[TestClient], Response]
) -> None:
    """Every route that answers with an application, or with the list, reads in one transaction."""
    with storage.connect() as connection:
        seed.reset(connection)

    with a_reset_tried_in_the_middle(monkeypatch) as tries:
        response = answer(client)

    assert response.status_code in (200, 201, 202)
    assert tries == ["had to wait"]


def test_the_full_lifecycle(client: TestClient, fake_clock: FakeClock) -> None:
    started = start(client)
    assert client.get(url(started)).json() == started

    fake_clock.advance(60)
    saved = client.patch(
        url(started), json={"surname": "Arkwright", "details": {"first_name": "Tamsin"}}
    )
    assert saved.status_code == 200

    fake_clock.advance(60)
    saved_again = client.patch(url(started), json={"details": {"note": "saved later"}})
    assert saved_again.status_code == 200

    expected = {
        **started,
        "surname": "Arkwright",
        "details": {"first_name": "Tamsin", "note": "saved later"},
        "updated_at": "2026-03-04T09:32:00.000Z",
    }
    assert saved_again.json() == expected
    assert client.get(url(started)).json() == expected
    assert client.get("/api/applications").json() == {"items": [expected]}


# Saving details


def test_saving_details_merges_at_the_top_level(client: TestClient) -> None:
    started = start(client, details={"first_name": "Tamsin", "note": "old"})

    saved = client.patch(url(started), json={"details": {"note": "new", "colour": "green"}})

    assert saved.json()["details"] == {"first_name": "Tamsin", "note": "new", "colour": "green"}


def test_a_detail_sent_as_null_is_removed(client: TestClient) -> None:
    started = start(client, details={"first_name": "Tamsin", "note": "old"})

    saved = client.patch(url(started), json={"details": {"note": None}})

    assert saved.json()["details"] == {"first_name": "Tamsin"}
    assert client.get(url(started)).json()["details"] == {"first_name": "Tamsin"}


def test_removing_a_detail_that_is_not_there_is_fine(client: TestClient) -> None:
    started = start(client, details={"first_name": "Tamsin"})

    saved = client.patch(url(started), json={"details": {"note": None}})

    assert saved.status_code == 200
    assert saved.json()["details"] == {"first_name": "Tamsin"}


def test_a_null_detail_is_left_out_when_starting(client: TestClient) -> None:
    started = start(client, details={"first_name": "Tamsin", "note": None})

    assert started["details"] == {"first_name": "Tamsin"}


def test_a_nested_value_is_replaced_whole(client: TestClient) -> None:
    started = start(client, details={"anything": {"a": 1, "b": 2}})

    saved = client.patch(url(started), json={"details": {"anything": {"c": 3}}})

    assert saved.json()["details"] == {"anything": {"c": 3}}


def test_a_null_inside_a_nested_value_is_kept(client: TestClient) -> None:
    started = start(client)

    saved = client.patch(url(started), json={"details": {"anything": {"a": None}}})

    assert saved.json()["details"] == {"anything": {"a": None}}


def test_details_can_hold_any_json(client: TestClient) -> None:
    details = {
        "text": "Zoë O'Brien-Šimić 🙂",
        "control_characters": "tab\there, null\u0000here",
        "empty_text": "",
        "number": 3.5,
        "zero": 0,
        "no": False,
        "list": [1, "two", None, {"three": 3}],
        "empty_list": [],
        "nested": {"deep": {"deeper": {}}},
    }
    started = start(client, details=details)

    assert started["details"] == details
    assert client.get(url(started)).json()["details"] == details


def test_saving_nothing_keeps_everything(client: TestClient) -> None:
    started = start(client, surname="Arkwright", details={"first_name": "Tamsin"})

    saved = client.patch(url(started), json={})

    assert saved.status_code == 200
    assert saved.json()["surname"] == "Arkwright"
    assert saved.json()["details"] == {"first_name": "Tamsin"}


def test_saving_moves_updated_at_and_leaves_created_at(
    client: TestClient, fake_clock: FakeClock
) -> None:
    started = start(client)

    fake_clock.advance(90.5)
    saved = client.patch(url(started), json={"surname": "Arkwright"}).json()

    assert saved["created_at"] == "2026-03-04T09:30:00.000Z"
    assert saved["updated_at"] == "2026-03-04T09:31:30.500Z"


# Saving the surname


def test_the_surname_can_be_set_changed_and_cleared(client: TestClient) -> None:
    started = start(client)

    assert client.patch(url(started), json={"surname": "Arkwright"}).json()["surname"] == (
        "Arkwright"
    )
    assert client.patch(url(started), json={"surname": "Okoro"}).json()["surname"] == "Okoro"
    assert client.patch(url(started), json={"surname": None}).json()["surname"] is None
    assert client.get(url(started)).json()["surname"] is None


def test_leaving_the_surname_out_keeps_it(client: TestClient) -> None:
    started = start(client, surname="Arkwright")

    saved = client.patch(url(started), json={"details": {"first_name": "Tamsin"}})

    assert saved.json()["surname"] == "Arkwright"


def test_changing_the_surname_keeps_the_details(client: TestClient) -> None:
    started = start(client, surname="Arkwright", details={"first_name": "Tamsin"})

    saved = client.patch(url(started), json={"surname": "Okoro"})

    assert saved.json()["details"] == {"first_name": "Tamsin"}


@pytest.mark.parametrize("surname", ["  pass ", "", "Šimić-O'Brien 🙂", "null\u0000inside"])
def test_the_surname_is_stored_exactly_as_sent(client: TestClient, surname: str) -> None:
    started = start(client, surname=surname)

    assert started["surname"] == surname
    assert client.get(url(started)).json()["surname"] == surname


# The list


def test_the_list_starts_empty(client: TestClient) -> None:
    response = client.get("/api/applications")

    assert response.status_code == 200
    assert response.json() == {"items": []}


def test_the_list_is_newest_first(client: TestClient, fake_clock: FakeClock) -> None:
    first = start(client)
    fake_clock.advance(1)
    second = start(client)
    fake_clock.advance(1)
    third = start(client)

    items = client.get("/api/applications").json()["items"]

    assert [item["id"] for item in items] == [third["id"], second["id"], first["id"]]


def test_saving_does_not_move_an_application_up_the_list(
    client: TestClient, fake_clock: FakeClock
) -> None:
    first = start(client)
    fake_clock.advance(1)
    second = start(client)
    fake_clock.advance(1)
    client.patch(url(first), json={"surname": "Arkwright"})

    items = client.get("/api/applications").json()["items"]

    assert [item["id"] for item in items] == [second["id"], first["id"]]


def test_applications_started_at_the_same_moment_list_the_later_one_first(
    client: TestClient, fake_clock: FakeClock
) -> None:
    started = [start(client) for _ in range(5)]

    items = client.get("/api/applications").json()["items"]

    assert [item["id"] for item in items] == [item["id"] for item in reversed(started)]


# Not found


@pytest.mark.parametrize("method", ["GET", "PATCH"])
def test_an_unknown_application_is_not_found(client: TestClient, method: str) -> None:
    response = client.request(
        method, "/api/applications/app_missing", json={} if method == "PATCH" else None
    )

    assert response.status_code == 404
    error = response.json()["error"]
    assert set(error) == {"code", "message"}
    assert error["code"] == "application_not_found"
    assert "app_missing" in error["message"]


# The locked rule


@pytest.mark.parametrize("status", ["in_review", "approved", "declined"])
def test_a_locked_application_cannot_change(client: TestClient, status: str) -> None:
    started = start(client, surname="Arkwright", details={"first_name": "Tamsin"})
    before = take_to(client, started, status)

    response = client.patch(
        url(started), json={"surname": "Okoro", "details": {"first_name": "Desmond"}}
    )

    assert response.status_code == 409
    error = response.json()["error"]
    assert set(error) == {"code", "message"}
    assert error["code"] == "application_locked"
    assert status in error["message"]
    assert client.get(url(started)).json() == before


def test_saving_nothing_to_a_locked_application_is_still_refused(client: TestClient) -> None:
    started = start(client, surname="Arkwright")
    take_to(client, started, "in_review")

    response = client.patch(url(started), json={})

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "application_locked"


@pytest.mark.parametrize("status", ["draft", "more_info_needed"])
def test_an_application_can_change_while_draft_or_more_info_needed(
    client: TestClient, status: str
) -> None:
    started = start(client, surname="Arkwright")
    take_to(client, started, status)

    response = client.patch(
        url(started), json={"surname": "Okoro", "details": {"first_name": "Desmond"}}
    )

    assert response.status_code == 200
    assert response.json()["status"] == status
    assert response.json()["surname"] == "Okoro"
    assert response.json()["details"] == {"first_name": "Desmond"}
