"""The script behind `make result`, which delivers a result without going through the API.

It runs in a process of its own, as it does from the Makefile, so it uses the real
clock. No server is running in any of these tests.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.conftest import FakeClock, check_statuses, deliver, start, submitted, take_to, url

BACKEND = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND.parent
OUTCOMES = ["approved", "declined", "more_info_needed"]
# The two variables that `make result` takes on its command line.
FROM_MAKE = ("OUTCOME", "APP")

needs_make = pytest.mark.skipif(
    not (shutil.which("make") and shutil.which("uv")), reason="make and uv are not installed"
)


def run_result(path: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    """Run the script the way `make result` does, against a temporary file."""
    return subprocess.run(
        [sys.executable, "scripts/result.py", *arguments],
        cwd=BACKEND,
        env={**os.environ, "APP_DB": str(path)},
        capture_output=True,
        text=True,
        check=False,
    )


def run_make_result(
    path: Path, *variables: str, shell: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    """Run `make result` itself from the repo root, against a temporary file.

    The variables are given on the command line, as in `make result OUTCOME=approved`.
    `shell` is what the shell has set in its environment before make runs.
    """
    # Whatever the shell running the tests has set for these two is left behind.
    inherited = {name: value for name, value in os.environ.items() if name not in FROM_MAKE}
    return subprocess.run(
        ["make", "--no-print-directory", "result", *variables],
        cwd=REPO_ROOT,
        env={**inherited, **(shell or {}), "APP_DB": str(path)},
        capture_output=True,
        text=True,
        check=False,
    )


def assert_refused(result: subprocess.CompletedProcess[str], *mentions: str) -> None:
    """It stopped with one plain line that says why, and no traceback."""
    assert result.returncode != 0
    assert result.stdout == ""
    assert len(result.stderr.strip().splitlines()) == 1
    assert "Traceback" not in result.stderr
    for mention in mentions:
        assert mention in result.stderr


def waiting(client: TestClient, surname: str = "Arkwright") -> dict:
    """An application in review. With this surname no result arrives by itself."""
    return submitted(client, start(client, surname=surname))


# With APP


@pytest.mark.parametrize("outcome", OUTCOMES)
def test_it_delivers_a_result_to_the_application_named(
    client: TestClient, db_path: Path, outcome: str
) -> None:
    application = waiting(client)
    other = waiting(client)

    result = run_result(db_path, outcome, application["id"])

    assert result.returncode == 0
    assert result.stderr == ""
    # One plain line that says what it did.
    [line] = result.stdout.splitlines()
    assert application["id"] in line
    assert outcome in line
    delivered = client.get(url(application)).json()
    assert delivered["status"] == outcome
    assert delivered["decision"]["outcome"] == outcome
    assert client.get(url(other)).json() == other


def test_the_result_is_the_one_the_api_would_have_delivered(
    client: TestClient, db_path: Path
) -> None:
    by_script, by_api = waiting(client), waiting(client)

    run_result(db_path, "more_info_needed", by_script["id"])
    deliver(client, by_api, "more_info_needed")

    script_result = client.get(url(by_script)).json()
    api_result = client.get(url(by_api)).json()
    assert check_statuses(script_result) == check_statuses(api_result)
    assert script_result["decision"]["requests"] == api_result["decision"]["requests"]
    assert script_result["decision"]["decided_at"] == script_result["updated_at"]


def test_a_result_delivered_by_the_script_stays(client: TestClient, db_path: Path) -> None:
    application = waiting(client)

    run_result(db_path, "declined", application["id"])

    declined = client.get(url(application)).json()
    assert client.get(url(application)).json() == declined
    assert client.patch(url(application), json={"surname": "Okoro"}).status_code == 409
    assert run_result(db_path, "approved", application["id"]).returncode != 0
    assert client.get(url(application)).json() == declined


# With no APP


def test_with_no_app_it_uses_the_application_submitted_most_recently(
    client: TestClient, db_path: Path, fake_clock: FakeClock
) -> None:
    # Started first and submitted last.
    last_submitted = start(client, surname="Arkwright")
    fake_clock.advance(1)
    first_submitted = waiting(client, surname="Okoro")
    fake_clock.advance(1)
    submitted(client, last_submitted)
    fake_clock.advance(1)
    start(client, surname="Marlowe")

    result = run_result(db_path, "approved")

    assert result.returncode == 0
    [line] = result.stdout.splitlines()
    assert last_submitted["id"] in line
    assert client.get(url(last_submitted)).json()["status"] == "approved"
    assert client.get(url(first_submitted)).json()["status"] == "in_review"


def test_with_no_app_it_passes_over_applications_that_are_not_in_review(
    client: TestClient, db_path: Path, fake_clock: FakeClock
) -> None:
    in_review = waiting(client)
    # Each of these was submitted later, and none is in review any more.
    for status in ("approved", "declined", "more_info_needed"):
        fake_clock.advance(1)
        take_to(client, start(client, surname="Okoro"), status)

    result = run_result(db_path, "declined")

    assert result.returncode == 0
    assert in_review["id"] in result.stdout
    assert client.get(url(in_review)).json()["status"] == "declined"


def test_an_empty_app_is_the_same_as_none(client: TestClient, db_path: Path) -> None:
    """`make result OUTCOME=approved` passes an empty APP."""
    application = waiting(client)

    result = run_result(db_path, "approved", "")

    assert result.returncode == 0
    assert client.get(url(application)).json()["status"] == "approved"


# Each way it can fail


@pytest.mark.parametrize("arguments", [(), ("",), ("", "")])
def test_it_needs_an_outcome(client: TestClient, db_path: Path, arguments: tuple[str, ...]) -> None:
    application = waiting(client)

    result = run_result(db_path, *arguments)

    assert_refused(result, "OUTCOME", *OUTCOMES)
    assert client.get(url(application)).json() == application


@pytest.mark.parametrize("outcome", ["maybe", "Approved", "in_review", "draft", "pass"])
def test_the_outcome_has_to_be_one_of_the_three(
    client: TestClient, db_path: Path, outcome: str
) -> None:
    application = waiting(client)

    for arguments in ((outcome,), (outcome, application["id"])):
        result = run_result(db_path, *arguments)

        assert_refused(result, outcome, *OUTCOMES)
    assert client.get(url(application)).json() == application


def test_an_unknown_app_is_refused(client: TestClient, db_path: Path) -> None:
    application = waiting(client)

    result = run_result(db_path, "approved", "app_missing")

    assert_refused(result, "app_missing")
    assert client.get(url(application)).json() == application


@pytest.mark.parametrize("status", ["draft", "more_info_needed", "approved", "declined"])
def test_an_app_that_is_not_in_review_is_refused(
    client: TestClient, db_path: Path, status: str
) -> None:
    application = start(client, surname="Arkwright")
    before = take_to(client, application, status)

    result = run_result(db_path, "approved", application["id"])

    assert_refused(result, application["id"], status)
    assert client.get(url(application)).json() == before


def test_with_no_app_and_nothing_in_review_it_is_refused(client: TestClient, db_path: Path) -> None:
    draft = start(client, surname="Arkwright")
    decided = take_to(client, start(client, surname="Okoro"), "approved")

    result = run_result(db_path, "declined")

    assert_refused(result, "in review")
    assert client.get(url(draft)).json() == draft
    assert client.get(url(decided)).json() == decided


def test_with_no_app_and_an_empty_database_it_is_refused(db_path: Path) -> None:
    result = run_result(db_path, "approved")

    assert_refused(result, "in review")


def test_an_application_the_clock_has_already_decided_is_not_in_review(
    client: TestClient, db_path: Path, fake_clock: FakeClock
) -> None:
    """Submitted in March 2026 by the test's clock. By the real clock its result is long due."""
    application = waiting(client, surname="pass")

    result = run_result(db_path, "declined")

    assert_refused(result, "in review")
    fake_clock.advance(6)
    assert client.get(url(application)).json()["status"] == "approved"


