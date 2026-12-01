"""The review that follows a submit: the checks, the decision and the account.

The surname decides the result, ignoring capitals and the spaces around it:

    pass            approved
    fail            declined
    info            more_info_needed
    anything else   no result arrives by itself, and the status stays in_review

Nothing runs in the background. The result and the time it is due are saved when
the application is submitted. Everything here is worked out from what was saved
and the clock, so it comes out the same however often it is read.
"""

from __future__ import annotations

import sqlite3
import zlib
from datetime import datetime

from app import clock
from app.models import (
    Account,
    ApprovedDecision,
    Check,
    Decision,
    DeclinedDecision,
    DocumentRequest,
    MoreInfoNeededDecision,
    Outcome,
)

SURNAMES: dict[str, Outcome] = {
    "pass": "approved",
    "fail": "declined",
    "info": "more_info_needed",
}

# What the identity, address and screening checks become on the way to each
# result. With no result on the way, the screening check never settles.
CHECKS: dict[Outcome | None, tuple[str, str, str]] = {
    "approved": ("passed", "passed", "passed"),
    "declined": ("passed", "passed", "failed"),
    "more_info_needed": ("passed", "needs_attention", "passed"),
    None: ("passed", "passed", "pending"),
}

DECLINED_MESSAGE = (
    "The screening check failed, so the application was declined. "
    "This is final and nothing about the application can change."
)
ADDRESS_REQUEST = DocumentRequest(
    document_kind="any_kind",
    reason_code="address_not_confirmed",
    message=(
        "The address check could not confirm the address. Upload a new document, "
        "then submit again. Any upload that is accepted answers this, whatever its kind."
    ),
)

# Invented, and plainly so. No real bank uses the sort code 00-00-00.
ACCOUNT_NAME = "Example Current Account"
SORT_CODE = "00-00-00"


def outcome_for(surname: str) -> Outcome | None:
    """The result this surname leads to, or None if it leads to none."""
    return SURNAMES.get(surname.strip().lower())


def due_at(submitted_at: datetime) -> datetime:
    """When the result of a submit is due. The delay is read at each submit."""
    return clock.after_delay(submitted_at, "RESULT_DELAY_SECONDS", default="6")


def checks(row: sqlite3.Row) -> list[Check]:
    """The three checks. There are none until the application is submitted."""
    if row["submitted_at"] is None:
        return []
    if row["status"] == "in_review":
        identity, address, screening = _checks_so_far(row)
    else:
        identity, address, screening = CHECKS[row["status"]]
    return [
        Check(name="identity", status=identity),
        Check(name="address", status=address),
        Check(name="screening", status=screening),
    ]


def _checks_so_far(row: sqlite3.Row) -> tuple[str, str, str]:
    """The checks while in review, when only the clock has moved since the submit.

    The identity check settles a third of the way to the time the result is due,
    and the address check two thirds. The screening check settles with the
    result, which ends the review, so here it is always pending.
    """
    submitted_at = datetime.fromisoformat(row["submitted_at"])
    third = (datetime.fromisoformat(row["result_due_at"]) - submitted_at) / 3
    identity, address, _ = CHECKS[row["planned_outcome"]]
    now = clock.now()
    return (
        identity if now >= submitted_at + third else "pending",
        address if now >= submitted_at + 2 * third else "pending",
        "pending",
    )


def decision(row: sqlite3.Row) -> Decision | None:
    """The result, once one has arrived."""
    status, decided_at = row["status"], row["decided_at"]
    if status == "approved":
        return ApprovedDecision(outcome=status, decided_at=decided_at)
    if status == "declined":
        return DeclinedDecision(outcome=status, decided_at=decided_at, message=DECLINED_MESSAGE)
    if status == "more_info_needed":
        return MoreInfoNeededDecision(
            outcome=status, decided_at=decided_at, requests=[ADDRESS_REQUEST]
        )
    return None


def account(row: sqlite3.Row) -> Account | None:
    """The account an approved application gets.

    The number is worked out from the application's id, so it is the same on
    every read without being saved anywhere.
    """
    if row["status"] != "approved":
        return None
    number = zlib.crc32(row["id"].encode()) % 10**8
    return Account(account_name=ACCOUNT_NAME, sort_code=SORT_CODE, account_number=f"{number:08d}")
