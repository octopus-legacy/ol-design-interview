"""Documents: uploading one, how it settles, removing one and the locked rule.

Also that the file itself is never kept, in the database or anywhere on disk.
"""

from __future__ import annotations

import asyncio
import os
import sqlite3
import sys
import tempfile
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path

import pytest
from fastapi import Request
from fastapi.testclient import TestClient
from httpx import Response

from app import uploads
from app.errors import ApiError
from app.main import create_app
from tests.conftest import (
    FakeClock,
    assert_validation_error,
    start,
    take_to,
    upload,
    uploaded,
    url,
)

MB = 1024 * 1024
BOUNDARY = "frontier"
MULTIPART = f"multipart/form-data; boundary={BOUNDARY}"

# The two parts of a good upload, as (headers, content) for form() below.
FILE_PART = (
    'Content-Disposition: form-data; name="file"; filename="clear.png"\r\nContent-Type: image/png',
    b"not a real document",
)
KIND_PART = ('Content-Disposition: form-data; name="kind"', b"any_kind")
# One more part named file, for a form that has too many.
ANOTHER_FILE_PART = (
    'Content-Disposition: form-data; name="file"; filename="blurry.png"\r\nContent-Type: image/png',
    b"another file, longer than the first",
)
# What FormData sends when it is given a string, or undefined, in place of a File.
TEXT_NAMED_FILE = ('Content-Disposition: form-data; name="file"', b"undefined")
# One more part named kind, for a form that has too many.
ANOTHER_KIND_PART = ('Content-Disposition: form-data; name="kind"', b"another_kind")
# What FormData sends when it is given a File in place of the text of a kind.
FILE_NAMED_KIND = (
    'Content-Disposition: form-data; name="kind"; filename="clear.png"\r\nContent-Type: image/png',
    b"not a real document",
)


def documents(client: TestClient, application: dict) -> list[dict]:
    return client.get(url(application)).json()["documents"]


def form(*parts: tuple[str, bytes]) -> bytes:
    """A multipart body written out by hand, for requests the test client will not make."""
    body = b""
    for headers, content in parts:
        body += f"--{BOUNDARY}\r\n{headers}\r\n\r\n".encode() + content + b"\r\n"
    return body + f"--{BOUNDARY}--\r\n".encode()


def send(
    client: TestClient, application: dict, body: bytes, content_type: str = MULTIPART
) -> Response:
    return client.post(
        f"{url(application)}/documents", content=body, headers={"content-type": content_type}
    )


# Uploading


def test_an_upload_starts_as_processing(client: TestClient, fake_clock: FakeClock) -> None:
    application = start(client)

    response = upload(
        client,
        application,
        filename="clear.png",
        content=b"twenty bytes of file",
        content_type="image/png",
        kind="any_kind",
    )

    assert response.status_code == 201
    document = response.json()
    assert document["id"].startswith("doc_")
    assert document == {
        "id": document["id"],
        "kind": "any_kind",
        "filename": "clear.png",
        "content_type": "image/png",
        "size_bytes": 20,
        "status": "processing",
        "rejection": None,
        "uploaded_at": "2026-03-04T09:30:00.000Z",
        "processed_at": None,
    }


def test_every_document_gets_its_own_id(client: TestClient) -> None:
    application = start(client)

    ids = {uploaded(client, application)["id"] for _ in range(25)}

    assert len(ids) == 25


def test_the_same_file_can_be_uploaded_twice(client: TestClient) -> None:
    application = start(client)

    first = uploaded(client, application, filename="clear.png", kind="any_kind")
    second = uploaded(client, application, filename="clear.png", kind="any_kind")

    assert [document["id"] for document in documents(client, application)] == [
        first["id"],
        second["id"],
    ]


# The file name decides the result


@pytest.mark.parametrize(
    ("filename", "status", "reason_code"),
    [
        ("clear.png", "accepted", None),
        ("blurry.png", "rejected", "blurry"),
        ("expired.png", "rejected", "expired"),
        # Capitals make no difference.
        ("BLURRY.PNG", "rejected", "blurry"),
        ("Scan-Expired-2019.jpg", "rejected", "expired"),
        ("my Blurry scan.jpeg", "rejected", "blurry"),
        # Neither word.
        ("scan.png", "accepted", None),
        ("blur.png", "accepted", None),
        ("expires-soon.png", "accepted", None),
        # Both words. Blurry is looked for first.
        ("expired-and-blurry.png", "rejected", "blurry"),
    ],
)
def test_the_file_name_decides_the_result(
    client: TestClient,
    fake_clock: FakeClock,
    filename: str,
    status: str,
    reason_code: str | None,
) -> None:
    application = start(client)
    upload(client, application, filename=filename)

    fake_clock.advance(4)
    [document] = documents(client, application)

    assert document["filename"] == filename
    assert document["status"] == status
    if reason_code is None:
        assert document["rejection"] is None
    else:
        assert set(document["rejection"]) == {"reason_code", "message"}
        assert document["rejection"]["reason_code"] == reason_code
        assert reason_code in document["rejection"]["message"]


