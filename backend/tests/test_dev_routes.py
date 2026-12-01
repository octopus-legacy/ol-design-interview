"""The developer routes: delivering a result on demand, and resetting to the examples."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app import seed
from tests.conftest import (
    FakeClock,
    assert_validation_error,
    check_statuses,
    deliver,
    start,
    submit,
    submitted,
    take_to,
    upload,
    uploaded,
    url,
)

# What the identity, address and screening checks end as for each outcome.
CHECKS = {
    "approved": ["passed", "passed", "passed"],
    "declined": ["passed", "passed", "failed"],
    "more_info_needed": ["passed", "needs_attention", "passed"],
}
OUTCOMES = list(CHECKS)


def read(client: TestClient, application: dict) -> dict:
    return client.get(url(application)).json()


def waiting(client: TestClient, surname: str = "Arkwright") -> dict:
    """An application in review. With this surname no result arrives by itself."""
    return submitted(client, start(client, surname=surname))


# Delivering a result on demand


@pytest.mark.parametrize("outcome", OUTCOMES)
def test_a_result_can_be_delivered_on_demand(
    client: TestClient, fake_clock: FakeClock, outcome: str
) -> None:
    application = waiting(client)

    fake_clock.advance(45)
    response = deliver(client, application, outcome)

    assert response.status_code == 200
    delivered = response.json()
    assert delivered["status"] == outcome
    assert check_statuses(delivered) == CHECKS[outcome]
    assert delivered["decision"]["outcome"] == outcome
    # It is decided at the moment it is delivered.
    assert delivered["decision"]["decided_at"] == "2026-03-04T09:30:45.000Z"
    assert delivered["updated_at"] == "2026-03-04T09:30:45.000Z"
    assert delivered["submitted_at"] == "2026-03-04T09:30:00.000Z"
    assert read(client, application) == delivered
    assert client.get("/api/applications").json() == {"items": [delivered]}


def test_approved_on_demand_has_the_usual_shape(client: TestClient, fake_clock: FakeClock) -> None:
    application = waiting(client)
    fake_clock.advance(1)

    delivered = deliver(client, application, "approved").json()

    assert delivered["decision"] == {
        "outcome": "approved",
        "decided_at": "2026-03-04T09:30:01.000Z",
    }
    assert delivered["account"]["sort_code"] == "00-00-00"


def test_declined_on_demand_has_the_usual_shape(client: TestClient, fake_clock: FakeClock) -> None:
    application = waiting(client)
    fake_clock.advance(1)

    delivered = deliver(client, application, "declined").json()

    assert delivered["decision"] == {
        "outcome": "declined",
        "decided_at": "2026-03-04T09:30:01.000Z",
        "message": delivered["decision"]["message"],
    }
    assert delivered["decision"]["message"]
    assert delivered["account"] is None


def test_more_info_needed_on_demand_has_the_usual_shape(
    client: TestClient, fake_clock: FakeClock
) -> None:
    application = waiting(client)
    fake_clock.advance(1)

    delivered = deliver(client, application, "more_info_needed").json()

    [request] = delivered["decision"]["requests"]
    assert delivered["decision"] == {
        "outcome": "more_info_needed",
        "decided_at": "2026-03-04T09:30:01.000Z",
        "requests": [
            {
                "document_kind": "any_kind",
                "reason_code": "address_not_confirmed",
                "message": request["message"],
            }
        ],
    }
    assert request["message"]
    assert delivered["account"] is None


@pytest.mark.parametrize("outcome", OUTCOMES)
@pytest.mark.parametrize("seconds", [0, 1, 2, 4, 5.999, 3600])
def test_a_result_can_be_delivered_at_any_point_in_the_review(
    client: TestClient, fake_clock: FakeClock, outcome: str, seconds: float
) -> None:
    application = waiting(client)

    fake_clock.advance(seconds)
    delivered = deliver(client, application, outcome).json()

    assert delivered["status"] == outcome
    assert check_statuses(delivered) == CHECKS[outcome]

    fake_clock.advance(3600)
    assert read(client, application) == delivered


@pytest.mark.parametrize(
    ("surname", "outcome"),
    [
        ("pass", "declined"),
        ("pass", "more_info_needed"),
        ("fail", "approved"),
        ("fail", "more_info_needed"),
        ("info", "approved"),
        ("info", "declined"),
        # The same result the surname would have given, only sooner.
        ("pass", "approved"),
    ],
)
def test_a_delivered_result_stays_whatever_the_surname_would_have_given(
    client: TestClient, fake_clock: FakeClock, surname: str, outcome: str
) -> None:
    application = waiting(client, surname=surname)

    # Five seconds in. For info the address check already needs attention.
    fake_clock.advance(5)
    delivered = deliver(client, application, outcome).json()
    assert delivered["status"] == outcome
    assert check_statuses(delivered) == CHECKS[outcome]
    assert delivered["decision"]["decided_at"] == "2026-03-04T09:30:05.000Z"

    # The surname's own result would have been due now. Nothing changes.
    for seconds in (1, 60, 86_400):
        fake_clock.advance(seconds)
        assert read(client, application) == delivered
        assert client.get("/api/applications").json() == {"items": [delivered]}


def test_a_result_the_clock_has_already_delivered_cannot_be_replaced(
    client: TestClient, fake_clock: FakeClock
) -> None:
    application = waiting(client, surname="pass")

    # Nothing reads the application before the result is asked for.
    fake_clock.advance(6)
    response = deliver(client, application, "declined")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "not_in_review"
    assert "approved" in response.json()["error"]["message"]
    assert read(client, application)["status"] == "approved"


@pytest.mark.parametrize("outcome", ["approved", "declined"])
def test_a_result_delivered_on_demand_locks_the_application(
    client: TestClient, outcome: str
) -> None:
    application = start(client, surname="Arkwright")
    document = uploaded(client, application)
    decided = take_to(client, application, outcome)

    responses = [
        client.patch(url(application), json={"surname": "Okoro"}),
        upload(client, application),
        client.delete(f"{url(application)}/documents/{document['id']}"),
        submit(client, application),
    ]

    assert [response.status_code for response in responses] == [409] * 4
    assert {response.json()["error"]["code"] for response in responses} == {"application_locked"}
    assert read(client, application) == decided


# After more_info_needed on demand


def test_more_info_needed_on_demand_can_be_answered(
    client: TestClient, fake_clock: FakeClock
) -> None:
    application = waiting(client)
    fake_clock.advance(20)
    deliver(client, application, "more_info_needed")

    fake_clock.advance(10)
    saved = client.patch(url(application), json={"details": {"first_name": "Tamsin"}})
    assert saved.status_code == 200
    uploaded(client, application, filename="clear.png", kind="another_kind")
    again = submitted(client, application)
    assert again["status"] == "in_review"
    assert check_statuses(again) == ["pending", "pending", "pending"]
    assert again["decision"] is None

    # Approved after the usual delay, though the surname alone would wait for ever.
    fake_clock.advance(5.999)
    assert read(client, application)["status"] == "in_review"
    fake_clock.advance(0.001)
    approved = read(client, application)
    assert approved["status"] == "approved"
    assert approved["decision"] == {"outcome": "approved", "decided_at": "2026-03-04T09:30:36.000Z"}


@pytest.mark.parametrize(
    ("surname", "status"),
    [
        ("Arkwright", "in_review"),
        ("pass", "approved"),
        ("fail", "declined"),
        ("info", "more_info_needed"),
    ],
)
def test_after_more_info_needed_on_demand_the_surname_decides_if_nothing_new_is_uploaded(
    client: TestClient, fake_clock: FakeClock, surname: str, status: str
) -> None:
    application = start(client, surname=surname)
    uploaded(client, application, filename="clear.png")
    fake_clock.advance(1)
    submitted(client, application)
    fake_clock.advance(1)
    deliver(client, application, "more_info_needed")

    fake_clock.advance(1)
    submitted(client, application)

    fake_clock.advance(6)
    assert read(client, application)["status"] == status


def test_a_document_from_before_the_latest_request_does_not_count(
    client: TestClient, fake_clock: FakeClock
) -> None:
    application = waiting(client, surname="info")
    fake_clock.advance(6)
    uploaded(client, application, filename="clear.png")
    submitted(client, application)

    # The next submit was heading for approved. A new request arrives instead.
    fake_clock.advance(1)
    asked = deliver(client, application, "more_info_needed").json()
    assert asked["decision"]["decided_at"] == "2026-03-04T09:30:07.000Z"

    # The accepted document is older than this request, so the surname decides again.
    fake_clock.advance(1)
    submitted(client, application)
    fake_clock.advance(6)
    assert read(client, application)["status"] == "more_info_needed"

    uploaded(client, application, filename="clear.png")
    submitted(client, application)
    fake_clock.advance(6)
    assert read(client, application)["status"] == "approved"


# When a result cannot be delivered


@pytest.mark.parametrize("status", ["draft", "more_info_needed", "approved", "declined"])
def test_a_result_can_only_be_delivered_in_review(client: TestClient, status: str) -> None:
    application = start(client, surname="Arkwright")
    before = take_to(client, application, status)

    for outcome in OUTCOMES:
        response = deliver(client, application, outcome)

        assert response.status_code == 409
        assert set(response.json()) == {"error"}
        error = response.json()["error"]
        assert set(error) == {"code", "message"}
        assert error["code"] == "not_in_review"
        assert status in error["message"]
    assert read(client, application) == before


def test_a_result_cannot_be_delivered_twice(client: TestClient) -> None:
    application = waiting(client)

    assert deliver(client, application, "approved").status_code == 200
    second = deliver(client, application, "declined")

    assert second.status_code == 409
    assert second.json()["error"]["code"] == "not_in_review"
    assert read(client, application)["status"] == "approved"


def test_delivering_to_an_unknown_application_is_not_found(client: TestClient) -> None:
    response = client.post("/api/dev/applications/app_missing/result", json={"outcome": "approved"})

    assert response.status_code == 404
    error = response.json()["error"]
    assert set(error) == {"code", "message"}
    assert error["code"] == "application_not_found"
    assert "app_missing" in error["message"]


@pytest.mark.parametrize(
    ("body", "fields"),
    [
        ({"outcome": "maybe"}, ["outcome"]),
        ({"outcome": "in_review"}, ["outcome"]),
        ({"outcome": "draft"}, ["outcome"]),
        ({"outcome": "Approved"}, ["outcome"]),
        ({"outcome": ""}, ["outcome"]),
        ({"outcome": None}, ["outcome"]),
        ({"outcome": ["approved"]}, ["outcome"]),
        ({}, ["outcome"]),
        ({"result": "approved"}, ["outcome", "result"]),
        ({"outcome": "approved", "decided_at": "2026-03-04T09:30:00.000Z"}, ["decided_at"]),
        (["approved"], ["body"]),
        ("approved", ["body"]),
    ],
)
def test_an_outcome_that_is_not_one_of_the_three_is_not_valid(
    client: TestClient, body: object, fields: list[str]
) -> None:
    application = waiting(client)

    response = client.post(f"/api/dev/applications/{application['id']}/result", json=body)

    assert_validation_error(response, fields)
    assert read(client, application) == application


def test_delivering_needs_a_body(client: TestClient) -> None:
    application = waiting(client)

    response = client.post(f"/api/dev/applications/{application['id']}/result")

    assert_validation_error(response, ["body"])
    assert read(client, application) == application


# Resetting


def change_everything(client: TestClient) -> None:
    """Add an application, decide the one in review and change the draft."""
    items = client.get("/api/applications").json()["items"]
    by_status = {item["status"]: item for item in items}
    extra = start(client, surname="pass")
    submitted(client, extra)
    assert deliver(client, by_status["in_review"], "declined").status_code == 200
    assert client.patch(url(by_status["draft"]), json={"surname": "Changed"}).status_code == 200
    uploaded(client, by_status["draft"], filename="expired.png")
    submitted(client, by_status["more_info_needed"])


def test_reset_puts_the_examples_back(client: TestClient) -> None:
    seeded = client.post("/api/dev/reset")
    assert seeded.status_code == 200
    assert {item["id"] for item in seeded.json()["items"]} == {
        example["id"] for example in seed.APPLICATIONS
    }
    change_everything(client)
    assert client.get("/api/applications").json() != seeded.json()

    response = client.post("/api/dev/reset")

    assert response.status_code == 200
    assert response.json() == seeded.json()
    assert client.get("/api/applications").json() == seeded.json()


def test_reset_gives_one_example_in_each_status(client: TestClient) -> None:
    items = client.post("/api/dev/reset").json()["items"]

    assert sorted(item["status"] for item in items) == [
        "approved",
        "declined",
        "draft",
        "in_review",
        "more_info_needed",
    ]


def test_reset_removes_everything_that_is_not_an_example(client: TestClient) -> None:
    extra = start(client, surname="Arkwright")
    document = uploaded(client, extra)

    client.post("/api/dev/reset")

    assert client.get(url(extra)).status_code == 404
    assert client.delete(f"{url(extra)}/documents/{document['id']}").status_code == 404
    assert len(client.get("/api/applications").json()["items"]) == len(seed.APPLICATIONS)


def test_reset_takes_no_body_and_ignores_one(client: TestClient) -> None:
    assert client.post("/api/dev/reset", json={"keep": ["app_7c1e5a9d03b2"]}).status_code == 200
    assert len(client.get("/api/applications").json()["items"]) == len(seed.APPLICATIONS)


def test_reset_is_a_post(client: TestClient) -> None:
    start(client, surname="Arkwright")

    response = client.get("/api/dev/reset")

    assert response.status_code == 405
    assert response.json()["error"]["code"] == "method_not_allowed"
    assert len(client.get("/api/applications").json()["items"]) == 1


# The interactive docs


def test_the_interactive_docs_describe_the_developer_routes(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()
    result_route = spec["paths"]["/api/dev/applications/{application_id}/result"]["post"]
    reset_route = spec["paths"]["/api/dev/reset"]["post"]
    error = {"$ref": "#/components/schemas/ErrorResponse"}

    sent = result_route["requestBody"]["content"]["application/json"]["schema"]
    assert sent == {"$ref": "#/components/schemas/ResultInput"}
    assert spec["components"]["schemas"]["ResultInput"]["properties"]["outcome"]["enum"] == OUTCOMES
    returned = result_route["responses"]["200"]["content"]["application/json"]["schema"]
    assert returned == {"$ref": "#/components/schemas/Application"}
    for status in ("404", "409", "422"):
        assert result_route["responses"][status]["content"]["application/json"]["schema"] == error

    assert "requestBody" not in reset_route
    listed = reset_route["responses"]["200"]["content"]["application/json"]["schema"]
    assert listed == {"$ref": "#/components/schemas/ApplicationList"}
    for status in ("404", "409", "422"):
        assert status not in reset_route["responses"]
