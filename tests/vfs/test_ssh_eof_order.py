"""The EOF of an exec channel reaches the server before the channel is closed.

A command can end at once: the server closes the channel and paramiko's transport thread answers with its own close.
An EOF that another thread is still sending then arrives for a channel that no longer exists, and OpenSSH drops the
whole connection ("ieof packet referred to nonexistent channel").
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Generator
from pathlib import Path
from typing import Protocol, cast

import paramiko
import pytest
from paramiko.common import cMSG_CHANNEL_CLOSE, cMSG_CHANNEL_EOF

from nova_navigator.vfs.filesystems.ssh import SSHFilesystem
from tests._utils.stub_ssh_server import StubSSHServer

_LOGIN = ("testuser", "testpass")
# Long enough for the close of the server to arrive; the transport thread cannot send it while it waits for the EOF.
_EOF_DELAY = 1.0


class _RawTransport(Protocol):
    def _send_user_message(self, data: paramiko.Message) -> None: ...


class _AcceptAnyHostKey(paramiko.MissingHostKeyPolicy):
    """Accept the stub server's throw-away host key."""

    def missing_host_key(self, client: paramiko.SSHClient, hostname: str, key: paramiko.PKey) -> None:
        return


@pytest.fixture
def fs(tmp_path: Path) -> Generator[SSHFilesystem, None, None]:
    server = StubSSHServer(root_dir=tmp_path)
    server.start()
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(_AcceptAnyHostKey())
    filesystem = SSHFilesystem(hostname=server.host, port=server.port, username=_LOGIN[0], password=_LOGIN[1], ssh_client=client)
    yield filesystem
    filesystem.close()
    client.close()
    server.stop()


@pytest.mark.parametrize(
    "run",
    [lambda fs: fs._run_command("true"), lambda fs: fs.exec_command("true", fs.root())],
    ids=["listing", "exec"],
)
def test_eof_leaves_before_the_close_of_a_command_that_ends_at_once(fs: SSHFilesystem, monkeypatch: pytest.MonkeyPatch, run: Callable[[SSHFilesystem], object]) -> None:
    transport = fs._ssh_client.get_transport()
    assert transport is not None
    send = cast("_RawTransport", transport)._send_user_message
    close_sent = threading.Event()
    sent: list[bytes] = []

    def held_back(message: paramiko.Message) -> None:
        kind = message.asbytes()[:1]
        if kind == cMSG_CHANNEL_EOF and threading.current_thread() is not transport:
            close_sent.wait(_EOF_DELAY)  # a busy transport: another message gets through first, if one can
        send(message)
        if kind in (cMSG_CHANNEL_EOF, cMSG_CHANNEL_CLOSE):
            sent.append(kind)
        if kind == cMSG_CHANNEL_CLOSE:
            close_sent.set()

    monkeypatch.setattr(transport, "_send_user_message", held_back)

    run(fs)

    assert close_sent.wait(10)
    assert sent == [cMSG_CHANNEL_EOF, cMSG_CHANNEL_CLOSE]
