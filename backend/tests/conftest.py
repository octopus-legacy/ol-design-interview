"""Shared fixtures and helpers. Every test gets its own temporary database."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from app import clock
from app.main import create_app


@pytest.fixture(autouse=True)
def db_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point the app at a temporary file, so no test can touch data/app.db."""
    path = tmp_path / "app.db"
    monkeypatch.setenv("APP_DB", str(path))
    return path


@pytest.fixture(autouse=True)
def default_delays(monkeypatch: pytest.MonkeyPatch) -> None:
    """Use the default delays, whatever the shell running the tests has set."""
    monkeypatch.delenv("DOCUMENT_DELAY_SECONDS", raising=False)
    monkeypatch.delenv("RESULT_DELAY_SECONDS", raising=False)


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app())


class FakeClock:
    """A clock that stands still until a test moves it."""

    START = datetime(2026, 3, 4, 9, 30, tzinfo=UTC)

    def __init__(self) -> None:
        self.moment = self.START

    def now(self) -> datetime:
        return self.moment

    def advance(self, seconds: float) -> None:
        self.moment += timedelta(seconds=seconds)

    def move_to(self, seconds: float) -> None:
        """Go to this many seconds after the time the clock started at."""
        self.moment = self.START + timedelta(seconds=seconds)


@pytest.fixture
def fake_clock(monkeypatch: pytest.MonkeyPatch) -> FakeClock:
    """Replace the app's clock. It starts at 2026-03-04T09:30:00.000Z."""
    fake = FakeClock()
    monkeypatch.setattr(clock, "now", fake.now)
    return fake


def start(client: TestClient, **body: object) -> dict:
    response = client.post("/api/applications", json=body)
    assert response.status_code == 201
    return response.json()


def url(application: dict) -> str:
    return f"/api/applications/{application['id']}"


def upload(
    client: TestClient,
    application: dict,
    filename: str = "clear.png",
    content: bytes = b"not a real document",
    content_type: str = "image/png",
    kind: str = "any_kind",
) -> Response:
    return client.post(
        f"{url(application)}/documents",
        files={"file": (filename, content, content_type)},
        data={"kind": kind},
    )


def uploaded(client: TestClient, application: dict, **given: object) -> dict:
    response = upload(client, application, **given)
    assert response.status_code == 201
    return response.json()


def submit(client: TestClient, application: dict) -> Response:
    return client.post(f"{url(application)}/submit")


def submitted(client: TestClient, application: dict) -> dict:
    response = submit(client, application)
    assert response.status_code == 202
    return response.json()


def deliver(client: TestClient, application: dict, outcome: object) -> Response:
    """Deliver a result on demand, the way `make result` does."""
    return client.post(
        f"/api/dev/applications/{application['id']}/result", json={"outcome": outcome}
    )


def take_to(client: TestClient, application: dict, status: str) -> dict:
    """Take a draft that has a surname to this status, through the API.

    The surname must not be one that decides a result, or the clock could change
    the status again. The result is delivered on demand instead.
    """
    if status != "draft":
        submitted(client, application)
    if status not in ("draft", "in_review"):
        assert deliver(client, application, status).status_code == 200
    reached = client.get(url(application)).json()
    assert reached["status"] == status
    return reached


def check_statuses(application: dict) -> list[str]:
    """The status of the identity, address and screening checks, in that order."""
    assert [check["name"] for check in application["checks"]] == [
        "identity",
        "address",
        "screening",
    ]
    return [check["status"] for check in application["checks"]]


def assert_validation_error(response: Response, fields: list[str]) -> None:
    assert response.status_code == 422
    body = response.json()
    assert set(body) == {"error"}
    error = body["error"]
    assert set(error) == {"code", "message", "fields"}
    assert error["code"] == "validation_error"
    assert error["message"]
    assert [item["field"] for item in error["fields"]] == fields
    for item in error["fields"]:
        assert set(item) == {"field", "message"}
        assert item["message"]