def test_too_many_arguments_are_refused(client: TestClient, db_path: Path) -> None:
    application = waiting(client)

    result = run_result(db_path, "approved", application["id"], "declined")

    assert_refused(result, "OUTCOME")
    assert client.get(url(application)).json() == application


# Through the Makefile


@needs_make
def test_make_result_with_app(client: TestClient, db_path: Path) -> None:
    application = waiting(client)
    other = waiting(client)

    result = run_make_result(db_path, "OUTCOME=more_info_needed", f"APP={application['id']}")

    assert result.returncode == 0
    # One plain line, with nothing from make around it.
    [line] = result.stdout.splitlines()
    assert application["id"] in line
    assert client.get(url(application)).json()["status"] == "more_info_needed"
    assert client.get(url(other)).json() == other


@needs_make
def test_make_result_with_no_app(client: TestClient, db_path: Path) -> None:
    application = waiting(client)

    result = run_make_result(db_path, "OUTCOME=approved")

    assert result.returncode == 0
    assert application["id"] in result.stdout
    assert client.get(url(application)).json()["status"] == "approved"


@needs_make
@pytest.mark.parametrize(
    ("variables", "mention"),
    [
        ((), "OUTCOME"),
        (("OUTCOME=maybe",), "maybe"),
        (("OUTCOME=approved", "APP=app_missing"), "app_missing"),
    ],
)
def test_make_result_fails_when_the_script_does(
    client: TestClient, db_path: Path, variables: tuple[str, ...], mention: str
) -> None:
    application = waiting(client)

    result = run_make_result(db_path, *variables)

    assert result.returncode != 0
    assert mention in result.stderr
    assert client.get(url(application)).json() == application


