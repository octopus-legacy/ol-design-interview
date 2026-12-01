"""Every response that is not a 2xx uses one shape: {"error": {"code", "message"}}."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.main import create_app


def test_an_unknown_route_uses_the_error_shape(client: TestClient) -> None:
    response = client.get("/api/nothing-here")

    assert response.status_code == 404
    body = response.json()
    assert set(body) == {"error"}
    assert set(body["error"]) == {"code", "message"}
    assert body["error"]["code"] == "not_found"
    assert "/api/nothing-here" in body["error"]["message"]


def test_a_trailing_slash_is_an_unknown_route_not_a_redirect(client: TestClient) -> None:
    response = client.get("/api/applications/", follow_redirects=False)

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"
    assert "trailing slash" in response.json()["error"]["message"]


def test_a_wrong_method_uses_the_error_shape(client: TestClient) -> None:
    response = client.delete("/api/health")

    assert response.status_code == 405
    body = response.json()
    assert set(body["error"]) == {"code", "message"}
    assert body["error"]["code"] == "method_not_allowed"


def test_the_interactive_docs_describe_the_error_shape(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()

    # The framework's own validation error shape must not appear, as it is never sent.
    assert "HTTPValidationError" not in spec["components"]["schemas"]
    save_progress = spec["paths"]["/api/applications/{application_id}"]["patch"]
    for status in ("404", "409", "422"):
        schema = save_progress["responses"][status]["content"]["application/json"]["schema"]
        assert schema == {"$ref": "#/components/schemas/ErrorResponse"}


def test_the_interactive_docs_list_a_422_only_where_one_can_happen(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()

    with_a_422 = {
        f"{method.upper()} {path}"
        for path, operations in spec["paths"].items()
        for method, operation in operations.items()
        if "422" in operation["responses"]
    }
    assert with_a_422 == {
        "POST /api/applications",
        "PATCH /api/applications/{application_id}",
        "POST /api/applications/{application_id}/documents",
        "POST /api/applications/{application_id}/submit",
        "POST /api/dev/applications/{application_id}/result",
    }


def broken_app() -> FastAPI:
    """The app with one more route, which fails in a way nobody planned for."""
    app = create_app()

    @app.get("/api/broken")
    def broken() -> None:
        raise RuntimeError("something nobody planned for")

    return app


def test_an_unexpected_error_uses_the_error_shape() -> None:
    response = TestClient(broken_app(), raise_server_exceptions=False).get("/api/broken")

    assert response.status_code == 500
    body = response.json()
    assert set(body["error"]) == {"code", "message"}
    assert body["error"]["code"] == "internal_error"
    assert "nobody planned" not in response.text


def test_a_browser_on_another_port_can_read_an_unexpected_error() -> None:
    """A browser hides the body of any response that comes back without the CORS headers."""
    response = TestClient(broken_app(), raise_server_exceptions=False).get(
        "/api/broken", headers={"Origin": "http://localhost:5173"}
    )

    assert response.status_code == 500
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert response.json()["error"]["code"] == "internal_error"


def test_an_unexpected_error_still_reaches_the_terminal() -> None:
    """The server prints the traceback of an error that is raised all the way up."""
    with pytest.raises(RuntimeError, match="nobody planned"):
        TestClient(broken_app()).get("/api/broken")
