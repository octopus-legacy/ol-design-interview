"""Which pages may change data: only pages on this machine.

A browser lets a page on any site send a form to the API. CORS does not stop
the request. It only stops that page reading the answer. So a request that can
change data is refused when the browser says it came from a page somewhere else.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from tests.conftest import FakeClock, start, submitted, uploaded, url

# A page on another site, and a page that the app's dev server would serve.
ELSEWHERE = "https://example.com"
LOCAL = "http://localhost:5173"


@dataclass
class Started:
    """Something for every route to change."""

    draft: dict
    document: dict
    in_review: dict


@pytest.fixture
def started(client: TestClient, fake_clock: FakeClock) -> Started:
    """A draft with a document, and an application in review. The clock stands still."""
    draft = start(client, surname="Arkwright")
    document = uploaded(client, draft)
    in_review = submitted(client, start(client, surname="Okoro"))
    return Started(draft=draft, document=document, in_review=in_review)


def everything(client: TestClient) -> dict:
    """All the data there is, read with no Origin header."""
    return client.get("/api/applications").json()


def refused(response: Response) -> bool:
    """Whether the answer is the 403 for a page that may not change data."""
    return response.status_code == 403 and response.json()["error"]["code"] == "origin_not_allowed"


# Every route that changes data, each with a request that is valid. The headers
# say where the request came from.


def start_one(client: TestClient, started: Started, headers: dict[str, str]) -> Response:
    return client.post("/api/applications", json={"surname": "Marlowe"}, headers=headers)


def save(client: TestClient, started: Started, headers: dict[str, str]) -> Response:
    return client.patch(url(started.draft), json={"surname": "Changed"}, headers=headers)


def add_a_document(client: TestClient, started: Started, headers: dict[str, str]) -> Response:
    return client.post(
        f"{url(started.draft)}/documents",
        files={"file": ("clear.png", b"not a real document", "image/png")},
        data={"kind": "any_kind"},
        headers=headers,
    )


def remove_a_document(client: TestClient, started: Started, headers: dict[str, str]) -> Response:
    return client.delete(
        f"{url(started.draft)}/documents/{started.document['id']}", headers=headers
    )


def send(client: TestClient, started: Started, headers: dict[str, str]) -> Response:
    return client.post(f"{url(started.draft)}/submit", headers=headers)


def deliver_a_result(client: TestClient, started: Started, headers: dict[str, str]) -> Response:
    return client.post(
        f"/api/dev/applications/{started.in_review['id']}/result",
        json={"outcome": "approved"},
        headers=headers,
    )


def reset(client: TestClient, started: Started, headers: dict[str, str]) -> Response:
    return client.post("/api/dev/reset", headers=headers)


Change = Callable[[TestClient, Started, dict[str, str]], Response]
CHANGES: list[Change] = [
    start_one,
    save,
    add_a_document,
    remove_a_document,
    send,
    deliver_a_result,
    reset,
]


# From a page on another site


# A sandboxed frame and a page opened from a file both send the origin "null".
@pytest.mark.parametrize("origin", [ELSEWHERE, "null"])
@pytest.mark.parametrize("change", CHANGES)
def test_a_change_from_a_page_on_another_site_is_refused_and_changes_nothing(
    client: TestClient, started: Started, change: Change, origin: str
) -> None:
    before = everything(client)

    response = change(client, started, {"Origin": origin})

    assert response.status_code == 403
    assert set(response.json()) == {"error"}
    error = response.json()["error"]
    assert set(error) == {"code", "message"}
    assert error["code"] == "origin_not_allowed"
    assert origin in error["message"]
    # The page that sent it is not allowed to read the answer either.
    assert "access-control-allow-origin" not in response.headers
    assert everything(client) == before


# A plain HTML form is what a page on another site can make a browser send
# without asking the API first. A form is sent as one of three types, and none
# of them is JSON.
URL_ENCODED = "application/x-www-form-urlencoded"


def form_to_reset(client: TestClient, started: Started) -> Response:
    return client.post(
        "/api/dev/reset", content=b"", headers={"Content-Type": URL_ENCODED, "Origin": ELSEWHERE}
    )


def form_to_the_result_route(client: TestClient, started: Started) -> Response:
    """A form sent as text/plain can be made to read as JSON. The = is the form's own."""
    return client.post(
        f"/api/dev/applications/{started.in_review['id']}/result",
        content=b'{"outcome": "approved", "ignore": "="}',
        headers={"Content-Type": "text/plain", "Origin": ELSEWHERE},
    )


