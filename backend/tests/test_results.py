"""Results: how the surname decides, when the checks settle and what a decision holds.

Nothing runs in the background. Each test moves the clock and reads again.
"""

from __future__ import annotations

import re
from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from app.main import create_app
from tests.conftest import (
    FakeClock,
    check_statuses,
    start,
    submit,
    submitted,
    upload,
    uploaded,
    url,
)

# What each surname gives. The identity check passes at one third of the delay.
# The address check settles at two thirds. The screening check settles at the full
# delay, and the status changes with it.
PATHS = {
    "pass": {"address": "passed", "screening": "passed", "status": "approved"},
    "fail": {"address": "passed", "screening": "failed", "status": "declined"},
    "info": {"address": "needs_attention", "screening": "passed", "status": "more_info_needed"},
    # Any other surname. Screening never settles, so no result arrives by itself.
    "Arkwright": {"address": "passed", "screening": "pending", "status": "in_review"},
}

PENDING = ["pending", "pending", "pending"]
ADDRESS_REQUEST = {"document_kind": "any_kind", "reason_code": "address_not_confirmed"}


def read(client: TestClient, application: dict) -> dict:
    return client.get(url(application)).json()


def result_of(application: dict) -> dict:
    """Everything a result changes, leaving out what differs between two applications."""
    return {
        key: application[key]
        for key in ("status", "checks", "decision", "updated_at", "submitted_at")
    }


# The surname decides


@pytest.mark.parametrize("surname", PATHS)
def test_the_surname_decides_what_happens_and_when(
    client: TestClient, fake_clock: FakeClock, surname: str
) -> None:
    path = PATHS[surname]
    application = submitted(client, start(client, surname=surname))
    assert check_statuses(application) == PENDING

    # Seconds after the submit, with the default delay of six seconds.
    timeline = [
        (1.999, PENDING, "in_review"),
        (2, ["passed", "pending", "pending"], "in_review"),
        (3.999, ["passed", "pending", "pending"], "in_review"),
        (4, ["passed", path["address"], "pending"], "in_review"),
        (5.999, ["passed", path["address"], "pending"], "in_review"),
        (6, ["passed", path["address"], path["screening"]], path["status"]),
    ]
    for seconds, checks, status in timeline:
        fake_clock.move_to(seconds)
        now = read(client, application)
        assert (seconds, check_statuses(now), now["status"]) == (seconds, checks, status)
        if status == "in_review":
            assert now == {**application, "checks": now["checks"]}


def test_pass_is_approved_with_a_decision_and_an_account(
    client: TestClient, fake_clock: FakeClock
) -> None:
    application = submitted(client, start(client, surname="pass"))

    fake_clock.advance(6)
    approved = read(client, application)

    assert approved == {
        **application,
        "status": "approved",
        "checks": [
            {"name": "identity", "status": "passed"},
            {"name": "address", "status": "passed"},
            {"name": "screening", "status": "passed"},
        ],
        "decision": {"outcome": "approved", "decided_at": "2026-03-04T09:30:06.000Z"},
        "account": approved["account"],
        "updated_at": "2026-03-04T09:30:06.000Z",
    }
    assert approved["account"] is not None


def test_fail_is_declined_with_a_message(client: TestClient, fake_clock: FakeClock) -> None:
    application = submitted(client, start(client, surname="fail"))

    fake_clock.advance(6)
    declined = read(client, application)

    assert declined == {
        **application,
        "status": "declined",
        "checks": [
            {"name": "identity", "status": "passed"},
            {"name": "address", "status": "passed"},
            {"name": "screening", "status": "failed"},
        ],
        "decision": {
            "outcome": "declined",
            "decided_at": "2026-03-04T09:30:06.000Z",
            "message": declined["decision"]["message"],
        },
        "account": None,
        "updated_at": "2026-03-04T09:30:06.000Z",
    }
    assert declined["decision"]["message"]


