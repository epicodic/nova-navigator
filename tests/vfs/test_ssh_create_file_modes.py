"""create_file keeps the setuid, setgid and sticky bits it is given, as cp does; the open request carries only 0o777."""

import os
import stat
from collections.abc import Generator
from pathlib import Path
from typing import Any

import paramiko
import pytest
from paramiko.sftp import CMD_OPEN, SFTP_FLAG_EXCL

from nova_navigator.vfs.filesystems.ssh import SSHFilesystem
from nova_navigator.vfs.vpath import VPath
from tests._utils.stub_ssh_server import StubSSHServer

_LOGIN = ("testuser", "testpass")


class _AcceptAnyHostKey(paramiko.MissingHostKeyPolicy):
    def missing_host_key(self, client: paramiko.SSHClient, hostname: str, key: paramiko.PKey) -> None:
        return


@pytest.fixture(scope="module")
def server(tmp_path_factory: pytest.TempPathFactory) -> Generator[StubSSHServer, None, None]:
    server = StubSSHServer(root_dir=tmp_path_factory.mktemp("create_file_modes_root"))
    server.start()
    yield server
    server.stop()


@pytest.fixture
def fs(server: StubSSHServer) -> Generator[SSHFilesystem, None, None]:
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(_AcceptAnyHostKey())
    filesystem = SSHFilesystem(hostname=server.host, port=server.port, username=_LOGIN[0], password=_LOGIN[1], ssh_client=client)
    yield filesystem
    filesystem.close()
    client.close()


@pytest.mark.parametrize("mode", [0o2644, 0o1644, 0o644], ids=["setgid", "sticky", "plain"])
def test_new_file_keeps_special_bits(fs: SSHFilesystem, tmp_path: Path, mode: int) -> None:
    target = tmp_path / "new.txt"
    writer = fs.create_file(VPath(target, fs), mode)
    writer.write(b"data")
    writer.close()

    assert stat.S_IMODE(target.stat().st_mode) == mode


def test_open_request_carries_no_special_bits(fs: SSHFilesystem, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    sent: list[int | None] = []
    client: Any = vars(fs)["_sftp_client"]
    original_request = client._request

    def spy(t: int, *args: Any) -> Any:
        if t == CMD_OPEN and args[1] & SFTP_FLAG_EXCL:
            sent.append(getattr(args[2], "st_mode", None))
        return original_request(t, *args)

    monkeypatch.setattr(client, "_request", spy)
    writer = fs.create_file(VPath(tmp_path / "new.txt", fs), 0o2644)
    writer.close()

    assert sent == [0o644]
    assert os.path.exists(tmp_path / "new.txt")
