"""A request that is not valid gets a 422 in the error shape, with a fields list."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from tests.conftest import assert_validation_error

JSON = {"content-type": "application/json"}

INVALID_BODIES = [
    ({"surname": 42}, ["surname"]),
    ({"details": "not an object"}, ["details"]),
    ({"details": ["first_name"]}, ["details"]),
    ({"details": None}, ["details"]),
    ({"first_name": "Tamsin"}, ["first_name"]),
    ({"surname": 42, "details": []}, ["surname", "details"]),
    (["surname"], ["body"]),
    ("surname", ["body"]),
]


@pytest.mark.parametrize(("body", "fields"), INVALID_BODIES)
def test_starting_with_a_body_that_is_not_valid(
    client: TestClient, body: object, fields: list[str]
) -> None:
    response = client.post("/api/applications", json=body)

    assert_validation_error(response, fields)
    assert client.get("/api/applications").json() == {"items": []}


@pytest.mark.parametrize(("body", "fields"), INVALID_BODIES)
def test_saving_with_a_body_that_is_not_valid(
    client: TestClient, body: object, fields: list[str]
) -> None:
    started = client.post("/api/applications", json={"surname": "Arkwright"}).json()

    response = client.patch(f"/api/applications/{started['id']}", json=body)

    assert_validation_error(response, fields)
    assert client.get(f"/api/applications/{started['id']}").json() == started


def test_a_body_that_is_not_json(client: TestClient) -> None:
    response = client.post("/api/applications", content="{surname: Arkwright", headers=JSON)

    assert_validation_error(response, ["body"])


def test_a_body_that_cannot_be_read_at_all_is_a_bad_request(client: TestClient) -> None:
    """Bytes that are not text. The framework stops before there is any field to name."""
    started = client.post("/api/applications").json()
    not_text = b'{"surname": "\xff\xfe"}'

    for response in (
        client.post("/api/applications", content=not_text, headers=JSON),
        client.patch(f"/api/applications/{started['id']}", content=not_text, headers=JSON),
    ):
        assert response.status_code == 400
        body = response.json()
        assert set(body) == {"error"}
        assert set(body["error"]) == {"code", "message"}
        assert body["error"]["code"] == "bad_request"
        assert body["error"]["message"]

    assert client.get("/api/applications").json() == {"items": [started]}


def test_saving_needs_a_body(client: TestClient) -> None:
    started = client.post("/api/applications").json()

    response = client.patch(f"/api/applications/{started['id']}")

    assert_validation_error(response, ["body"])


def test_json_sent_without_the_json_content_type_says_so(client: TestClient) -> None:
    """Easy to do by accident: fetch() sends a string body as text/plain."""
    response = client.post(
        "/api/applications",
        content='{"surname": "Arkwright"}',
        headers={"content-type": "text/plain;charset=UTF-8"},
    )

    assert_validation_error(response, ["body"])
    assert "Content-Type: application/json" in response.json()["error"]["fields"][0]["message"]


def test_json_sent_with_no_content_type_at_all_says_so(client: TestClient) -> None:
    """The docs say JSON needs its header. Older versions of the framework read it without one."""
    response = client.post("/api/applications", content='{"surname": "Arkwright"}')

    assert "content-type" not in response.request.headers
    assert_validation_error(response, ["body"])
    assert "Content-Type: application/json" in response.json()["error"]["fields"][0]["message"]
    assert client.get("/api/applications").json() == {"items": []}


def test_a_type_with_json_in_its_name_that_is_not_read_as_json_says_so_too(
    client: TestClient,
) -> None:
    """Only application/json and types that end in +json are read as JSON."""
    body = '{"surname": "Arkwright"}'

    refused = client.post("/api/applications", content=body, headers={"content-type": "text/json"})
    assert_validation_error(refused, ["body"])
    assert "Content-Type: application/json" in refused.json()["error"]["fields"][0]["message"]

    for content_type in ("application/json; charset=utf-8", "Application/Problem+JSON"):
        accepted = client.post(
            "/api/applications", content=body, headers={"content-type": content_type}
        )
        assert accepted.status_code == 201

    # Read as JSON, so the usual message is the right one.
    not_an_object = client.post(
        "/api/applications", content="[]", headers={"content-type": "application/problem+json"}
    )
    assert_validation_error(not_an_object, ["body"])
    assert "Content-Type" not in not_an_object.json()["error"]["fields"][0]["message"]


def test_anything_accepted_can_be_read_back_alone_and_in_the_list(client: TestClient) -> None:
    """Nesting is fine up to a point. Wherever that point is, a save must not pass it."""
    accepted = 0
    for depth in range(235, 275):
        body = '{"details": {"nested": ' + "[" * depth + "]" * depth + "}}"

        response = client.post("/api/applications", content=body, headers=JSON)

        if response.status_code == 201:
            accepted += 1
            assert client.get(f"/api/applications/{response.json()['id']}").status_code == 200
        else:
            assert_validation_error(response, ["body"])
        listed = client.get("/api/applications")
        assert listed.status_code == 200
        assert len(listed.json()["items"]) == accepted

    assert 0 < accepted < 40


@pytest.mark.parametrize(
    "body",
    [
        '{"details": {"score": NaN}}',
        '{"details": {"score": [1, Infinity]}}',
        '{"details": {"nickname": "half an emoji \\ud83d"}}',
        '{"details": {"half an emoji \\ud83d": "as a key"}}',
        '{"surname": "half an emoji \\ud83d"}',
        '{"details": {"nested": ' + "[" * 300 + "]" * 300 + "}}",
        '{"details": {"nested": ' + "[" * 3000 + "]" * 3000 + "}}",
    ],
    ids=["nan", "infinity", "half_emoji", "half_emoji_key", "half_emoji_surname", "deep", "deeper"],
)
def test_a_value_that_cannot_be_sent_back_as_json_is_refused(client: TestClient, body: str) -> None:
    """Saving one of these would break every later read of the application."""
    started = client.post("/api/applications").json()

    for response in (
        client.post("/api/applications", content=body, headers=JSON),
        client.patch(f"/api/applications/{started['id']}", content=body, headers=JSON),
    ):
        assert_validation_error(response, ["body"])

    assert client.get("/api/applications").json() == {"items": [started]}
