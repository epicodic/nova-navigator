"""Tests for SshPtyBackend."""

from __future__ import annotations

import asyncio
import threading
import time
from collections.abc import Callable, Generator
from pathlib import Path
from typing import Any, ClassVar, cast
from unittest.mock import MagicMock

import paramiko
import pytest
from paramiko.common import MSG_CHANNEL_FAILURE, MSG_CHANNEL_SUCCESS

from nova_navigator.terminal import ssh_pty_backend
from nova_navigator.terminal.pty_backend import LocalPtyBackend
from nova_navigator.terminal.ssh_pty_backend import SshPtyBackend
from nova_navigator.terminal.terminal import Terminal
from tests._utils.stub_ssh_server import StubSSHServer


@pytest.fixture
def ssh_backend(tmp_path: Path) -> Generator[tuple[SshPtyBackend, StubSSHServer], None, None]:
    server = StubSSHServer(root_dir=tmp_path)
    server.start()
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.RejectPolicy())
    client.get_host_keys().add(
        f"[{server.host}]:{server.port}",
        server.host_key.get_name(),
        server.host_key,
    )
    temp_key = paramiko.RSAKey.generate(bits=1024)
    client.connect("127.0.0.1", port=server.port, username="test", pkey=temp_key, look_for_keys=False, allow_agent=False)
    backend = SshPtyBackend(ssh_client=client)
    try:
        yield backend, server
    finally:
        backend.teardown()
        client.close()
        server.stop()


def test_open_creates_channel(
    ssh_backend: tuple[SshPtyBackend, StubSSHServer],
) -> None:
    backend, _ = ssh_backend
    backend.open("/bin/sh", rows=24, cols=80)
    assert backend._channel is not None


def test_teardown_closes_channel(
    ssh_backend: tuple[SshPtyBackend, StubSSHServer],
) -> None:
    backend, _ = ssh_backend
    backend.open("/bin/sh", rows=24, cols=80)
    backend.teardown()
    assert backend._channel is None


def test_teardown_is_idempotent(
    ssh_backend: tuple[SshPtyBackend, StubSSHServer],
) -> None:
    backend, _ = ssh_backend
    backend.open("/bin/sh", rows=24, cols=80)
    backend.teardown()
    backend.teardown()  # must not raise


@pytest.mark.asyncio
async def test_attach_readers_posts_stdout_to_recv_queue(
    ssh_backend: tuple[SshPtyBackend, StubSSHServer],
) -> None:
    backend, _ = ssh_backend
    backend.open("/bin/sh", rows=24, cols=80)
    loop = asyncio.get_running_loop()
    recv_queue: asyncio.Queue[list[object]] = asyncio.Queue()
    backend.attach_readers(loop, recv_queue)

    await asyncio.sleep(0.3)  # let shell initialise

    # Drain startup noise
    while not recv_queue.empty():
        recv_queue.get_nowait()

    backend.write(b"echo SSH_MARKER_42\n")

    found = False
    for _ in range(60):
        await asyncio.sleep(0.05)
        while not recv_queue.empty():
            msg = recv_queue.get_nowait()
            if msg[0] == "stdout" and "SSH_MARKER_42" in str(msg[1]):
                found = True
                break
        if found:
            break

    backend.detach_readers()
    assert found, "Expected stdout containing SSH_MARKER_42 in recv_queue"


@pytest.mark.asyncio
async def test_detach_readers_does_not_post_disconnect(
    ssh_backend: tuple[SshPtyBackend, StubSSHServer],
) -> None:
    """Intentional stop must not generate a spurious disconnect message."""
    backend, _ = ssh_backend
    backend.open("/bin/sh", rows=24, cols=80)
    loop = asyncio.get_running_loop()
    recv_queue: asyncio.Queue[list[object]] = asyncio.Queue()
    backend.attach_readers(loop, recv_queue)
    await asyncio.sleep(0.3)

    backend.detach_readers()
    await asyncio.sleep(0.1)

    messages = []
    while not recv_queue.empty():
        messages.append(recv_queue.get_nowait())

    disconnect_msgs = [m for m in messages if m[0] == "disconnect"]
    assert disconnect_msgs == [], f"Unexpected disconnect messages: {disconnect_msgs}"


def _wait_for(condition: Callable[[], bool], what: str) -> None:
    deadline = time.monotonic() + 5.0
    while not condition():
        assert time.monotonic() < deadline, f"paramiko changed: {what}"
        time.sleep(0.005)


