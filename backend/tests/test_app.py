"""The app as a whole: health, the interactive docs and CORS."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


def test_health(client: TestClient) -> None:
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_interactive_docs_are_on(client: TestClient) -> None:
    assert client.get("/docs").status_code == 200
    assert "/api/health" in client.get("/openapi.json").json()["paths"]


def test_the_second_docs_page_is_off(client: TestClient) -> None:
    """The framework also serves /redoc unless told not to.

    That page loads a script and fonts from the internet, from hosts that /docs
    does not use. The README says so only for /docs, so /docs is the only one.
    """
    response = client.get("/redoc")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


@pytest.mark.parametrize(
    "origin",
    [
        "http://localhost:5173",
        "http://127.0.0.1:5181",
        "http://localhost",
        "https://localhost:3000",
    ],
)
def test_cors_allows_any_local_origin(client: TestClient, origin: str) -> None:
    response = client.get("/api/health", headers={"Origin": origin})

    assert response.headers["access-control-allow-origin"] == origin


def test_cors_allows_every_method_the_api_uses(client: TestClient) -> None:
    for method in ("POST", "PATCH", "DELETE"):
        response = client.options(
            "/api/applications",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": method,
                "Access-Control-Request-Headers": "content-type",
            },
        )

        assert response.status_code == 200
        assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
        assert method in response.headers["access-control-allow-methods"]


@pytest.mark.parametrize(
    "origin",
    ["https://example.com", "http://localhost.example.com", "http://127.0.0.1.example.com"],
)
def test_cors_ignores_origins_that_are_not_local(client: TestClient, origin: str) -> None:
    response = client.get("/api/health", headers={"Origin": origin})

    assert "access-control-allow-origin" not in response.headers
