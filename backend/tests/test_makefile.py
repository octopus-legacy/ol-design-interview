"""What `make setup` and `make dev` check before they start anything, and how
`make dev` stops.

Each test runs make itself from the repo root. The only programs make can find
are stand-ins for uv and bun, which print what they were asked to run. So
nothing is installed here and no real server is started.
"""

from __future__ import annotations

import os
import pty
import shutil
import signal
import socket
import subprocess
import time
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager, suppress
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
        # A process group of its own, as a terminal gives it. make dev should stop
        # only the servers it started. If it ever stopped the group it was started
        # in, this would keep the tests out of that group.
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


# A free port for make dev.
#
# The only way to find a port that nothing is listening on is to take one and
# let it go. Another program can then take it before make looks at it, and on a
# busy machine that does happen. So no test holds on to a port that it found
# free. It asks for one with FREE. When make reports that port as taken, the
# run is made again with a fresh one.

FREE = None
TRIES = 5
TOO_BUSY = (
    f"make dev said {TRIES} times in a row that a port was taken, when nothing was "
    "listening on it a moment before. Either this machine is very busy, or make dev "
    "reports a free port as taken."
)


def a_free_port() -> int:
    """A port that nothing was listening on a moment ago. It was taken here, and let go."""
    with closing(listening_on(socket.AF_INET, "127.0.0.1")) as listener:
        return port_of(listener)


class Ports:
    """The two ports for one run of make dev. One given as FREE is found here."""

    def __init__(self, api: int | None, web: int | None) -> None:
        self.api = a_free_port() if api is FREE else api
        self.web = a_free_port() if web is FREE else web
        self._found_free = [
            port for port, given in ((self.api, api), (self.web, web)) if given is FREE
        ]

    @property
    def arguments(self) -> list[str]:
        return [f"API_PORT={self.api}", f"WEB_PORT={self.web}"]

    def lost_one(self, stderr: str) -> bool:
        """Whether make reported a port as taken that was free when it was found."""
        return any(f"Port {port} is taken." in stderr for port in self._found_free)


def run_dev(
    tools: Path, api_port: int | None, web_port: int | None
) -> subprocess.CompletedProcess[str]:
    """Run make dev to its end. A port given as FREE is one that nothing is listening on."""
    for _ in range(TRIES):
        ports = Ports(api_port, web_port)
        result = run_make(tools, "dev", *ports.arguments)
        if not ports.lost_one(result.stderr):
            return result
    pytest.fail(TOO_BUSY)


# make setup


@pytest.mark.parametrize("installed", [(), ("uv",), ("bun",)])
def test_setup_stops_with_one_line_when_uv_or_bun_is_missing(
    tools: Path, installed: tuple[str, ...]
) -> None:
    for name in installed:
        stand_in(tools, name)

    result = run_make(tools, "setup")

    assert result.returncode != 0
    assert "Install uv and bun first. See \"Get it running\" in the README." in result.stderr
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
    """It named each port that is taken and no other, said what to do, and started nothing."""
    assert result.returncode != 0
    for port in ports:
        assert f"Port {port} is taken." in result.stderr
    assert result.stderr.count(" is taken.") == len(ports)
    assert "make dev API_PORT=8101 WEB_PORT=5181" in result.stderr
    assert result.stdout == ""


def test_dev_stops_when_the_api_port_is_taken(tools: Path, taken_port: int) -> None:
    stand_in(tools, "uv")
    stand_in(tools, "bun")

    result = run_dev(tools, api_port=taken_port, web_port=FREE)

    assert_stopped_for(result, taken_port)


def test_dev_stops_when_the_app_port_is_taken(tools: Path, taken_port: int) -> None:
    stand_in(tools, "uv")
    stand_in(tools, "bun")

    result = run_dev(tools, api_port=FREE, web_port=taken_port)

    assert_stopped_for(result, taken_port)