def form_to_upload(client: TestClient, started: Started) -> Response:
    return add_a_document(client, started, {"Origin": ELSEWHERE})


def form_to_a_json_route(client: TestClient, started: Started) -> Response:
    """Starting an application needs no body, so an empty form is enough."""
    return client.post(
        "/api/applications", content=b"", headers={"Content-Type": URL_ENCODED, "Origin": ELSEWHERE}
    )


def form_to_submit(client: TestClient, started: Started) -> Response:
    return client.post(
        f"{url(started.draft)}/submit",
        content=b"",
        headers={"Content-Type": URL_ENCODED, "Origin": ELSEWHERE},
    )


@pytest.mark.parametrize(
    "form",
    [form_to_reset, form_to_the_result_route, form_to_upload, form_to_a_json_route, form_to_submit],
)
def test_a_form_on_another_site_is_refused_and_changes_nothing(
    client: TestClient, started: Started, form: Callable[[TestClient, Started], Response]
) -> None:
    before = everything(client)

    response = form(client, started)

    assert refused(response), response.text
    assert everything(client) == before


def test_a_change_from_another_site_is_refused_before_anything_else_is_looked_at(
    client: TestClient,
) -> None:
    """Not the application, which does not exist, and not the body, which is not valid."""
    headers = {"Origin": ELSEWHERE}

    assert refused(client.post("/api/applications/app_missing/submit", headers=headers))
    assert refused(client.post("/api/applications", json={"not": "allowed"}, headers=headers))


# From this machine


@pytest.mark.parametrize("origin", [LOCAL, "http://127.0.0.1:5181"])
@pytest.mark.parametrize("change", CHANGES)
def test_a_change_from_a_page_on_this_machine_still_works(
    client: TestClient, started: Started, change: Change, origin: str
) -> None:
    before = everything(client)

    response = change(client, started, {"Origin": origin})

    assert response.status_code in (200, 201, 202, 204)
    # A browser lets the page read the answer.
    assert response.headers["access-control-allow-origin"] == origin
    assert everything(client) != before


@pytest.mark.parametrize("change", CHANGES)
def test_a_change_with_no_origin_still_works(
    client: TestClient, started: Started, change: Change
) -> None:
    """curl sends no Origin header. Nor does any other tool that is not a browser."""
    before = everything(client)

    response = change(client, started, {})

    assert "origin" not in response.request.headers
    assert response.status_code in (200, 201, 202, 204)
    assert everything(client) != before


# Reading


@pytest.mark.parametrize("origin", [ELSEWHERE, "null"])
def test_a_read_from_a_page_on_another_site_is_not_refused(
    client: TestClient, started: Started, origin: str
) -> None:
    """CORS is what governs a read. The browser gets the answer and keeps it from the page."""
    headers = {"Origin": origin}

    responses = [
        client.get("/api/health", headers=headers),
        client.get("/api/applications", headers=headers),
        client.get(url(started.draft), headers=headers),
    ]

    assert [response.status_code for response in responses] == [200, 200, 200]
    assert responses[1].json() == everything(client)
    for response in responses:
        assert "access-control-allow-origin" not in response.headers


# One rule


@pytest.mark.parametrize(
    ("origin", "local"),
    [
        ("http://localhost:5173", True),
        ("http://127.0.0.1:5181", True),
        ("http://localhost", True),
        ("https://localhost:3000", True),
        ("https://example.com", False),
        ("http://example.com:5173", False),
        ("http://localhost.example.com", False),
        ("http://127.0.0.1.example.com", False),
        ("http://localhost:5173.example.com", False),
        ("null", False),
        ("", False),
    ],
)
def test_the_pages_that_may_change_data_are_the_ones_cors_lets_read(
    client: TestClient, origin: str, local: bool
) -> None:
    headers = {"Origin": origin}

    read = client.get("/api/health", headers=headers)
    change = client.post("/api/applications", headers=headers)

    assert ("access-control-allow-origin" in read.headers) is local
    assert (change.status_code == 201) is local
    assert refused(change) is not local
