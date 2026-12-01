"""Which pages may change data: only pages on this machine.

A browser lets a page on any site send a form to this API. CORS does not stop
the request. It only stops that page reading the answer. So without this, a page
on another site could remove every application just by being open while the API
is running.

A browser says which page sent a request in the Origin header, and it sends one
with every request that can change data. A request with no Origin header is
taken to come from a tool such as curl, not from a page, and it is let through.
"""

from __future__ import annotations

import re

from starlette.datastructures import Headers
from starlette.types import ASGIApp, Receive, Scope, Send

from app import errors

# A page on this machine, on any port. This is the one rule for what is local.
# The CORS setup in main.py uses it too, to decide which pages may read an answer.
LOCAL_ORIGIN = re.compile(r"https?://(localhost|127\.0\.0\.1)(:\d+)?")

# The methods that only read. A request with any other method can change data.
READING_METHODS = {"GET", "HEAD", "OPTIONS"}


class LocalPagesOnly:
    """Refuses a request that can change data when it comes from a page not on this machine.

    It is a middleware, so it covers every route and answers before the body is read.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["method"] not in READING_METHODS:
            origin = Headers(scope=scope).get("origin")
            if origin is not None and not LOCAL_ORIGIN.fullmatch(origin):
                refusal = errors.response(
                    403,
                    "origin_not_allowed",
                    f'The Origin header says the request came from a page at "{origin}". '
                    "A request that changes data is only accepted from a page on localhost "
                    "or 127.0.0.1, or with no Origin header at all, as from curl.",
                )
                await refusal(scope, receive, send)
                return
        await self.app(scope, receive, send)