def test_the_contents_of_the_file_make_no_difference(
    client: TestClient, fake_clock: FakeClock
) -> None:
    application = start(client)
    upload(client, application, filename="clear.png", content=b"blurry expired")

    fake_clock.advance(4)

    assert documents(client, application)[0]["status"] == "accepted"


# Settling


def test_an_upload_is_processing_until_the_delay_has_passed(
    client: TestClient, fake_clock: FakeClock
) -> None:
    application = start(client)
    upload(client, application, filename="blurry.png")

    fake_clock.advance(3.999)
    [document] = documents(client, application)
    assert document["status"] == "processing"
    assert document["rejection"] is None
    assert document["processed_at"] is None

    # Exactly four seconds after the upload.
    fake_clock.advance(0.001)
    [document] = documents(client, application)
    assert document["status"] == "rejected"
    assert document["rejection"]["reason_code"] == "blurry"
    assert document["processed_at"] == "2026-03-04T09:30:04.000Z"


def test_a_settled_document_never_changes_again(client: TestClient, fake_clock: FakeClock) -> None:
    application = start(client)
    upload(client, application, filename="clear.png")
    upload(client, application, filename="expired.png")

    fake_clock.advance(4)
    settled = documents(client, application)
    assert [document["processed_at"] for document in settled] == ["2026-03-04T09:30:04.000Z"] * 2

    for seconds in (0.001, 1, 60, 86_400):
        fake_clock.advance(seconds)
        assert documents(client, application) == settled
        assert client.get("/api/applications").json()["items"][0]["documents"] == settled


def test_reading_does_not_start_the_delay_again(client: TestClient, fake_clock: FakeClock) -> None:
    application = start(client)
    upload(client, application)

    for _ in range(3):
        fake_clock.advance(1)
        assert documents(client, application)[0]["status"] == "processing"
    fake_clock.advance(1)

    assert documents(client, application)[0]["status"] == "accepted"


def test_each_document_settles_by_its_own_upload_time(
    client: TestClient, fake_clock: FakeClock
) -> None:
    application = start(client)
    upload(client, application, filename="clear.png")
    fake_clock.advance(3)
    upload(client, application, filename="blurry.png")

    fake_clock.advance(1)
    assert [document["status"] for document in documents(client, application)] == [
        "accepted",
        "processing",
    ]

    fake_clock.advance(3)
    assert [
        (document["status"], document["processed_at"])
        for document in documents(client, application)
    ] == [
        ("accepted", "2026-03-04T09:30:04.000Z"),
        ("rejected", "2026-03-04T09:30:07.000Z"),
    ]


# DOCUMENT_DELAY_SECONDS


@pytest.mark.parametrize(
    ("setting", "just_before", "processed_at"),
    [
        ("10", 9.999, "2026-03-04T09:30:10.000Z"),
        ("0.5", 0.499, "2026-03-04T09:30:00.500Z"),
        ("90", 89.999, "2026-03-04T09:31:30.000Z"),
        # Set but empty means the default of four seconds.
        ("", 3.999, "2026-03-04T09:30:04.000Z"),
    ],
)
def test_the_delay_is_set_by_document_delay_seconds(
    client: TestClient,
    fake_clock: FakeClock,
    monkeypatch: pytest.MonkeyPatch,
    setting: str,
    just_before: float,
    processed_at: str,
) -> None:
    monkeypatch.setenv("DOCUMENT_DELAY_SECONDS", setting)
    application = start(client)
    upload(client, application)

    fake_clock.advance(just_before)
    assert documents(client, application)[0]["status"] == "processing"

    fake_clock.advance(0.001)
    [document] = documents(client, application)
    assert document["status"] == "accepted"
    assert document["processed_at"] == processed_at