def test_dev_names_both_ports_when_both_are_taken(tools: Path, taken_port: int) -> None:
    stand_in(tools, "uv")
    stand_in(tools, "bun")

    with closing(listening_on(socket.AF_INET, "127.0.0.1")) as other:
        result = run_dev(tools, api_port=taken_port, web_port=port_of(other))

        assert_stopped_for(result, taken_port, port_of(other))


def test_dev_sees_a_port_taken_on_the_other_kind_of_local_address(tools: Path) -> None:
    """A dev server can listen on ::1 alone, which is localhost in IPv6."""
    stand_in(tools, "uv")
    stand_in(tools, "bun")
    try:
        listener = listening_on(socket.AF_INET6, "::1")
    except OSError:
        pytest.skip("This machine has no IPv6 on localhost")

    with closing(listener):
        result = run_dev(tools, api_port=FREE, web_port=port_of(listener))

        assert_stopped_for(result, port_of(listener))


# Once both ports are free, make dev starts the API and the app and leaves them
# running. The stand-ins below stay running too, as a server does, until a test
# stops one of them or stops make.


def server_stand_in(tools: Path, name: str) -> None:
    """Put a program in the folder that prints what it was given and then stays running.

    It starts a child of its own, as both real servers do, and that child
    outlives it. In files beside it, it notes whether it was given a terminal
    to read, then the child's process id and its own. It stops by itself when
    one more file appears there, with the exit status that the file holds.
    """
    program = tools / name
    program.write_text(
        "#!/bin/sh\n"
        f'echo "{name} $*"\n'
        'if [ -t 0 ]; then echo yes; else echo no; fi > "$0.given_a_terminal"\n'
        "/bin/sleep 600 > /dev/null 2>&1 &\n"
        'echo $! > "$0.child.pid"\n'
        'echo $$ > "$0.pid"\n'
        'while [ ! -e "$0.stop" ]; do /bin/sleep 0.1; done\n'
        'read status < "$0.stop"\n'
        'exit "$status"\n'
    )
    program.chmod(0o755)


def stop_stand_in(tools: Path, name: str, status: int) -> None:
    """Make the stand-in exit by itself with this status, as a server that stops or fails does."""
    ready = tools / f"{name}.stopping"
    ready.write_text(f"{status}\n")
    # Put in place whole, so the stand-in never reads a file that is half written.
    ready.replace(tools / f"{name}.stop")


def noted_pid(tools: Path, name: str) -> int | None:
    """The process id that was noted in the folder under this name, if one was."""
    try:
        return int((tools / f"{name}.pid").read_text())
    except (FileNotFoundError, ValueError):
        return None