def test_info_asks_for_one_more_document(client: TestClient, fake_clock: FakeClock) -> None:
    application = submitted(client, start(client, surname="info"))

    fake_clock.advance(6)
    asked = read(client, application)

    [request] = asked["decision"]["requests"]
    assert asked == {
        **application,
        "status": "more_info_needed",
        "checks": [
            {"name": "identity", "status": "passed"},
            {"name": "address", "status": "needs_attention"},
            {"name": "screening", "status": "passed"},
        ],
        "decision": {
            "outcome": "more_info_needed",
            "decided_at": "2026-03-04T09:30:06.000Z",
            "requests": [{**ADDRESS_REQUEST, "message": request["message"]}],
        },
        "account": None,
        "updated_at": "2026-03-04T09:30:06.000Z",
    }
    assert request["message"]


def test_any_other_surname_waits_for_ever(client: TestClient, fake_clock: FakeClock) -> None:
    application = submitted(client, start(client, surname="Arkwright"))

    fake_clock.advance(6)
    waiting = read(client, application)
    assert waiting == {
        **application,
        "checks": [
            {"name": "identity", "status": "passed"},
            {"name": "address", "status": "passed"},
            {"name": "screening", "status": "pending"},
        ],
    }

    for seconds in (0.001, 60, 86_400, 365 * 86_400):
        fake_clock.advance(seconds)
        assert read(client, application) == waiting
        assert client.get("/api/applications").json() == {"items": [waiting]}


@pytest.mark.parametrize(
    ("surname", "status"),
    [
        ("PASS", "approved"),
        ("Pass", "approved"),
        ("  pass ", "approved"),
        ("\tpAsS\n", "approved"),
        ("FAIL", "declined"),
        (" Fail", "declined"),
        ("INFO", "more_info_needed"),
        ("info   ", "more_info_needed"),
    ],
)
def test_the_surname_is_matched_whatever_its_capitals_and_the_spaces_around_it(
    client: TestClient, fake_clock: FakeClock, surname: str, status: str
) -> None:
    application = submitted(client, start(client, surname=surname))

    fake_clock.advance(6)
    now = read(client, application)

    assert now["status"] == status
    # It is matched in that form, and stored as it was sent.
    assert now["surname"] == surname


@pytest.mark.parametrize(
    "surname",
    ["passed", "pass word", "p a s s", "Passmore", "failure", "information", "pass-fail", "0"],
)
def test_a_surname_that_only_looks_like_one_of_the_three_waits(
    client: TestClient, fake_clock: FakeClock, surname: str
) -> None:
    application = submitted(client, start(client, surname=surname))

    fake_clock.advance(600)
    now = read(client, application)

    assert now["status"] == "in_review"
    assert check_statuses(now) == ["passed", "passed", "pending"]
    assert now["decision"] is None


# Reading does not change a result


@pytest.mark.parametrize("surname", ["pass", "fail", "info"])
def test_a_result_is_the_same_however_often_it_is_read(
    client: TestClient, fake_clock: FakeClock, surname: str
) -> None:
    application = submitted(client, start(client, surname=surname))

    fake_clock.advance(6)
    first = read(client, application)
    assert first["decision"]["decided_at"] == "2026-03-04T09:30:06.000Z"

    for seconds in (0, 0.001, 1, 60, 86_400):
        fake_clock.advance(seconds)
        assert read(client, application) == first
        assert client.get("/api/applications").json() == {"items": [first]}


@pytest.mark.parametrize("surname", ["pass", "fail", "info"])
def test_decided_at_is_when_the_result_was_due_not_when_it_was_first_read(
    client: TestClient, fake_clock: FakeClock, surname: str
) -> None:
    application = submitted(client, start(client, surname=surname))

    fake_clock.advance(3600)
    late = read(client, application)

    assert late["status"] == PATHS[surname]["status"]
    assert late["submitted_at"] == "2026-03-04T09:30:00.000Z"
    assert late["decision"]["decided_at"] == "2026-03-04T09:30:06.000Z"
    assert late["updated_at"] == "2026-03-04T09:30:06.000Z"


