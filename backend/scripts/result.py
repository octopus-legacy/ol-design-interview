#!/usr/bin/env python3
"""Deliver a result now to an application that is in review.

    make result OUTCOME=approved
    make result OUTCOME=declined APP=app_2f8b6d4e91a7

OUTCOME is approved, declined or more_info_needed. With no APP it goes to the
application in review that was submitted most recently.

This works on the database directly, through the same code the API uses, so it
makes no difference whether the API is running.
"""

from __future__ import annotations

import sys
from typing import get_args

from app import applications
from app.errors import ApiError
from app.models import Outcome

OUTCOMES = get_args(Outcome)
USAGE = (
    "make result OUTCOME=<outcome> [APP=<id>], "
    f"where the outcome is {', '.join(OUTCOMES[:-1])} or {OUTCOMES[-1]}"
)


def main(arguments: list[str]) -> str:
    """Deliver the result and say what was done. Stop with a message if it cannot be."""
    if len(arguments) > 2:
        sys.exit(f"Too many arguments. Usage: {USAGE}.")
    # make passes both OUTCOME and APP, and one that was not set arrives empty.
    outcome = arguments[0] if arguments else ""
    application_id = arguments[1] if len(arguments) > 1 else ""
    if not outcome:
        sys.exit(f"OUTCOME is missing. Usage: {USAGE}.")
    if outcome not in OUTCOMES:
        sys.exit(f"OUTCOME cannot be {outcome}. Usage: {USAGE}.")

    try:
        delivered = applications.deliver_result(application_id or _latest_in_review(), outcome)
    except ApiError as error:
        sys.exit(error.message)
    return f"Application {delivered.id} (surname {delivered.surname}) is now {delivered.status}."


def _latest_in_review() -> str:
    """The id of the application in review that was submitted most recently."""
    in_review = [item for item in applications.list_all() if item.status == "in_review"]
    if not in_review:
        sys.exit(
            "No application is in review, so there is nothing to deliver a result to. "
            "Submit one first."
        )
    return max(in_review, key=lambda item: item.submitted_at).id


if __name__ == "__main__":
    print(main(sys.argv[1:]))