def is_running(tools: Path, name: str) -> bool:
    """Whether the process that noted its id under this name is still there."""
    pid = noted_pid(tools, name)
    if pid is None:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def eventually(condition: Callable[[], bool], seconds: float = 10) -> bool:
    """True as soon as the condition holds. False if it still does not after this long."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.05)
    return condition()


# The two stand-in servers, and the child that each one starts.
STARTED_BY_DEV = ("uv", "uv.child", "bun", "bun.child")


def left_running(tools: Path) -> list[str]:
    """Which of the stand-in servers and their children are still there."""
    return [name for name in STARTED_BY_DEV if is_running(tools, name)]


def nothing_is_left_running(tools: Path) -> bool:
    """Whether both stand-in servers and both of their children have gone, given a moment."""
    return eventually(lambda: not left_running(tools))


# make dev is not always started from a terminal. A coding agent's shell, an
# editor task or a script can start it as one child among others, in a process
# group that it shares with them. The script below stands in for one of those.


def parent_stand_in(tools: Path) -> Path:
    """Put a script in the folder that starts make dev as one child among others.

    It starts another child first and notes that child's process id in a file
    beside it. Then it runs the command it was given, which is make dev, with
    no process group of its own. When that ends, the script notes the exit
    status in a second file and carries on running.
    """
    program = tools / "parent"
    program.write_text(
        "#!/bin/sh\n"
        "/bin/sleep 600 > /dev/null 2>&1 &\n"
        'echo $! > "$0.child.pid"\n'
        '"$@"\n'
        'echo $? > "$0.status"\n'
        "wait\n"
    )
    program.chmod(0o755)
    return program


def status_noted_by_parent(tools: Path) -> str | None:
    """The exit status of make dev, once the parent script has noted it."""
    try:
        return (tools / "parent.status").read_text().strip() or None
    except FileNotFoundError:
        return None


def make_has_ended(tools: Path, started: subprocess.Popen[str]) -> bool:
    """Whether make dev has ended. It is the process the test started, or a child of the parent."""
    return started.poll() is not None or status_noted_by_parent(tools) is not None


def stop_everything(tools: Path, started: subprocess.Popen[str]) -> None:
    """Leave nothing running, whatever a test found.

    Everything in the group of the process that the test started is stopped.
    So is everything in the group of each stand-in server and of each child of
    one, wherever make dev put them.
    """
    # The process that the test started leads its group, so its id is the group's.
    groups = {started.pid}
    for name in STARTED_BY_DEV:
        pid = noted_pid(tools, name)
        if pid is not None:
            with suppress(ProcessLookupError):
                groups.add(os.getpgid(pid))
    # The tests are in none of these groups. Taking their own group out makes sure of it.
    for group in groups - {os.getpgrp()}:
        with suppress(ProcessLookupError, PermissionError):
            os.killpg(group, signal.SIGKILL)


@contextmanager
def dev_running(
    tools: Path, started_by_a_parent: bool = False, stdin: int | None = None
) -> Iterator[tuple[subprocess.Popen[str], Ports]]:
    """make dev on two free ports, with a stand-in server for uv and one for bun, both started.

    The process given back is make. When a parent starts make dev, it is the
    parent script, and make is one of its children. stdin is what make dev is
    given to read, which is nothing unless a test gives it a terminal.
    """
    server_stand_in(tools, "uv")
    server_stand_in(tools, "bun")
    command = [shutil.which("make"), "--no-print-directory", "dev"]
    if started_by_a_parent:
        command = [str(parent_stand_in(tools)), *command]
    for _ in range(TRIES):
        ports = Ports(FREE, FREE)
        (tools / "parent.status").unlink(missing_ok=True)
        with subprocess.Popen(
            [*command, *ports.arguments],
            cwd=REPO_ROOT,
            env={"PATH": str(tools)},
            stdin=subprocess.DEVNULL if stdin is None else stdin,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            # A group of its own, as a terminal gives it. See run_make. A parent
            # script gets the group, and make dev shares it.
            start_new_session=True,
        ) as process:
            try:
                eventually(
                    lambda process=process: (
                        make_has_ended(tools, process)
                        or (is_running(tools, "uv") and is_running(tools, "bun"))
                    )
                )
                if make_has_ended(tools, process):
                    # A parent script carries on after make, so it is stopped first.
                    stop_everything(tools, process)
                    _, stderr = process.communicate(timeout=10)
                    if ports.lost_one(stderr):
                        continue
                    pytest.fail(f"make dev stopped before both servers had started.\n{stderr}")
                assert is_running(tools, "uv") and is_running(tools, "bun")
                yield process, ports
                return
            finally:
                stop_everything(tools, process)
    pytest.fail(TOO_BUSY)


def test_dev_starts_the_api_and_the_app_when_both_ports_are_free(tools: Path) -> None:
    with dev_running(tools) as (dev, ports):
        # Ctrl-C in a terminal goes to make and to the shell it runs the recipe in.
        # The servers are in a group of their own, so it does not reach them.
        os.killpg(dev.pid, signal.SIGINT)
        stdout, stderr = dev.communicate(timeout=10)

    assert "is taken" not in stderr
    started = stdout.splitlines()
    assert f"uv run uvicorn app.main:app --reload --port {ports.api}" in started
    assert "bun run dev" in started


def test_dev_stops_the_api_and_the_app_on_ctrl_c(tools: Path) -> None:
    with dev_running(tools) as (dev, _):
        os.killpg(dev.pid, signal.SIGINT)

        _, stderr = dev.communicate(timeout=10)
        assert eventually(lambda: not is_running(tools, "uv") and not is_running(tools, "bun"))
        assert nothing_is_left_running(tools), left_running(tools)
        # Neither server stopped by itself, so nothing says that one did.
        assert "has stopped" not in stderr


def test_dev_stops_the_api_and_the_app_when_make_is_told_to_stop(tools: Path) -> None:
    """kill sends TERM to make alone, and so does a tool that stops what it started."""
    with dev_running(tools) as (dev, _):
        os.kill(dev.pid, signal.SIGTERM)

        _, stderr = dev.communicate(timeout=10)
        assert nothing_is_left_running(tools), left_running(tools)
        assert "has stopped" not in stderr


@pytest.mark.parametrize("sent", [signal.SIGHUP, signal.SIGQUIT], ids=["HUP", "QUIT"])
def test_dev_stops_the_api_and_the_app_on_the_other_signals_a_terminal_sends(
    tools: Path, sent: signal.Signals
) -> None:
    """A terminal sends HUP when it closes, and QUIT on Ctrl-\\.

    Like Ctrl-C, each goes to make and to the shell it runs the recipe in. It
    does not reach the servers, which are in a group of their own.
    """
    with dev_running(tools) as (dev, _):
        os.killpg(dev.pid, sent)

        _, stderr = dev.communicate(timeout=10)
        assert nothing_is_left_running(tools), left_running(tools)
        assert "has stopped" not in stderr


def test_dev_gives_neither_server_the_terminal_to_read(tools: Path) -> None:
    """The servers run in the background of the terminal that make dev was started in.

    A terminal stops a program in the background as soon as it reads from the
    terminal. The app's dev server reads its keyboard shortcuts from one when
    it is given one, so a key pressed in the terminal would stop both servers.
    """
    keyboard, terminal = pty.openpty()
    try:
        with dev_running(tools, stdin=terminal):
            given_a_terminal = {
                name: (tools / f"{name}.given_a_terminal").read_text().strip()
                for name in ("uv", "bun")
            }
    finally:
        os.close(keyboard)
        os.close(terminal)

    assert given_a_terminal == {"uv": "no", "bun": "no"}


@pytest.mark.parametrize("status", [0, 1])
@pytest.mark.parametrize(
    ("stopped", "other", "says"),
    [
        ("uv", "bun", "The API has stopped, so make dev is stopping the app too."),
        ("bun", "uv", "The app has stopped, so make dev is stopping the API too."),
    ],
)
def test_dev_stops_the_other_server_when_one_of_the_two_exits(
    tools: Path, stopped: str, other: str, says: str, status: int
) -> None:
    """Left running by itself, the app would have no API to call, or the API no app."""
    with dev_running(tools) as (dev, _):
        stop_stand_in(tools, stopped, status)

        _, stderr = dev.communicate(timeout=10)
        assert dev.returncode != 0
        assert eventually(lambda: not is_running(tools, other))
        # The child of the server that exited by itself is stopped as well.
        assert nothing_is_left_running(tools), left_running(tools)
        assert says in stderr.splitlines()


@pytest.mark.parametrize(
    ("stopped", "says"),
    [
        ("uv", "The API has stopped, so make dev is stopping the app too."),
        ("bun", "The app has stopped, so make dev is stopping the API too."),
    ],
)
def test_dev_stops_only_what_it_started_when_one_of_the_two_exits(
    tools: Path, stopped: str, says: str
) -> None:
    """Whatever started make dev, and anything else that it started, carries on."""
    with dev_running(tools, started_by_a_parent=True) as (parent, _):
        stop_stand_in(tools, stopped, 1)

        assert eventually(lambda: make_has_ended(tools, parent))
        assert parent.poll() is None, "make dev stopped the script that started it."
        assert is_running(tools, "parent.child"), "make dev stopped another child of that script."
        assert status_noted_by_parent(tools) != "0"
        assert nothing_is_left_running(tools), left_running(tools)

        stop_everything(tools, parent)
        _, stderr = parent.communicate(timeout=10)
        assert says in stderr.splitlines()