def test_paramiko_routes_the_replies_of_a_refused_request_to_the_backend(
    ssh_backend: tuple[SshPtyBackend, StubSSHServer],
) -> None:
    """The private paramiko members that the backend's requests depend on, against a real ``Transport``.

    The server refuses the request, as OpenSSH does.  paramiko's own handler would close the shell's channel.
    """
    backend, _ = ssh_backend
    backend.open("/bin/sh", rows=24, cols=80)  # makes the first request
    channel = backend._channel
    assert channel is not None

    for number in (1, 2):
        if number > 1:
            backend._ask(channel)
        _wait_for(lambda number=number: backend._requests.answered == number, f"reply {number} did not reach the backend")
        assert not channel.closed, "paramiko changed: a refused request closed the channel"

    # A channel request of another kind on another channel is still answered to paramiko itself.
    transport = channel.get_transport()
    other = transport.open_session(timeout=5)
    other.get_pty()  # raises or hangs if its reply does not arrive
    assert backend._requests.answered == 2
    assert not other.closed


# ---------------------------------------------------------------------------
# hidden_write_ready, without a server
# ---------------------------------------------------------------------------

_PROMPT_REPORT = b"\x1b]7;panel=mark,pid=1;file:///start\x07"
_MARKER = b"\x1b]7;panel=prompt;\x07"
_START_REPORT = b"\x1b]7;panel=busy;\x07"


class _FakeTransport:
    """Records the requests on the shell's channel; the server answers them when the test says so."""

    _channel_handler_table: ClassVar = cast("Any", paramiko.Transport)._channel_handler_table

    def __init__(self) -> None:
        self.active = True
        self.requests = 0
        self.unanswered = 0
        self.answers = True
        self.failure: Exception | None = None
        self.clear_to_send = threading.Event()
        self.clear_to_send.set()
        self.channel = _FakeChannel(self)

    def is_active(self) -> bool:
        return self.active

    def open_session(self) -> _FakeChannel:
        return self.channel

    def _send_user_message(self, _message: paramiko.Message) -> None:
        if self.failure is not None:
            raise self.failure
        self.requests += 1
        self.unanswered += 1
        if self.answers:
            self.answer()

    def answer(self) -> None:
        """The server answers every request it has, in the order they were made."""
        handle = self._channel_handler_table[MSG_CHANNEL_FAILURE]
        while self.unanswered:
            self.unanswered -= 1
            handle(cast("paramiko.Channel", self.channel), paramiko.Message())


class _FakeChannel:
    remote_chanid = 7

    def __init__(self, transport: _FakeTransport) -> None:
        self.transport = transport
        self.closed = False

    def get_transport(self) -> paramiko.Transport:
        return cast("paramiko.Transport", self.transport)

    def get_pty(self, **_kwargs: object) -> None:
        pass

    def invoke_shell(self) -> None:
        pass

    def send(self, _data: bytes) -> None:
        pass

    def close(self) -> None:
        self.closed = True


class _FakeClient(paramiko.SSHClient):
    def __init__(self, transport: _FakeTransport) -> None:
        super().__init__()
        self.fake_transport = transport

    def get_transport(self) -> paramiko.Transport:
        return cast("paramiko.Transport", self.fake_transport)


class _Prompted:
    """A backend whose shell output the test writes."""

    def __init__(self, *, answers: bool = True) -> None:
        self.transport = _FakeTransport()
        self.transport.answers = answers
        self.backend = SshPtyBackend(_FakeClient(self.transport))
        self.backend.open("/bin/bash", rows=24, cols=80)
        # The request made at the start of the shell.
        self.transport.requests = 0

    def output(self, data: bytes) -> None:
        loop = MagicMock(spec=asyncio.AbstractEventLoop)
        self.backend._process_chunk(data, loop, asyncio.Queue())

    def ready(self) -> bool:
        return self.backend.hidden_write_ready(line_editor=True)

    def becomes_ready(self, seconds: float = 2.0) -> bool:
        deadline = time.monotonic() + seconds
        while not self.ready():
            if time.monotonic() > deadline:
                return False
            time.sleep(0.005)
        return True


@pytest.fixture
def prompted() -> _Prompted:
    shell = _Prompted()
    shell.output(_PROMPT_REPORT + _MARKER)
    return shell


def test_no_write_before_the_marker() -> None:
    shell = _Prompted()
    shell.output(_PROMPT_REPORT)
    assert not shell.becomes_ready(0.3)
    assert shell.transport.requests == 0

    shell.output(_MARKER)

    assert shell.becomes_ready()


def test_a_write_waits_for_the_answer_and_the_grace(prompted: _Prompted) -> None:
    prompted.transport.answers = False
    start = time.monotonic()
    assert not prompted.becomes_ready(0.3)

    prompted.transport.answer()

    assert prompted.becomes_ready()
    assert time.monotonic() - start >= 0.4
    assert prompted.transport.requests == 1


@pytest.mark.parametrize("data", [b"x", b"\x0f", b"cat\r"], ids=["text", "control key", "line"])
def test_written_input_asks_the_server_again(prompted: _Prompted, data: bytes) -> None:
    assert prompted.becomes_ready()

    prompted.backend.write(data)

    assert not prompted.ready()
    # A line that was entered needs the marker of another prompt as well.
    assert prompted.becomes_ready(0.5) == (b"\r" not in data)
    assert prompted.transport.requests == 1 + (b"\r" not in data)


