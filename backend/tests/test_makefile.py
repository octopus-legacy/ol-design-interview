"""What `make setup` and `make dev` check before they start anything.

Each test runs make itself from the repo root. The only programs make can find
are stand-ins for uv and bun, which print what they were asked to run and stop.
So nothing is installed here and no server is started.
"""

from __future__ import annotations

import shutil
import socket
import subprocess
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]

pytestmark = pytest.mark.skipif(not shutil.which("make"), reason="make is not installed")


@pytest.fixture
def tools(tmp_path: Path) -> Path:
    """An empty folder for make to look for programs in."""
    folder = tmp_path / "tools"
    folder.mkdir()
    return folder


def stand_in(tools: Path, name: str) -> None:
    """Put a program in the folder that prints its own name and what it was given."""
    program = tools / name
    program.write_text(f'#!/bin/sh\necho "{name} $*"\n')
    program.chmod(0o755)


def run_make(tools: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    """Run make from the repo root. It can find only the programs in the folder."""
    return subprocess.run(
        [shutil.which("make"), "--no-print-directory", *arguments],
        cwd=REPO_ROOT,
        env={"PATH": str(tools)},
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
        # make dev ends by stopping everything in its own process group. Without
        # a group of its own, that would stop the tests too.
        start_new_session=True,
    )


def listening_on(family: socket.AddressFamily, address: str) -> socket.socket:
    """Something listening on a port that the machine chose."""
    listener = socket.socket(family, socket.SOCK_STREAM)
    listener.bind((address, 0))
    listener.listen()
    return listener


def port_of(listener: socket.socket) -> int:
    return listener.getsockname()[1]


@pytest.fixture
def taken_port() -> Iterator[int]:
    """A port that something on this machine is listening on."""
    with closing(listening_on(socket.AF_INET, "127.0.0.1")) as listener:
        yield port_of(listener)


@pytest.fixture
def free_port() -> int:
    """A port that nothing is listening on. It was taken a moment ago, and let go."""
    with closing(listening_on(socket.AF_INET, "127.0.0.1")) as listener:
        return port_of(listener)


# make setup


@pytest.mark.parametrize("installed", [(), ("uv",), ("bun",)])
def test_setup_stops_with_one_line_when_uv_or_bun_is_missing(
    tools: Path, installed: tuple[str, ...]
) -> None:
    for name in installed:
        stand_in(tools, name)

    result = run_make(tools, "setup")

    assert result.returncode != 0
    assert "Install uv and bun first. See Requirements in the README." in result.stderr
    assert "command not found" not in result.stderr
    # It stopped before it tried to install anything.
    assert result.stdout == ""


def test_setup_installs_when_uv_and_bun_are_there(tools: Path) -> None:
    stand_in(tools, "uv")
    stand_in(tools, "bun")

    result = run_make(tools, "setup")

    assert result.returncode == 0
    assert result.stderr == ""
    assert "uv sync" in result.stdout.splitlines()
    assert "bun install" in result.stdout.splitlines()
    assert "Setup complete." in result.stdout


# make dev


def assert_stopped_for(result: subprocess.CompletedProcess[str], *ports: int) -> None:
    """It named each port that is taken, said what to do, and started nothing."""
    assert result.returncode != 0
    for port in ports:
        assert f"Port {port} is taken." in result.stderr
    assert "make dev API_PORT=8101 WEB_PORT=5181" in result.stderr
    assert result.stdout == ""


def test_dev_stops_when_the_api_port_is_taken(tools: Path, taken_port: int, free_port: int) -> None:
    stand_in(tools, "uv")
    stand_in(tools, "bun")

    result = run_make(tools, "dev", f"API_PORT={taken_port}", f"WEB_PORT={free_port}")

    assert_stopped_for(result, taken_port)
    assert f"Port {free_port} is taken." not in result.stderr


def test_dev_stops_when_the_app_port_is_taken(tools: Path, taken_port: int, free_port: int) -> None:
    stand_in(tools, "uv")
    stand_in(tools, "bun")

    result = run_make(tools, "dev", f"API_PORT={free_port}", f"WEB_PORT={taken_port}")

    assert_stopped_for(result, taken_port)
    assert f"Port {free_port} is taken." not in result.stderr


def test_dev_names_both_ports_when_both_are_taken(tools: Path, taken_port: int) -> None:
    stand_in(tools, "uv")
    stand_in(tools, "bun")

    with closing(listening_on(socket.AF_INET, "127.0.0.1")) as other:
        result = run_make(tools, "dev", f"API_PORT={taken_port}", f"WEB_PORT={port_of(other)}")

        assert_stopped_for(result, taken_port, port_of(other))


def test_dev_sees_a_port_taken_on_the_other_kind_of_local_address(
    tools: Path, free_port: int
) -> None:
    """A dev server can listen on ::1 alone, which is localhost in IPv6."""
    stand_in(tools, "uv")
    stand_in(tools, "bun")
    try:
        listener = listening_on(socket.AF_INET6, "::1")
    except OSError:
        pytest.skip("This machine has no IPv6 on localhost")

    with closing(listener):
        result = run_make(tools, "dev", f"API_PORT={free_port}", f"WEB_PORT={port_of(listener)}")

        assert_stopped_for(result, port_of(listener))


def test_dev_starts_the_api_and_the_app_when_both_ports_are_free(
    tools: Path, free_port: int
) -> None:
    stand_in(tools, "uv")
    stand_in(tools, "bun")
    with closing(listening_on(socket.AF_INET, "127.0.0.1")) as listener:
        other_free_port = port_of(listener)

    result = run_make(tools, "dev", f"API_PORT={free_port}", f"WEB_PORT={other_free_port}")

    assert "is taken" not in result.stderr
    started = result.stdout.splitlines()
    assert f"uv run uvicorn app.main:app --reload --port {free_port}" in started
    assert "bun run dev" in started