@pytest.mark.parametrize("surname", PATHS)
def test_reading_along_the_way_changes_nothing(
    client: TestClient, fake_clock: FakeClock, surname: str
) -> None:
    watched = submitted(client, start(client, surname=surname))
    left_alone = submitted(client, start(client, surname=surname))

    for seconds in (1, 2, 3, 4, 5, 6, 7):
        fake_clock.move_to(seconds)
        read(client, watched)
        client.get("/api/applications")
    # The other one is read for the first time now.
    fake_clock.move_to(8)

    assert result_of(read(client, watched)) == result_of(read(client, left_alone))


# Where results arrive: the single read, the list and any write


def test_results_arrive_through_the_list_as_well(client: TestClient, fake_clock: FakeClock) -> None:
    for surname in PATHS:
        submitted(client, start(client, surname=surname))

    fake_clock.advance(4)
    items = client.get("/api/applications").json()["items"]
    assert {item["surname"]: check_statuses(item) for item in items} == {
        surname: ["passed", path["address"], "pending"] for surname, path in PATHS.items()
    }

    # Nothing has been read alone yet. The list is the first to see each result.
    fake_clock.advance(2)
    items = client.get("/api/applications").json()["items"]
    assert {item["surname"]: item["status"] for item in items} == {
        surname: path["status"] for surname, path in PATHS.items()
    }
    assert {item["surname"]: check_statuses(item) for item in items} == {
        surname: ["passed", path["address"], path["screening"]] for surname, path in PATHS.items()
    }
    for item in items:
        assert read(client, item) == item


def save(client: TestClient, application: dict, document: dict) -> Response:
    return client.patch(url(application), json={"details": {"first_name": "Tamsin"}})


def add(client: TestClient, application: dict, document: dict) -> Response:
    return upload(client, application)


def remove(client: TestClient, application: dict, document: dict) -> Response:
    return client.delete(f"{url(application)}/documents/{document['id']}")


def send(client: TestClient, application: dict, document: dict) -> Response:
    return submit(client, application)


WRITES = [save, add, remove, send]


@pytest.mark.parametrize("write", WRITES)
@pytest.mark.parametrize("surname", ["pass", "fail"])
def test_a_result_that_is_due_arrives_before_a_write_is_looked_at(
    client: TestClient, fake_clock: FakeClock, surname: str, write: Callable[..., Response]
) -> None:
    application = start(client, surname=surname)
    document = uploaded(client, application)
    submitted(client, application)

    # Six seconds pass and nothing reads the application before the write.
    fake_clock.advance(6)
    response = write(client, application, document)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "application_locked"
    assert PATHS[surname]["status"] in response.json()["error"]["message"]
    assert read(client, application)["decision"]["decided_at"] == "2026-03-04T09:30:06.000Z"


@pytest.mark.parametrize("write", WRITES)
def test_a_request_for_more_that_is_due_lets_the_next_write_through(
    client: TestClient, fake_clock: FakeClock, write: Callable[..., Response]
) -> None:
    application = start(client, surname="info")
    document = uploaded(client, application)
    submitted(client, application)

    fake_clock.advance(5.999)
    assert write(client, application, document).status_code == 409

    fake_clock.advance(0.001)
    assert write(client, application, document).status_code in (200, 201, 202, 204)


# Declined and approved are final


@pytest.mark.parametrize("write", WRITES)
@pytest.mark.parametrize("surname", ["pass", "fail"])
def test_an_approved_or_declined_application_is_locked_for_every_write(
    client: TestClient, fake_clock: FakeClock, surname: str, write: Callable[..., Response]
) -> None:
    application = start(client, surname=surname)
    document = uploaded(client, application)
    submitted(client, application)
    fake_clock.advance(6)
    decided = read(client, application)
    assert decided["status"] == PATHS[surname]["status"]

    fake_clock.advance(3600)
    response = write(client, application, document)

    assert response.status_code == 409
    error = response.json()["error"]
    assert set(error) == {"code", "message"}
    assert error["code"] == "application_locked"
    assert decided["status"] in error["message"]
    assert read(client, application) == decided