def test_a_bracketed_paste_of_lines_needs_no_other_prompt(prompted: _Prompted) -> None:
    prompted.backend.write(b"\x1b[200~one\rtwo\n\x1b[201~")

    assert prompted.becomes_ready()


def test_an_answer_to_an_older_state_does_not_count(prompted: _Prompted) -> None:
    prompted.transport.answers = False
    assert not prompted.ready()
    prompted.backend.write(b"x")
    assert not prompted.ready()
    assert prompted.transport.requests == 2

    # The answer to the first request only.
    prompted.transport.unanswered = 1
    prompted.transport.answer()
    assert not prompted.becomes_ready(0.3)

    prompted.transport.unanswered = 1
    prompted.transport.answer()
    assert prompted.becomes_ready()
    assert prompted.transport.requests == 2


def test_a_started_command_stops_the_writes(prompted: _Prompted) -> None:
    assert prompted.becomes_ready()

    prompted.output(_START_REPORT)

    assert not prompted.becomes_ready(0.3)
    prompted.output(_PROMPT_REPORT + _MARKER)
    assert prompted.becomes_ready()


def test_without_a_marker_the_write_waits_for_the_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ssh_pty_backend, "_MARKER_TIMEOUT", 0.3)
    shell = _Prompted()
    shell.output(_PROMPT_REPORT)
    start = time.monotonic()

    assert shell.becomes_ready()
    assert time.monotonic() - start >= 0.4


def test_the_request_takes_no_session(prompted: _Prompted, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(prompted.transport, "open_session", MagicMock(side_effect=AssertionError("a session was opened")))

    assert prompted.becomes_ready()
    assert prompted.transport.requests == 1


def test_the_replies_of_other_channels_reach_paramiko(prompted: _Prompted) -> None:
    other = MagicMock()

    prompted.transport._channel_handler_table[MSG_CHANNEL_SUCCESS](other, paramiko.Message())

    assert other.event.set.called


def test_a_request_that_was_not_sent_is_made_again(prompted: _Prompted) -> None:
    prompted.transport.failure = paramiko.SSHException("Key-exchange timed out")
    assert not prompted.becomes_ready(0.3)

    prompted.transport.failure = None

    assert prompted.becomes_ready()


def test_no_request_during_a_key_exchange(prompted: _Prompted) -> None:
    prompted.transport.clear_to_send.clear()
    assert not prompted.becomes_ready(0.3)
    assert prompted.transport.requests == 0

    prompted.transport.clear_to_send.set()

    assert prompted.becomes_ready()


def test_no_request_on_a_lost_connection(prompted: _Prompted) -> None:
    prompted.transport.active = False

    assert not prompted.becomes_ready(0.3)
    assert prompted.transport.requests == 0


def test_the_check_does_not_block_while_the_server_is_silent(prompted: _Prompted) -> None:
    prompted.transport.answers = False
    start = time.monotonic()

    for _ in range(100):
        assert not prompted.ready()

    assert time.monotonic() - start < 1
    assert prompted.transport.requests == 1


def test_a_server_that_never_answers_is_given_time_instead(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ssh_pty_backend, "_ANSWER_TIMEOUT", 0.4)
    shell = _Prompted(answers=False)
    shell.output(_PROMPT_REPORT + _MARKER)
    start = time.monotonic()

    assert shell.becomes_ready()
    assert time.monotonic() - start >= 0.4

    # Every later state is given the same time, so following goes on.
    shell.backend.write(b"x")
    start = time.monotonic()
    assert shell.becomes_ready()
    assert time.monotonic() - start >= 0.4


def test_the_time_does_not_replace_a_start_report(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ssh_pty_backend, "_ANSWER_TIMEOUT", 0.1)
    shell = _Prompted(answers=False)
    shell.output(_PROMPT_REPORT + _MARKER + _START_REPORT)

    assert not shell.becomes_ready(0.4)


def test_a_server_that_has_answered_is_waited_for(prompted: _Prompted, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ssh_pty_backend, "_ANSWER_TIMEOUT", 0.1)
    prompted.transport.answers = False

    assert not prompted.becomes_ready(0.5)


def test_a_shell_without_marker_is_not_checked_with_the_server() -> None:
    shell = _Prompted()
    shell.output(b"\x1b]7;panel=pid=1;file:///start\x07")

    assert shell.ready()
    assert shell.transport.requests == 0


@pytest.mark.parametrize("command", ["/bin/bash", "/usr/bin/zsh", "/bin/sh"])
def test_the_marker_is_installed_only_over_ssh(command: str) -> None:
    backend = SshPtyBackend(_FakeClient(_FakeTransport()))
    over_ssh = Terminal(command, backend=backend)._driver.init_code()
    local = Terminal(command, backend=LocalPtyBackend())._driver.init_code()

    assert ("panel=prompt" in over_ssh) == (command != "/bin/sh")
    assert "panel=prompt" not in local
    assert "mark," not in local
