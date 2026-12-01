"""The three files in sample-documents/. They are the only files anyone should upload."""

from __future__ import annotations

import struct
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.conftest import FakeClock, start, submitted, url

SAMPLES = Path(__file__).resolve().parents[2] / "sample-documents"


def test_the_folder_holds_the_three_samples_and_a_readme() -> None:
    # Hidden files are left out. Opening the folder in Finder adds one called .DS_Store.
    names = sorted(path.name for path in SAMPLES.iterdir() if not path.name.startswith("."))

    assert names == ["README.md", "blurry.png", "clear.png", "expired.png"], (
        "sample-documents/ should hold only the three samples and README.md. "
        f"It holds: {', '.join(names)}. "
        "If you added a file to it, keep that file somewhere else. "
        "If one of the four is missing, put it back."
    )


@pytest.mark.parametrize("name", ["clear.png", "blurry.png", "expired.png"])
def test_each_sample_is_a_small_png(name: str) -> None:
    content = (SAMPLES / name).read_bytes()

    assert content.startswith(b"\x89PNG\r\n\x1a\n")
    assert len(content) < 200_000
    # A PNG states its width and height straight after its first few bytes.
    assert struct.unpack(">II", content[16:24]) == (1200, 760)


@pytest.mark.parametrize(
    ("name", "status", "reason_code"),
    [
        ("clear.png", "accepted", None),
        ("blurry.png", "rejected", "blurry"),
        ("expired.png", "rejected", "expired"),
    ],
)
def test_each_sample_gets_the_result_it_is_named_for(
    client: TestClient, fake_clock: FakeClock, name: str, status: str, reason_code: str | None
) -> None:
    application = start(client)

    with (SAMPLES / name).open("rb") as file:
        response = client.post(
            f"{url(application)}/documents", files={"file": file}, data={"kind": "any_kind"}
        )

    assert response.status_code == 201
    assert response.json()["filename"] == name
    assert response.json()["content_type"] == "image/png"
    assert response.json()["size_bytes"] == (SAMPLES / name).stat().st_size
    assert response.json()["status"] == "processing"

    fake_clock.advance(4)
    [document] = client.get(url(application)).json()["documents"]
    assert document["status"] == status
    assert (document["rejection"] or {}).get("reason_code") == reason_code


@pytest.mark.parametrize(
    ("name", "status"),
    [
        ("clear.png", "approved"),
        ("blurry.png", "more_info_needed"),
        ("expired.png", "more_info_needed"),
    ],
)
def test_each_sample_answers_a_request_for_more_the_way_it_is_named(
    client: TestClient, fake_clock: FakeClock, name: str, status: str
) -> None:
    """Only a new document that is accepted gets the next submit approved."""
    application = start(client, surname="info")
    submitted(client, application)
    fake_clock.advance(6)
    assert client.get(url(application)).json()["status"] == "more_info_needed"

    with (SAMPLES / name).open("rb") as file:
        response = client.post(
            f"{url(application)}/documents", files={"file": file}, data={"kind": "another_kind"}
        )
    assert response.status_code == 201
    submitted(client, application)

    fake_clock.advance(6)
    assert client.get(url(application)).json()["status"] == status


def test_the_readme_says_to_use_only_these_files() -> None:
    readme = (SAMPLES / "README.md").read_text()

    assert "Use only these files. Never upload a file of your own." in readme