def test_a_delay_of_zero_settles_straight_away(
    client: TestClient, fake_clock: FakeClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DOCUMENT_DELAY_SECONDS", "0")
    application = start(client)

    document = uploaded(client, application, filename="expired.png")

    assert document["status"] == "rejected"
    assert document["rejection"]["reason_code"] == "expired"
    assert document["processed_at"] == document["uploaded_at"] == "2026-03-04T09:30:00.000Z"


def test_the_delay_is_read_when_the_upload_is_made(
    client: TestClient, fake_clock: FakeClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    application = start(client)
    monkeypatch.setenv("DOCUMENT_DELAY_SECONDS", "10")
    upload(client, application)

    # A change afterwards is used for the next upload, and leaves the first alone.
    monkeypatch.setenv("DOCUMENT_DELAY_SECONDS", "1")
    upload(client, application)

    fake_clock.advance(1)
    assert [document["status"] for document in documents(client, application)] == [
        "processing",
        "accepted",
    ]

    fake_clock.advance(9)
    assert [document["processed_at"] for document in documents(client, application)] == [
        "2026-03-04T09:30:10.000Z",
        "2026-03-04T09:30:01.000Z",
    ]


@pytest.mark.parametrize("setting", ["soon", "-1", "nan", "inf", "4 seconds"])
def test_a_delay_that_is_not_a_number_of_seconds_stops_the_upload(
    monkeypatch: pytest.MonkeyPatch, setting: str
) -> None:
    monkeypatch.setenv("DOCUMENT_DELAY_SECONDS", setting)
    client = TestClient(create_app(), raise_server_exceptions=False)
    application = start(client)

    response = upload(client, application)

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert documents(client, application) == []

    # The terminal says which setting is wrong.
    with pytest.raises(RuntimeError, match="DOCUMENT_DELAY_SECONDS"):
        upload(TestClient(create_app()), application)


# The file: its type and its size


@pytest.mark.parametrize(
    ("filename", "content_type"),
    [
        ("clear.png", "image/png"),
        ("clear.jpg", "image/jpeg"),
        ("scan.pdf", "application/pdf"),
    ],
)
def test_a_png_a_jpeg_and_a_pdf_are_accepted(
    client: TestClient, filename: str, content_type: str
) -> None:
    application = start(client)

    response = upload(client, application, filename=filename, content_type=content_type)

    assert response.status_code == 201
    assert response.json()["content_type"] == content_type
    assert response.json()["filename"] == filename


def test_the_content_type_is_read_whatever_its_capitals_or_extras(client: TestClient) -> None:
    application = start(client)

    response = upload(client, application, content_type="Image/PNG; name=clear.png")

    assert response.status_code == 201
    assert response.json()["content_type"] == "image/png"


@pytest.mark.parametrize(
    "content_type",
    ["image/gif", "text/plain", "image/heic", "application/octet-stream", "image/jpg", "video/mp4"],
)
def test_any_other_type_of_file_is_refused(client: TestClient, content_type: str) -> None:
    application = start(client)

    response = upload(client, application, content_type=content_type)

    assert response.status_code == 415
    error = response.json()["error"]
    assert set(error) == {"code", "message"}
    assert error["code"] == "unsupported_file_type"
    assert content_type in error["message"]
    assert documents(client, application) == []


def test_a_file_sent_without_a_type_is_refused(client: TestClient) -> None:
    application = start(client)
    file_without_a_type = (
        'Content-Disposition: form-data; name="file"; filename="clear.png"',
        b"not a real document",
    )

    response = send(client, application, form(KIND_PART, file_without_a_type))

    assert response.status_code == 415
    assert response.json()["error"]["code"] == "unsupported_file_type"
    assert documents(client, application) == []


def test_the_type_is_the_one_sent_not_the_end_of_the_file_name(client: TestClient) -> None:
    application = start(client)

    assert upload(client, application, "notes.txt", content_type="image/png").status_code == 201
    assert upload(client, application, "clear.png", content_type="text/plain").status_code == 415


@pytest.mark.parametrize("size", [0, 1, 10 * MB])
def test_a_file_of_up_to_ten_megabytes_is_accepted(client: TestClient, size: int) -> None:
    application = start(client)

    response = upload(client, application, content=bytes(size))

    assert response.status_code == 201
    assert response.json()["size_bytes"] == size


def test_one_byte_over_ten_megabytes_is_refused(client: TestClient) -> None:
    application = start(client)

    response = upload(client, application, content=bytes(10 * MB + 1))

    assert response.status_code == 413
    error = response.json()["error"]
    assert set(error) == {"code", "message"}
    assert error["code"] == "file_too_large"
    assert "10 MB" in error["message"]
    assert documents(client, application) == []


def test_the_size_is_measured_not_taken_from_what_the_request_says(client: TestClient) -> None:
    """The form has no size in it. The only number is the bytes that arrive."""
    application = start(client)

    content = b"\x00\r\n--not-the-boundary\r\n\xff" * 1000

    assert uploaded(client, application, content=content)["size_bytes"] == len(content)


# The form: file and kind


def test_the_kind_is_free_text(client: TestClient) -> None:
    application = start(client)

    for kind in ("any_kind", "another_kind", "Two words", "Something else ✓ 🙂", "x" * 100):
        assert uploaded(client, application, kind=kind)["kind"] == kind


def test_the_kind_is_trimmed(client: TestClient) -> None:
    application = start(client)

    assert uploaded(client, application, kind="  any kind \n")["kind"] == "any kind"


def test_the_file_name_is_kept_as_sent(client: TestClient) -> None:
    application = start(client)

    for filename in ("Zoë's file (scan 2).PNG", "ファイル.png", "no-extension"):
        assert uploaded(client, application, filename=filename)["filename"] == filename


def test_a_file_name_of_up_to_255_characters_is_accepted(client: TestClient) -> None:
    application = start(client)

    # Characters, not bytes. Each é is sent as two bytes.
    for filename in ("x" * 251 + ".png", "é" * 251 + ".png"):
        assert uploaded(client, application, filename=filename)["filename"] == filename


def test_a_file_name_of_more_than_255_characters_is_not_valid(client: TestClient) -> None:
    application = start(client)

    response = upload(client, application, filename="x" * 252 + ".png")

    assert_validation_error(response, ["file"])
    assert "255 characters" in response.json()["error"]["fields"][0]["message"]
    assert documents(client, application) == []


def test_a_missing_file_is_not_valid(client: TestClient) -> None:
    application = start(client)

    response = send(client, application, form(KIND_PART))

    assert_validation_error(response, ["file"])
    assert documents(client, application) == []


def test_a_missing_kind_is_not_valid(client: TestClient) -> None:
    application = start(client)

    response = send(client, application, form(FILE_PART))

    assert_validation_error(response, ["kind"])
    # The example is a made-up kind. What the kinds are is for the app to decide.
    assert "for example any_kind." in response.json()["error"]["fields"][0]["message"]
    assert documents(client, application) == []


@pytest.mark.parametrize("kind", ["", " ", " \t\r\n "])
def test_a_blank_kind_is_not_valid(client: TestClient, kind: str) -> None:
    application = start(client)

    response = upload(client, application, kind=kind)

    assert_validation_error(response, ["kind"])
    assert "blank" in response.json()["error"]["fields"][0]["message"]
    assert documents(client, application) == []


@pytest.mark.parametrize("length", [101, 500, 50_000])
def test_a_kind_of_more_than_a_hundred_characters_is_not_valid(
    client: TestClient, length: int
) -> None:
    application = start(client)

    response = upload(client, application, kind="x" * length)

    assert_validation_error(response, ["kind"])
    assert "100 characters" in response.json()["error"]["fields"][0]["message"]
    assert documents(client, application) == []


def test_the_spaces_around_a_kind_do_not_count_towards_its_length(client: TestClient) -> None:
    application = start(client)

    for kind in ("x" * 50, "x" * 100):
        assert uploaded(client, application, kind=" " * 30 + kind + " " * 30)["kind"] == kind

    response = upload(client, application, kind=" " + "x" * 101 + " ")
    assert_validation_error(response, ["kind"])
    assert "100 characters" in response.json()["error"]["fields"][0]["message"]


def test_a_kind_sent_as_more_than_four_hundred_bytes_is_not_valid(client: TestClient) -> None:
    """Four hundred bytes is room for a hundred characters of any sort. No more is read."""
    application = start(client)

    assert uploaded(client, application, kind="🙂" * 100)["kind"] == "🙂" * 100

    response = upload(client, application, kind=" " * 396 + "any_kind")
    assert_validation_error(response, ["kind"])
    assert "400 bytes" in response.json()["error"]["fields"][0]["message"]
    assert len(documents(client, application)) == 1


def test_a_form_with_nothing_in_it_names_both_fields(client: TestClient) -> None:
    application = start(client)

    assert_validation_error(send(client, application, form()), ["file", "kind"])
    assert_validation_error(send(client, application, b""), ["file", "kind"])


def test_a_file_sent_as_text_is_not_a_file(client: TestClient) -> None:
    application = start(client)

    response = send(client, application, form(TEXT_NAMED_FILE, KIND_PART))

    assert_validation_error(response, ["file"])
    assert documents(client, application) == []


def test_a_form_sent_with_no_file_chosen_has_no_file(client: TestClient) -> None:
    """What a browser sends for a file input that was left empty."""
    application = start(client)
    nothing_chosen = (
        'Content-Disposition: form-data; name="file"; filename=""\r\n'
        "Content-Type: application/octet-stream",
        b"",
    )

    response = send(client, application, form(nothing_chosen, KIND_PART))

    assert_validation_error(response, ["file"])


@pytest.mark.parametrize(
    ("parts", "count"),
    [
        ((FILE_PART, ANOTHER_FILE_PART, KIND_PART), 2),
        ((KIND_PART, ANOTHER_FILE_PART, FILE_PART, FILE_PART), 3),
        # Text in a part named file is not a file, but it is still a part named file.
        ((TEXT_NAMED_FILE, FILE_PART, KIND_PART), 2),
        ((FILE_PART, KIND_PART, TEXT_NAMED_FILE), 2),
    ],
)
def test_a_form_with_more_than_one_part_named_file_is_not_valid(
    client: TestClient, parts: tuple[tuple[str, bytes], ...], count: int
) -> None:
    """One file per request. Keeping the last file and dropping the rest would hide a mistake."""
    application = start(client)

    response = send(client, application, form(*parts))

    assert_validation_error(response, ["file"])
    message = response.json()["error"]["fields"][0]["message"]
    assert f"{count} parts named file" in message
    assert "Send one file per request" in message
    assert documents(client, application) == []


def test_two_files_sent_by_the_test_client_are_not_valid(client: TestClient) -> None:
    """The same, with the form written by an HTTP library and not by hand."""
    application = start(client)

    response = client.post(
        f"{url(application)}/documents",
        files=[
            ("file", ("clear.png", b"not a real document", "image/png")),
            ("file", ("clear.png", b"not a real document", "image/png")),
        ],
        data={"kind": "any_kind"},
    )

    assert_validation_error(response, ["file"])
    assert documents(client, application) == []


def test_two_parts_named_file_that_are_both_text_have_no_file(client: TestClient) -> None:
    """With no file at all, the message is the one about sending a file."""
    application = start(client)

    response = send(client, application, form(TEXT_NAMED_FILE, TEXT_NAMED_FILE, KIND_PART))

    assert_validation_error(response, ["file"])
    assert "It has to be a file, not text" in response.json()["error"]["fields"][0]["message"]


@pytest.mark.parametrize(
    ("parts", "count"),
    [
        ((FILE_PART, KIND_PART, ANOTHER_KIND_PART), 2),
        ((ANOTHER_KIND_PART, FILE_PART, KIND_PART, KIND_PART), 3),
        # The same text twice is still two parts named kind.
        ((KIND_PART, KIND_PART, FILE_PART), 2),
        # A file in a part named kind is not a kind, but it is still a part named kind.
        ((FILE_NAMED_KIND, KIND_PART, FILE_PART), 2),
        ((FILE_PART, KIND_PART, FILE_NAMED_KIND), 2),
    ],
)
def test_a_form_with_more_than_one_part_named_kind_is_not_valid(
    client: TestClient, parts: tuple[tuple[str, bytes], ...], count: int
) -> None:
    """One kind per request. Keeping the last kind and dropping the rest would hide a mistake."""
    application = start(client)

    response = send(client, application, form(*parts))

    assert_validation_error(response, ["kind"])
    message = response.json()["error"]["fields"][0]["message"]
    assert f"{count} parts named kind" in message
    assert "Send one kind per request" in message
    assert documents(client, application) == []


def test_two_kinds_sent_by_the_test_client_are_not_valid(client: TestClient) -> None:
    """The same, with the form written by an HTTP library and not by hand."""
    application = start(client)

    response = client.post(
        f"{url(application)}/documents",
        files={"file": ("clear.png", b"not a real document", "image/png")},
        data={"kind": ["any_kind", "another_kind"]},
    )

    assert_validation_error(response, ["kind"])
    assert documents(client, application) == []


def test_two_parts_named_kind_that_are_both_files_have_no_kind(client: TestClient) -> None:
    """With no kind as text at all, the message is the one about sending a kind."""
    application = start(client)

    response = send(client, application, form(FILE_NAMED_KIND, FILE_NAMED_KIND, FILE_PART))

    assert_validation_error(response, ["kind"])
    assert "Send a kind as text" in response.json()["error"]["fields"][0]["message"]


def test_two_files_and_two_kinds_name_both_fields(client: TestClient) -> None:
    application = start(client)

    response = send(
        client, application, form(FILE_PART, KIND_PART, ANOTHER_FILE_PART, ANOTHER_KIND_PART)
    )

    assert_validation_error(response, ["file", "kind"])
    assert documents(client, application) == []


def test_parts_with_other_names_are_ignored(client: TestClient) -> None:
    application = start(client)
    extra_text = ('Content-Disposition: form-data; name="note"', b"hello")
    extra_file = (
        'Content-Disposition: form-data; name="other"; filename="blurry.png"\r\n'
        "Content-Type: image/gif",
        b"a second file, much longer than the first",
    )

    response = send(client, application, form(extra_text, FILE_PART, extra_file, KIND_PART))

    assert response.status_code == 201
    assert response.json()["filename"] == "clear.png"
    assert response.json()["size_bytes"] == len(FILE_PART[1])


def test_a_body_that_is_not_a_form_says_so(client: TestClient) -> None:
    application = start(client)

    response = client.post(f"{url(application)}/documents", json={"kind": "any_kind"})

    assert_validation_error(response, ["body"])
    assert "multipart/form-data" in response.json()["error"]["fields"][0]["message"]


def test_a_form_with_no_boundary_says_so(client: TestClient) -> None:
    """Easy to do by accident: setting Content-Type by hand when sending FormData."""
    application = start(client)

    response = send(client, application, form(FILE_PART, KIND_PART), "multipart/form-data")

    assert_validation_error(response, ["body"])
    assert "boundary" in response.json()["error"]["fields"][0]["message"]
    assert documents(client, application) == []


def test_a_form_that_cannot_be_read_is_not_valid(client: TestClient) -> None:
    application = start(client)

    response = send(client, application, b"this is not what the content type says it is")

    assert_validation_error(response, ["body"])
    assert documents(client, application) == []


@pytest.mark.parametrize(
    "missing",
    [
        3,  # Part of the last boundary.
        14,  # All of the last boundary.
        22,  # The last boundary and the last six bytes of the file.
        35,  # Everything after the headers of the file.
        60,  # That and part of the headers.
    ],
)
def test_a_form_that_stops_before_its_last_boundary_is_not_valid(
    client: TestClient, missing: int
) -> None:
    """A form ends with its boundary and two more dashes. Without that it is not whole."""
    application = start(client)
    whole = form(KIND_PART, FILE_PART)

    response = send(client, application, whole[:-missing])

    assert_validation_error(response, ["body"])
    assert "last boundary" in response.json()["error"]["fields"][0]["message"]
    assert documents(client, application) == []


def test_a_form_is_whole_without_the_line_ending_after_its_last_boundary(
    client: TestClient,
) -> None:
    application = start(client)
    whole = form(KIND_PART, FILE_PART)
    assert whole.endswith(b"--\r\n")

    response = send(client, application, whole[:-2])

    assert response.status_code == 201
    assert response.json()["size_bytes"] == len(FILE_PART[1])


# Where documents appear


def test_documents_appear_wherever_the_application_does(
    client: TestClient, fake_clock: FakeClock
) -> None:
    application = start(client)
    other = start(client)
    first = uploaded(client, application, filename="clear.png", kind="any_kind")
    second = uploaded(client, application, filename="blurry.png", kind="another_kind")

    assert client.get(url(application)).json()["documents"] == [first, second]
    listed = {item["id"]: item for item in client.get("/api/applications").json()["items"]}
    assert listed[application["id"]]["documents"] == [first, second]
    assert listed[other["id"]]["documents"] == []
    saved = client.patch(url(application), json={"surname": "Arkwright"})
    assert saved.json()["documents"] == [first, second]


def test_documents_are_listed_oldest_first(client: TestClient, fake_clock: FakeClock) -> None:
    application = start(client)
    first = uploaded(client, application, filename="zebra.png")
    fake_clock.advance(1)
    second = uploaded(client, application, filename="apple.png")
    fake_clock.advance(1)
    third = uploaded(client, application, filename="mango.png")

    assert [document["id"] for document in documents(client, application)] == [
        first["id"],
        second["id"],
        third["id"],
    ]


def test_documents_uploaded_at_the_same_moment_keep_the_order_they_arrived_in(
    client: TestClient, fake_clock: FakeClock
) -> None:
    application = start(client)

    arrived = [uploaded(client, application)["id"] for _ in range(6)]

    assert [document["id"] for document in documents(client, application)] == arrived


def test_an_upload_moves_updated_at(client: TestClient, fake_clock: FakeClock) -> None:
    application = start(client)

    fake_clock.advance(30)
    upload(client, application)

    after = client.get(url(application)).json()
    assert after["created_at"] == "2026-03-04T09:30:00.000Z"
    assert after["updated_at"] == "2026-03-04T09:30:30.000Z"

    # A document settling is not a change anyone made.
    fake_clock.advance(30)
    assert client.get(url(application)).json()["updated_at"] == "2026-03-04T09:30:30.000Z"


# Removing


def test_a_document_can_be_removed(client: TestClient, fake_clock: FakeClock) -> None:
    application = start(client)
    first = uploaded(client, application, filename="clear.png")
    second = uploaded(client, application, filename="blurry.png")
    third = uploaded(client, application, filename="expired.png")

    fake_clock.advance(30)
    response = client.delete(f"{url(application)}/documents/{second['id']}")

    assert response.status_code == 204
    assert response.content == b""
    # Nothing comes back, so nothing says it is JSON. An app that reads the body
    # of any response marked as JSON would fail on an empty one.
    assert "content-type" not in response.headers
    after = client.get(url(application)).json()
    assert [document["id"] for document in after["documents"]] == [first["id"], third["id"]]
    assert after["updated_at"] == "2026-03-04T09:30:30.000Z"


@pytest.mark.parametrize("seconds", [0, 4])
def test_a_document_can_be_removed_before_and_after_it_settles(
    client: TestClient, fake_clock: FakeClock, seconds: float
) -> None:
    application = start(client)
    document = uploaded(client, application)

    fake_clock.advance(seconds)
    response = client.delete(f"{url(application)}/documents/{document['id']}")

    assert response.status_code == 204
    assert documents(client, application) == []


def test_a_new_upload_after_a_removal_goes_last(client: TestClient, fake_clock: FakeClock) -> None:
    application = start(client)
    first = uploaded(client, application)
    second = uploaded(client, application)

    client.delete(f"{url(application)}/documents/{second['id']}")
    third = uploaded(client, application)

    assert [document["id"] for document in documents(client, application)] == [
        first["id"],
        third["id"],
    ]


def test_removing_an_unknown_document_is_not_found(client: TestClient) -> None:
    application = start(client)
    kept = uploaded(client, application)

    response = client.delete(f"{url(application)}/documents/doc_missing")

    assert response.status_code == 404
    error = response.json()["error"]
    assert set(error) == {"code", "message"}
    assert error["code"] == "document_not_found"
    assert "doc_missing" in error["message"]
    assert [document["id"] for document in documents(client, application)] == [kept["id"]]


def test_a_document_cannot_be_removed_twice(client: TestClient) -> None:
    application = start(client)
    document = uploaded(client, application)
    client.delete(f"{url(application)}/documents/{document['id']}")

    response = client.delete(f"{url(application)}/documents/{document['id']}")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "document_not_found"


def test_a_document_can_only_be_removed_through_its_own_application(client: TestClient) -> None:
    application = start(client)
    other = start(client)
    document = uploaded(client, application)

    response = client.delete(f"{url(other)}/documents/{document['id']}")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "document_not_found"
    assert [kept["id"] for kept in documents(client, application)] == [document["id"]]


# Not found


def test_uploading_to_an_unknown_application_is_not_found(client: TestClient) -> None:
    response = upload(client, {"id": "app_missing"})

    assert response.status_code == 404
    error = response.json()["error"]
    assert set(error) == {"code", "message"}
    assert error["code"] == "application_not_found"
    assert "app_missing" in error["message"]


def test_removing_from_an_unknown_application_is_not_found(client: TestClient) -> None:
    response = client.delete("/api/applications/app_missing/documents/doc_missing")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "application_not_found"


# The locked rule


@pytest.mark.parametrize("status", ["in_review", "approved", "declined"])
def test_a_locked_application_takes_no_uploads(client: TestClient, status: str) -> None:
    application = start(client, surname="Arkwright")
    before = take_to(client, application, status)

    response = upload(client, application)

    assert response.status_code == 409
    error = response.json()["error"]
    assert set(error) == {"code", "message"}
    assert error["code"] == "application_locked"
    assert status in error["message"]
    assert client.get(url(application)).json() == before


@pytest.mark.parametrize("status", ["in_review", "approved", "declined"])
def test_a_locked_application_keeps_its_documents(client: TestClient, status: str) -> None:
    application = start(client, surname="Arkwright")
    document = uploaded(client, application)
    before = take_to(client, application, status)

    response = client.delete(f"{url(application)}/documents/{document['id']}")

    assert response.status_code == 409
    error = response.json()["error"]
    assert set(error) == {"code", "message"}
    assert error["code"] == "application_locked"
    assert status in error["message"]
    assert client.get(url(application)).json() == before


@pytest.mark.parametrize("status", ["draft", "more_info_needed"])
def test_documents_can_change_while_draft_or_more_info_needed(
    client: TestClient, status: str
) -> None:
    application = start(client, surname="Arkwright")
    take_to(client, application, status)

    document = uploaded(client, application)
    assert [kept["id"] for kept in documents(client, application)] == [document["id"]]

    assert client.delete(f"{url(application)}/documents/{document['id']}").status_code == 204
    assert documents(client, application) == []


# The file is measured and never kept


class WriteWatch:
    """Notes every file Python opens for writing while it is switched on.

    It is an audit hook, which sees every file opened anywhere in the process,
    temporary files included. A hook cannot be taken out again, so this one is
    added once and does nothing while it is switched off.
    """

    WRITING = os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_TRUNC

    def __init__(self) -> None:
        self.on = False
        self.opened: list[str] = []

    def __call__(self, event: str, args: tuple) -> None:
        if self.on and event == "open" and args[2] & self.WRITING:
            self.opened.append(str(args[0]))


write_watch = WriteWatch()
sys.addaudithook(write_watch)


@contextmanager
def files_opened_for_writing() -> Iterator[list[str]]:
    write_watch.opened = []
    write_watch.on = True
    try:
        yield write_watch.opened
    finally:
        write_watch.on = False


def test_the_watch_notices_a_temporary_file() -> None:
    """The tests below would prove nothing if the watch missed the files a framework makes."""
    with (
        files_opened_for_writing() as opened,
        tempfile.SpooledTemporaryFile(max_size=10) as spooled,
    ):
        spooled.write(b"more than ten bytes, so it moves to disk")

    assert opened


def test_an_upload_writes_no_file(client: TestClient, db_path: Path) -> None:
    """Three megabytes is more than a framework would hold in memory before using disk."""
    application = start(client)
    marker = b"the-bytes-of-the-file-7f3a91c2"
    content = marker * (3 * MB // len(marker))
    # Python saves a compiled copy of any code it loads for the first time. A first
    # upload gets that out of the way, so the watch only sees what the app does.
    upload(client, application)

    with files_opened_for_writing() as opened:
        document = uploaded(client, application, content=content)

    assert document["size_bytes"] == len(content)
    assert opened == []
    assert [path.name for path in db_path.parent.iterdir()] == ["app.db"]
    assert marker not in db_path.read_bytes()


def test_a_refused_upload_writes_no_file(client: TestClient, db_path: Path) -> None:
    application = start(client)
    upload(client, application)

    with files_opened_for_writing() as opened:
        too_large = upload(client, application, content=bytes(10 * MB + 1))
        wrong_type = upload(client, application, content=bytes(3 * MB), content_type="video/mp4")

    assert (too_large.status_code, wrong_type.status_code) == (413, 415)
    assert opened == []
    assert [path.name for path in db_path.parent.iterdir()] == ["app.db"]


def test_the_database_has_no_column_for_the_contents_of_a_file(
    client: TestClient, db_path: Path
) -> None:
    start(client)

    with closing(sqlite3.connect(db_path)) as connection:
        columns = {row[1]: row[2] for row in connection.execute("PRAGMA table_info(documents)")}

    assert columns == {
        "id": "TEXT",
        "application_id": "TEXT",
        "kind": "TEXT",
        "filename": "TEXT",
        "content_type": "TEXT",
        "size_bytes": "INTEGER",
        "uploaded_at": "TEXT",
        "settles_at": "TEXT",
    }


def read_in_pieces(body: bytes, size: int) -> uploads.Upload:
    """Run the reader over a body that arrives a few bytes at a time, as one can."""
    pieces = [body[index : index + size] for index in range(0, len(body), size)]

    async def receive() -> dict:
        piece = pieces.pop(0)
        return {"type": "http.request", "body": piece, "more_body": bool(pieces)}

    scope = {"type": "http", "headers": [(b"content-type", MULTIPART.encode())]}
    return asyncio.run(uploads.read(Request(scope, receive)))


@pytest.mark.parametrize("size", [1, 2, 3, 7, 64, 1000, 100_000])
def test_the_form_reads_the_same_however_it_is_split_up(size: int) -> None:
    file_part = (
        'Content-Disposition: form-data; name="file"; filename="Zoë blurry.png"\r\n'
        "Content-Type: image/png",
        # Nine bytes that look like the start of the line between two parts.
        b"\r\n--front" * 500,
    )

    read = read_in_pieces(form(KIND_PART, file_part), size)

    assert read == uploads.Upload(
        kind="any_kind", filename="Zoë blurry.png", content_type="image/png", size_bytes=4500
    )


def not_valid(body: bytes, size: int) -> list[str]:
    """The fields the reader names when it refuses a body that arrives in pieces."""
    with pytest.raises(ApiError) as raised:
        read_in_pieces(body, size)
    assert (raised.value.status_code, raised.value.code) == (422, "validation_error")
    return [problem.field for problem in raised.value.fields]


def test_a_form_is_not_whole_wherever_it_stops_short() -> None:
    whole = form(KIND_PART, FILE_PART)

    # Every place to stop, up to the two dashes that end the form.
    for stop in range(1, len(whole) - 2):
        assert not_valid(whole[:stop], 1000) == ["body"], stop


@pytest.mark.parametrize("size", [1, 7, 1000])
def test_a_kind_that_is_too_long_is_refused_however_it_is_split_up(size: int) -> None:
    """Only the start of a long kind is kept. What was kept must never be saved as the kind."""
    long_kind = ('Content-Disposition: form-data; name="kind"', b" " * 396 + b"any_kind")

    assert not_valid(form(long_kind, FILE_PART), size) == ["kind"]


@pytest.mark.parametrize("size", [1, 7, 1000])
def test_two_files_are_refused_however_the_form_is_split_up(size: int) -> None:
    assert not_valid(form(FILE_PART, KIND_PART, ANOTHER_FILE_PART), size) == ["file"]


@pytest.mark.parametrize("size", [1, 7, 1000])
def test_two_kinds_are_refused_however_the_form_is_split_up(size: int) -> None:
    assert not_valid(form(KIND_PART, FILE_PART, ANOTHER_KIND_PART), size) == ["kind"]


def test_an_upload_that_is_cut_off_is_a_bad_request() -> None:
    """Nobody is left to read the answer. It is here so the terminal gets no traceback."""
    body = form(KIND_PART, FILE_PART)
    messages = [
        {"type": "http.request", "body": body[:60], "more_body": True},
        {"type": "http.disconnect"},
    ]

    async def receive() -> dict:
        return messages.pop(0)

    scope = {"type": "http", "headers": [(b"content-type", MULTIPART.encode())]}
    with pytest.raises(ApiError) as raised:
        asyncio.run(uploads.read(Request(scope, receive)))

    assert (raised.value.status_code, raised.value.code) == (400, "bad_request")


# The interactive docs


def test_the_interactive_docs_show_the_shape_of_a_document(client: TestClient) -> None:
    schemas = client.get("/openapi.json").json()["components"]["schemas"]

    assert set(schemas["Document"]["properties"]) == {
        "id",
        "kind",
        "filename",
        "content_type",
        "size_bytes",
        "status",
        "rejection",
        "uploaded_at",
        "processed_at",
    }
    assert set(schemas["Document"]["required"]) == set(schemas["Document"]["properties"])
    assert schemas["Document"]["properties"]["status"]["enum"] == [
        "processing",
        "accepted",
        "rejected",
    ]
    assert schemas["Rejection"]["properties"]["reason_code"]["enum"] == ["blurry", "expired"]
    assert schemas["Application"]["properties"]["documents"]["items"] == {
        "$ref": "#/components/schemas/Document"
    }


def test_the_interactive_docs_describe_the_upload(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]
    upload_route = paths["/api/applications/{application_id}/documents"]["post"]
    remove_route = paths["/api/applications/{application_id}/documents/{document_id}"]["delete"]
    error = {"$ref": "#/components/schemas/ErrorResponse"}

    sent = upload_route["requestBody"]["content"]["multipart/form-data"]["schema"]
    assert set(sent["properties"]) == set(sent["required"]) == {"file", "kind"}
    assert "One file per request" in sent["properties"]["file"]["description"]
    assert "One kind per request" in sent["properties"]["kind"]["description"]
    # The example is a made-up kind. What the kinds are is for the app to decide.
    assert "such as any_kind" in sent["properties"]["kind"]["description"]
    # The description is wrapped over lines, so it is put on one line first.
    assert "one file per request" in " ".join(upload_route["description"].split())
    returned = upload_route["responses"]["201"]["content"]["application/json"]["schema"]
    assert returned == {"$ref": "#/components/schemas/Document"}
    for status in ("404", "409", "413", "415", "422"):
        assert upload_route["responses"][status]["content"]["application/json"]["schema"] == error

    assert "204" in remove_route["responses"]
    assert "422" not in remove_route["responses"]
    for status in ("404", "409"):
        assert remove_route["responses"][status]["content"]["application/json"]["schema"] == error
