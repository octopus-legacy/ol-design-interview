"""FastAPI entrypoint. Run with `make dev-api`. The interactive docs are at /docs."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import errors
from app.api import router


def create_app() -> FastAPI:
    app = FastAPI(
        title="Account onboarding API",
        description=(
            "The pre-built backend for the design engineer exercise. "
            "The scenario and every person in the data are invented."
        ),
        version="0.1.0",
        # A trailing slash gets a 404 in the usual error shape, not a redirect.
        redirect_slashes=False,
        # The framework has a second docs page, which loads a script and fonts
        # from hosts that /docs does not use. /docs is the one the README names.
        redoc_url=None,
    )

    errors.register(app)
    app.include_router(router)

    # The app's dev server proxies /api, so this only matters when a browser calls
    # the API directly. Any port on this machine is allowed. It is added last, which
    # puts it around everything above, so an error response gets the headers too.
    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=r"https?://(localhost|127\.0\.0\.1)(:\d+)?",
        allow_methods=["*"],
        allow_headers=["*"],
    )
    return app


app = create_app()