# OUTCOME and APP count only on the command line. Some shells set a variable
# named APP for their own use, and make would otherwise read it as the id.


def assert_passed_over(result: subprocess.CompletedProcess[str], *names: str) -> None:
    """One line on stderr names each variable that was ignored and says where to put it."""
    [line] = [line for line in result.stderr.splitlines() if "command line" in line]
    for name in FROM_MAKE:
        assert (name in line.split("Pass")[0]) == (name in names)
    assert "make result OUTCOME=" in line


@needs_make
@pytest.mark.parametrize("from_the_shell", ["Terminal", "app_missing", "the id of another"])
def test_make_result_passes_over_an_app_that_the_shell_set(
    client: TestClient, db_path: Path, fake_clock: FakeClock, from_the_shell: str
) -> None:
    other = waiting(client)
    fake_clock.advance(1)
    latest = waiting(client, surname="Okoro")
    if from_the_shell == "the id of another":
        from_the_shell = other["id"]

    result = run_make_result(db_path, "OUTCOME=approved", shell={"APP": from_the_shell})

    assert result.returncode == 0
    # With no APP on the command line, it goes to the one submitted most recently.
    [line] = result.stdout.splitlines()
    assert latest["id"] in line
    assert client.get(url(latest)).json()["status"] == "approved"
    assert client.get(url(other)).json() == other
    assert_passed_over(result, "APP")
    assert len(result.stderr.splitlines()) == 1
    # The line names the variable. It does not repeat what the shell had in it.
    assert from_the_shell not in result.stderr


@needs_make
def test_make_result_passes_over_an_outcome_that_the_shell_set(
    client: TestClient, db_path: Path
) -> None:
    application = waiting(client)

    result = run_make_result(db_path, shell={"OUTCOME": "approved"})

    assert result.returncode != 0
    assert result.stdout == ""
    assert_passed_over(result, "OUTCOME")
    assert "OUTCOME is missing" in result.stderr
    assert client.get(url(application)).json() == application


@needs_make
def test_make_result_says_so_in_one_line_when_the_shell_set_both(
    client: TestClient, db_path: Path
) -> None:
    application = waiting(client)

    result = run_make_result(db_path, shell={"OUTCOME": "approved", "APP": application["id"]})

    assert result.returncode != 0
    assert_passed_over(result, "OUTCOME", "APP")
    assert client.get(url(application)).json() == application


@needs_make
def test_make_result_takes_the_command_line_whatever_the_shell_set(
    client: TestClient, db_path: Path, fake_clock: FakeClock
) -> None:
    application = waiting(client)
    fake_clock.advance(1)
    other = waiting(client, surname="Okoro")

    result = run_make_result(
        db_path,
        "OUTCOME=more_info_needed",
        f"APP={application['id']}",
        shell={"OUTCOME": "declined", "APP": other["id"]},
    )

    assert result.returncode == 0
    assert result.stderr == ""
    [line] = result.stdout.splitlines()
    assert application["id"] in line
    assert client.get(url(application)).json()["status"] == "more_info_needed"
    assert client.get(url(other)).json() == other
