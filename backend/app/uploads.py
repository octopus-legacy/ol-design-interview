"""Reading an uploaded file without keeping it.

FastAPI's own UploadFile holds a file in memory up to 1 MB and moves anything
larger to a temporary file on disk. An upload here must never be stored, so the
form is read by hand instead. The file's bytes are counted as they arrive and
dropped straight away. What is left is its name, its content type and its size.
"""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import Request
from python_multipart.exceptions import FormParserError
from python_multipart.multipart import MultipartParser, parse_options_header
from starlette.requests import ClientDisconnect

from app.errors import ApiError, invalid
from app.models import FieldError

MAX_KIND_LENGTH = 100
# A character is at most four bytes, so this is room for a kind of any characters.
# No more of a kind than this is kept in memory.
MAX_KIND_BYTES = 4 * MAX_KIND_LENGTH
# The longest name that most file systems allow.
MAX_FILENAME_LENGTH = 255


@dataclass
class Upload:
    """What is known about an uploaded file once its bytes have gone."""

    kind: str
    filename: str
    content_type: str
    size_bytes: int


async def read(request: Request) -> Upload:
    """Read a multipart form with two parts: file, and kind as text.

    One file and one kind per request. A form with more than one part named
    file, or more than one named kind, is refused.
    """
    content_type, options = parse_options_header(request.headers.get("content-type"))
    if content_type != b"multipart/form-data":
        raise _invalid_body(
            "The body was not read as a form, because the request did not have the "
            'header "Content-Type: multipart/form-data". Send a FormData object as the '
            "body and the browser sets the header."
        )
    if not options.get(b"boundary"):
        raise _invalid_body(
            "The Content-Type header has no boundary, so the form cannot be split into "
            "its parts. When sending a FormData object, leave Content-Type unset and "
            "the browser writes it in full."
        )

    form = _Form()
    received = 0
    try:
        parser = MultipartParser(options[b"boundary"], form.callbacks())
        async for chunk in request.stream():
            received += len(chunk)
            parser.write(chunk)
        parser.finalize()
    except FormParserError as error:
        raise _invalid_body("The body could not be read as a multipart form.") from error
    except ClientDisconnect as error:
        # For example an upload that the app cancelled. Nobody is left to read this.
        # It ends the request without a traceback in the terminal.
        raise ApiError(
            400, "bad_request", "The request stopped before the whole form had arrived."
        ) from error

    # An empty body is let through. It is a form with nothing in it, and the
    # checks below say what is missing.
    if received and not form.ended:
        raise _invalid_body(
            "The form stopped before its last boundary. A form ends with a line of "
            "two dashes, the boundary and two more dashes."
        )

    # The spaces around a kind are not part of it, so they are not counted either.
    kind = form.kind.decode(errors="replace").strip() if form.kind is not None else None
    problems: dict[str, str] = {}
    if form.filename is None:
        problems["file"] = (
            "Send the file in a form part named file. It has to be a file, not text. "
            'With FormData that is form.append("file", file).'
        )
    elif form.parts_named_file > 1:
        # Keeping one file and dropping the rest would hide a mistake in the app.
        problems["file"] = (
            f"The form has {form.parts_named_file} parts named file. Send one file per "
            "request. To upload two files, make two requests."
        )
    elif len(form.filename) > MAX_FILENAME_LENGTH:
        problems["file"] = (
            f"The file name can be at most {MAX_FILENAME_LENGTH} characters. "
            f"This one has {len(form.filename)}."
        )
    if kind is None:
        problems["kind"] = (
            "Send a kind as text in a form part named kind, for example any_kind. "
            "It says what the document is, and any text will do."
        )
    elif form.parts_named_kind > 1:
        # Keeping the last kind and dropping the rest would hide a mistake in the app.
        problems["kind"] = (
            f"The form has {form.parts_named_kind} parts named kind. Send one kind per request."
        )
    elif len(form.kind) > MAX_KIND_BYTES:
        # Only the start of it was kept, so there is nothing to trim and measure.
        problems["kind"] = (
            f"kind can be at most {MAX_KIND_LENGTH} characters. "
            f"More than {MAX_KIND_BYTES} bytes were sent for it."
        )
    elif len(kind) > MAX_KIND_LENGTH:
        problems["kind"] = f"kind can be at most {MAX_KIND_LENGTH} characters."
    elif not kind:
        problems["kind"] = "kind cannot be blank."
    if problems:
        raise invalid(
            [FieldError(field=field, message=message) for field, message in problems.items()]
        )

    return Upload(
        kind=kind,
        filename=form.filename,
        content_type=form.content_type,
        size_bytes=form.size_bytes,
    )


def _invalid_body(message: str) -> ApiError:
    return invalid([FieldError(field="body", message=message)])


class _Form:
    """Takes in the form piece by piece, as the parser works through the body."""

    def __init__(self) -> None:
        self.kind: bytearray | None = None
        self.filename: str | None = None
        self.content_type = ""
        self.size_bytes = 0
        # How many parts are named file, whether or not each one holds a file.
        self.parts_named_file = 0
        # How many parts are named kind, whether or not each one holds text.
        self.parts_named_kind = 0
        # Set once the last boundary has been read, which is how a whole form ends.
        self.ended = False
        # The part being read: "file", "kind", or None for a part that is ignored.
        self._part: str | None = None
        self._headers: dict[bytes, bytes] = {}
        self._header_name = bytearray()
        self._header_value = bytearray()

    def callbacks(self) -> dict:
        """The parser calls each of these as it meets that piece of the form."""
        return {
            "on_part_begin": self.on_part_begin,
            "on_header_field": self.on_header_field,
            "on_header_value": self.on_header_value,
            "on_header_end": self.on_header_end,
            "on_headers_finished": self.on_headers_finished,
            "on_part_data": self.on_part_data,
            "on_end": self.on_end,
        }

    def on_part_begin(self) -> None:
        self._headers = {}

    def on_header_field(self, data: bytes, start: int, end: int) -> None:
        self._header_name += data[start:end]

    def on_header_value(self, data: bytes, start: int, end: int) -> None:
        self._header_value += data[start:end]

    def on_header_end(self) -> None:
        self._headers[bytes(self._header_name).lower()] = bytes(self._header_value)
        self._header_name.clear()
        self._header_value.clear()

    def on_headers_finished(self) -> None:
        """Work out which part this is from its headers, before its content arrives."""
        _, options = parse_options_header(self._headers.get(b"content-disposition"))
        name, filename = options.get(b"name"), options.get(b"filename")
        if name == b"file":
            self.parts_named_file += 1
        if name == b"kind":
            self.parts_named_kind += 1
        # A browser sends an empty file name when no file was chosen.
        if name == b"file" and filename:
            self._part = "file"
            self.filename = filename.decode(errors="replace")
            content_type, _ = parse_options_header(self._headers.get(b"content-type"))
            self.content_type = content_type.decode(errors="replace")
            self.size_bytes = 0
        elif name == b"kind" and filename is None:
            self._part = "kind"
            self.kind = bytearray()
        else:
            self._part = None

    def on_part_data(self, data: bytes, start: int, end: int) -> None:
        if self._part == "file":
            # The only thing that ever happens to the bytes of the file.
            self.size_bytes += end - start
        elif self._part == "kind" and len(self.kind) <= MAX_KIND_BYTES:
            # Past this point no more of the kind is kept. It ends up longer than
            # the limit, which is how read() knows that some of it is missing.
            self.kind += data[start:end]

    def on_end(self) -> None:
        self.ended = True