@pytest.mark.parametrize("write", WRITES)
def test_an_application_in_review_is_locked_for_every_write(
    client: TestClient, fake_clock: FakeClock, write: Callable[..., Response]
) -> None:
    application = start(client, surname="Arkwright")
    document = uploaded(client, application)
    submitted(client, application)
    fake_clock.advance(3600)
    waiting = read(client, application)

    response = write(client, application, document)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "application_locked"
    assert "in_review" in response.json()["error"]["message"]
    assert read(client, application) == waiting


# The account


def test_the_account_is_plainly_invented(client: TestClient, fake_clock: FakeClock) -> None:
    application = submitted(client, start(client, surname="pass"))

    fake_clock.advance(6)
    account = read(client, application)["account"]

    assert set(account) == {"account_name", "sort_code", "account_number"}
    assert account["account_name"] == "Example Current Account"
    # No real bank uses this sort code.
    assert account["sort_code"] == "00-00-00"
    assert re.fullmatch(r"\d{8}", account["account_number"])


def test_the_account_is_the_same_on_every_read(client: TestClient, fake_clock: FakeClock) -> None:
    application = submitted(client, start(client, surname="pass"))

    fake_clock.advance(6)
    account = read(client, application)["account"]

    fake_clock.advance(86_400)
    assert read(client, application)["account"] == account
    assert client.get("/api/applications").json()["items"][0]["account"] == account
    # A restart changes nothing either. The number comes from the id.
    assert TestClient(create_app()).get(url(application)).json()["account"] == account


def test_each_application_gets_its_own_account_number(
    client: TestClient, fake_clock: FakeClock
) -> None:
    applications = [submitted(client, start(client, surname="pass")) for _ in range(5)]

    fake_clock.advance(6)
    numbers = {
        read(client, application)["account"]["account_number"] for application in applications
    }

    assert len(numbers) == 5


@pytest.mark.parametrize("surname", ["fail", "info", "Arkwright"])
def test_there_is_no_account_unless_the_application_is_approved(
    client: TestClient, fake_clock: FakeClock, surname: str
) -> None:
    started = start(client, surname=surname)
    assert started["account"] is None
    application = submitted(client, started)
    assert application["account"] is None

    for seconds in (2, 4, 6, 600):
        fake_clock.move_to(seconds)
        assert read(client, application)["account"] is None


# RESULT_DELAY_SECONDS


@pytest.mark.parametrize(
    ("setting", "third", "decided_at"),
    [
        ("3", 1, "2026-03-04T09:30:03.000Z"),
        ("30", 10, "2026-03-04T09:30:30.000Z"),
        ("0.3", 0.1, "2026-03-04T09:30:00.300Z"),
        # Set but empty means the default of six seconds.
        ("", 2, "2026-03-04T09:30:06.000Z"),
    ],
)
def test_the_delay_is_set_by_result_delay_seconds(
    client: TestClient,
    fake_clock: FakeClock,
    monkeypatch: pytest.MonkeyPatch,
    setting: str,
    third: float,
    decided_at: str,
) -> None:
    monkeypatch.setenv("RESULT_DELAY_SECONDS", setting)
    application = submitted(client, start(client, surname="info"))

    timeline = [
        (third - 0.001, PENDING, "in_review"),
        (third, ["passed", "pending", "pending"], "in_review"),
        (2 * third - 0.001, ["passed", "pending", "pending"], "in_review"),
        (2 * third, ["passed", "needs_attention", "pending"], "in_review"),
        (3 * third - 0.001, ["passed", "needs_attention", "pending"], "in_review"),
        (3 * third, ["passed", "needs_attention", "passed"], "more_info_needed"),
    ]
    for seconds, checks, status in timeline:
        fake_clock.move_to(seconds)
        now = read(client, application)
        assert (seconds, check_statuses(now), now["status"]) == (seconds, checks, status)
    assert now["decision"]["decided_at"] == decided_at


def test_a_delay_that_does_not_divide_by_three(
    client: TestClient, fake_clock: FakeClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RESULT_DELAY_SECONDS", "10")
    application = submitted(client, start(client, surname="pass"))

    timeline = [
        (3.333, PENDING, "in_review"),
        (3.334, ["passed", "pending", "pending"], "in_review"),
        (6.666, ["passed", "pending", "pending"], "in_review"),
        (6.667, ["passed", "passed", "pending"], "in_review"),
        (9.999, ["passed", "passed", "pending"], "in_review"),
        (10, ["passed", "passed", "passed"], "approved"),
    ]
    for seconds, checks, status in timeline:
        fake_clock.move_to(seconds)
        now = read(client, application)
        assert (seconds, check_statuses(now), now["status"]) == (seconds, checks, status)
    assert now["decision"]["decided_at"] == "2026-03-04T09:30:10.000Z"


def test_a_delay_of_zero_gives_the_result_straight_away(
    client: TestClient, fake_clock: FakeClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RESULT_DELAY_SECONDS", "0")

    declined = submitted(client, start(client, surname="fail"))
    assert declined["status"] == "declined"
    assert check_statuses(declined) == ["passed", "passed", "failed"]
    assert declined["decision"]["decided_at"] == declined["submitted_at"]
    assert declined["submitted_at"] == "2026-03-04T09:30:00.000Z"

    waiting = submitted(client, start(client, surname="Arkwright"))
    assert waiting["status"] == "in_review"
    assert check_statuses(waiting) == ["passed", "passed", "pending"]


def test_the_delay_is_read_when_the_submit_is_made(
    client: TestClient, fake_clock: FakeClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RESULT_DELAY_SECONDS", "30")
    slow = submitted(client, start(client, surname="pass"))

    # A change afterwards is used for the next submit, and leaves the first alone.
    monkeypatch.setenv("RESULT_DELAY_SECONDS", "3")
    quick = submitted(client, start(client, surname="pass"))

    fake_clock.advance(3)
    assert read(client, slow)["status"] == "in_review"
    assert check_statuses(read(client, slow)) == PENDING
    assert read(client, quick)["status"] == "approved"

    fake_clock.advance(27)
    assert read(client, slow)["decision"]["decided_at"] == "2026-03-04T09:30:30.000Z"
    assert read(client, quick)["decision"]["decided_at"] == "2026-03-04T09:30:03.000Z"


def test_the_two_delays_are_set_apart(
    client: TestClient, fake_clock: FakeClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RESULT_DELAY_SECONDS", "3")
    monkeypatch.setenv("DOCUMENT_DELAY_SECONDS", "60")
    application = start(client, surname="pass")
    uploaded(client, application)
    submitted(client, application)

    fake_clock.advance(3)
    approved = read(client, application)

    assert approved["status"] == "approved"
    assert [document["status"] for document in approved["documents"]] == ["processing"]


@pytest.mark.parametrize("setting", ["soon", "-1", "nan", "inf", "6 seconds"])
def test_a_delay_that_is_not_a_number_of_seconds_stops_the_submit(
    monkeypatch: pytest.MonkeyPatch, setting: str
) -> None:
    monkeypatch.setenv("RESULT_DELAY_SECONDS", setting)
    client = TestClient(create_app(), raise_server_exceptions=False)
    started = start(client, surname="pass")

    response = submit(client, started)

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert read(client, started) == started

    # The terminal says which setting is wrong.
    with pytest.raises(RuntimeError, match="RESULT_DELAY_SECONDS"):
        submit(TestClient(create_app()), started)


# Submitting again after a request for more


def asked_for_more(client: TestClient, fake_clock: FakeClock, surname: str = "info") -> dict:
    """Submit with the surname info and wait six seconds for the request."""
    application = start(client, surname=surname)
    submitted(client, application)
    fake_clock.advance(6)
    asked = read(client, application)
    assert asked["status"] == "more_info_needed"
    return asked


def test_a_new_document_that_is_accepted_gets_the_next_submit_approved(
    client: TestClient, fake_clock: FakeClock
) -> None:
    asked = asked_for_more(client, fake_clock)

    fake_clock.advance(10)
    uploaded(client, asked, filename="clear.png", kind="another_kind")
    fake_clock.advance(5)
    again = submitted(client, asked)

    # In review again, 21 seconds after the first submit.
    assert again["status"] == "in_review"
    assert again["submitted_at"] == again["updated_at"] == "2026-03-04T09:30:21.000Z"
    assert check_statuses(again) == PENDING
    assert again["decision"] is None
    assert again["account"] is None

    fake_clock.advance(4)
    assert check_statuses(read(client, asked)) == ["passed", "passed", "pending"]
    fake_clock.advance(1.999)
    assert read(client, asked)["status"] == "in_review"

    fake_clock.advance(0.001)
    approved = read(client, asked)
    assert approved["status"] == "approved"
    # Whatever the surname. It is still info.
    assert approved["surname"] == "info"
    assert check_statuses(approved) == ["passed", "passed", "passed"]
    assert approved["decision"] == {"outcome": "approved", "decided_at": "2026-03-04T09:30:27.000Z"}
    assert approved["account"]["sort_code"] == "00-00-00"


def test_the_new_document_can_still_be_processing_at_the_submit(
    client: TestClient, fake_clock: FakeClock
) -> None:
    asked = asked_for_more(client, fake_clock)

    uploaded(client, asked, filename="clear.png")
    again = submitted(client, asked)
    assert [document["status"] for document in again["documents"]] == ["processing"]

    fake_clock.advance(6)
    approved = read(client, asked)
    assert approved["status"] == "approved"
    assert approved["decision"]["decided_at"] == "2026-03-04T09:30:12.000Z"


def test_the_new_document_can_be_of_any_kind(client: TestClient, fake_clock: FakeClock) -> None:
    asked = asked_for_more(client, fake_clock)

    uploaded(client, asked, filename="scan.jpg", content_type="image/jpeg", kind="another_kind")
    submitted(client, asked)

    fake_clock.advance(6)
    assert read(client, asked)["status"] == "approved"


def test_submitting_again_with_no_new_document_asks_again(
    client: TestClient, fake_clock: FakeClock
) -> None:
    asked = asked_for_more(client, fake_clock)

    again = submitted(client, asked)
    assert again["status"] == "in_review"
    assert check_statuses(again) == PENDING
    assert again["decision"] is None

    fake_clock.advance(4)
    assert check_statuses(read(client, asked)) == ["passed", "needs_attention", "pending"]

    fake_clock.advance(2)
    asked_again = read(client, asked)
    assert asked_again["status"] == "more_info_needed"
    assert check_statuses(asked_again) == ["passed", "needs_attention", "passed"]
    # A new request, made twelve seconds after the first submit.
    assert asked_again["decision"] == {
        **asked["decision"],
        "decided_at": "2026-03-04T09:30:12.000Z",
    }


@pytest.mark.parametrize("filename", ["blurry.png", "expired.png", "Expired-Scan.PDF"])
def test_a_new_document_that_is_rejected_asks_again(
    client: TestClient, fake_clock: FakeClock, filename: str
) -> None:
    asked = asked_for_more(client, fake_clock)

    uploaded(client, asked, filename=filename, kind="another_kind")
    fake_clock.advance(4)
    assert read(client, asked)["documents"][0]["status"] == "rejected"
    submitted(client, asked)

    fake_clock.advance(6)
    asked_again = read(client, asked)
    assert asked_again["status"] == "more_info_needed"
    assert asked_again["decision"]["decided_at"] == "2026-03-04T09:30:16.000Z"


def test_a_rejected_document_does_not_cancel_out_an_accepted_one(
    client: TestClient, fake_clock: FakeClock
) -> None:
    asked = asked_for_more(client, fake_clock)

    uploaded(client, asked, filename="blurry.png")
    uploaded(client, asked, filename="clear.png")
    uploaded(client, asked, filename="expired.png")
    submitted(client, asked)

    fake_clock.advance(6)
    assert read(client, asked)["status"] == "approved"


def test_a_document_from_before_the_request_does_not_count(
    client: TestClient, fake_clock: FakeClock
) -> None:
    application = start(client, surname="info")
    uploaded(client, application, filename="clear.png")
    fake_clock.advance(1)
    submitted(client, application)
    fake_clock.advance(6)
    assert read(client, application)["status"] == "more_info_needed"

    fake_clock.advance(1)
    submitted(client, application)

    fake_clock.advance(6)
    asked_again = read(client, application)
    assert asked_again["status"] == "more_info_needed"
    assert [document["status"] for document in asked_again["documents"]] == ["accepted"]


def test_a_new_document_that_was_removed_again_does_not_count(
    client: TestClient, fake_clock: FakeClock
) -> None:
    asked = asked_for_more(client, fake_clock)

    document = uploaded(client, asked, filename="clear.png")
    assert client.delete(f"{url(asked)}/documents/{document['id']}").status_code == 204
    submitted(client, asked)

    fake_clock.advance(6)
    assert read(client, asked)["status"] == "more_info_needed"


def test_asking_twice_then_answering(client: TestClient, fake_clock: FakeClock) -> None:
    asked = asked_for_more(client, fake_clock)

    submitted(client, asked)
    fake_clock.advance(6)
    assert read(client, asked)["status"] == "more_info_needed"

    uploaded(client, asked, filename="clear.png")
    submitted(client, asked)
    fake_clock.advance(6)

    approved = read(client, asked)
    assert approved["status"] == "approved"
    assert approved["decision"]["decided_at"] == "2026-03-04T09:30:18.000Z"


@pytest.mark.parametrize(
    ("surname", "status", "checks"),
    [
        ("pass", "approved", ["passed", "passed", "passed"]),
        ("fail", "declined", ["passed", "passed", "failed"]),
        (" INFO ", "more_info_needed", ["passed", "needs_attention", "passed"]),
        ("Arkwright", "in_review", ["passed", "passed", "pending"]),
    ],
)
def test_with_no_new_document_a_changed_surname_decides_again(
    client: TestClient, fake_clock: FakeClock, surname: str, status: str, checks: list[str]
) -> None:
    asked = asked_for_more(client, fake_clock)

    assert client.patch(url(asked), json={"surname": surname}).status_code == 200
    submitted(client, asked)

    fake_clock.advance(6)
    now = read(client, asked)
    assert now["status"] == status
    assert check_statuses(now) == checks

    fake_clock.advance(3600)
    assert read(client, asked) == now


@pytest.mark.parametrize("surname", ["fail", "Arkwright", "info"])
def test_with_a_new_accepted_document_the_surname_makes_no_difference(
    client: TestClient, fake_clock: FakeClock, surname: str
) -> None:
    asked = asked_for_more(client, fake_clock)

    client.patch(url(asked), json={"surname": surname})
    uploaded(client, asked, filename="clear.png")
    submitted(client, asked)

    fake_clock.advance(4)
    assert check_statuses(read(client, asked)) == ["passed", "passed", "pending"]
    fake_clock.advance(2)
    assert read(client, asked)["status"] == "approved"


def test_a_surname_cleared_after_the_request_has_to_be_given_again(
    client: TestClient, fake_clock: FakeClock
) -> None:
    asked = asked_for_more(client, fake_clock)
    cleared = client.patch(url(asked), json={"surname": None}).json()
    assert cleared["status"] == "more_info_needed"

    response = submit(client, asked)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "surname_required"
    # Nothing moved. The request is still there to be answered.
    assert read(client, asked) == cleared
    assert cleared["decision"] == asked["decision"]


def test_details_and_documents_can_change_after_the_request(
    client: TestClient, fake_clock: FakeClock
) -> None:
    asked = asked_for_more(client, fake_clock)

    fake_clock.advance(30)
    saved = client.patch(url(asked), json={"details": {"first_name": "Tamsin"}})
    assert saved.status_code == 200
    document = uploaded(client, asked, filename="blurry.png")
    assert client.delete(f"{url(asked)}/documents/{document['id']}").status_code == 204

    changed = read(client, asked)
    assert changed == {
        **asked,
        "details": {"first_name": "Tamsin"},
        "updated_at": "2026-03-04T09:30:36.000Z",
    }


def test_the_delay_is_read_again_at_the_next_submit(
    client: TestClient, fake_clock: FakeClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked = asked_for_more(client, fake_clock)

    monkeypatch.setenv("RESULT_DELAY_SECONDS", "60")
    submitted(client, asked)

    fake_clock.advance(59.999)
    assert read(client, asked)["status"] == "in_review"
    fake_clock.advance(0.001)
    assert read(client, asked)["decision"]["decided_at"] == "2026-03-04T09:31:06.000Z"


# The interactive docs


def test_the_interactive_docs_show_the_shapes_of_a_result(client: TestClient) -> None:
    schemas = client.get("/openapi.json").json()["components"]["schemas"]

    def ref(name: str) -> dict:
        return {"$ref": f"#/components/schemas/{name}"}

    def fields(name: str) -> set[str]:
        # Every field is always sent, so every field is required.
        assert set(schemas[name]["required"]) == set(schemas[name]["properties"])
        return set(schemas[name]["properties"])

    assert fields("Check") == {"name", "status"}
    assert schemas["Check"]["properties"]["name"]["enum"] == ["identity", "address", "screening"]
    assert schemas["Check"]["properties"]["status"]["enum"] == [
        "pending",
        "passed",
        "failed",
        "needs_attention",
    ]

    assert fields("Account") == {"account_name", "sort_code", "account_number"}

    # A decision is one of three shapes, told apart by its outcome.
    assert schemas["Decision"]["oneOf"] == [
        ref("ApprovedDecision"),
        ref("DeclinedDecision"),
        ref("MoreInfoNeededDecision"),
    ]
    assert schemas["Decision"]["discriminator"]["propertyName"] == "outcome"
    assert fields("ApprovedDecision") == {"outcome", "decided_at"}
    assert fields("DeclinedDecision") == {"outcome", "decided_at", "message"}
    assert fields("MoreInfoNeededDecision") == {"outcome", "decided_at", "requests"}
    assert schemas["MoreInfoNeededDecision"]["properties"]["requests"]["items"] == ref(
        "DocumentRequest"
    )
    assert fields("DocumentRequest") == {"document_kind", "reason_code", "message"}

    application = schemas["Application"]["properties"]
    assert fields("Application") == {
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
    assert application["checks"]["items"] == ref("Check")
    assert application["decision"]["anyOf"] == [ref("Decision"), {"type": "null"}]
    assert application["account"]["anyOf"] == [ref("Account"), {"type": "null"}]


def test_the_interactive_docs_describe_the_submit(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]
    submit_route = paths["/api/applications/{application_id}/submit"]["post"]

    assert "requestBody" not in submit_route
    returned = submit_route["responses"]["202"]["content"]["application/json"]["schema"]
    assert returned == {"$ref": "#/components/schemas/Application"}
    assert "200" not in submit_route["responses"]
    for status in ("404", "409", "422"):
        schema = submit_route["responses"][status]["content"]["application/json"]["schema"]
        assert schema == {"$ref": "#/components/schemas/ErrorResponse"}
