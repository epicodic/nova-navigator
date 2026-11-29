"""Overwrite on the real OpenSSH servers keeps the existing remote file when the copy fails.

The new file is created with the old permissions in the open request, a failed write restores the old file with its
inode, and a read-only file is refused. The server is checked with ``stat`` and ``ls``.
"""

from __future__ import annotations

import errno
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from paramiko.sftp import CMD_OPEN, SFTP_FLAG_EXCL

from nova_navigator.filemanager.tasks import FileCopyOptions, copy_files
from nova_navigator.vfs.filesystem import StreamWriterLike
from nova_navigator.vfs.filesystems.local import LocalFilesystem
from nova_navigator.vfs.filesystems.ssh import SSHFilesystem
from nova_navigator.vfs.overwrite_guard import open_destination
from nova_navigator.vfs.vpath import VPath
from tests.filemanager.common import run_task
from tests.real_servers.fakes import ConnectFactory
from tests.real_servers.ssh import SshServer

pytestmark = [pytest.mark.real_server, pytest.mark.integration, pytest.mark.ssh]

_NEW = b"new-content\n"
_OLD = b"old-content\n"
_NAME = "f.txt"


def _local(path: Path) -> VPath:
    return LocalFilesystem().path(str(path))


def _arrange(server: SshServer, base: str, mode: str) -> None:
    """Put the old remote file below *base* with octal *mode*."""
    server.run('printf %s "$2" > "$1/$3" && chmod "$4" "$1/$3"', base, _OLD.decode(), _NAME, mode)


def _remote(server: SshServer, base: str, what: str) -> str:
    """Return one fact about the remote file: its content (``content``) or a ``stat`` format such as ``%a`` or ``%i``."""
    path = f"{base}/{_NAME}"
    if what == "content":
        return server.run('cat "$1"', path).decode()
    return server.run('stat -c "$2" "$1"', path, what).decode().strip()


def _names(server: SshServer, base: str) -> list[str]:
    return server.run('ls -A "$1"', base).decode().split()


class _FailingRemoteWriter:
    """Wraps the writer of a new remote file and fails its first write."""

    def __init__(self, inner: StreamWriterLike) -> None:
        self._inner = inner
        self._failed = False

    def write(self, data: bytes) -> int:
        if not self._failed:
            self._failed = True
            raise OSError(errno.EIO, "remote write failed")
        return self._inner.write(data)

    def close(self) -> None:
        self._inner.close()


@pytest.mark.asyncio
async def test_overwrite_keeps_the_old_permissions(
    ssh_server: SshServer,
    connect: ConnectFactory,
    workdir: Callable[[SshServer], str],
    tmp_path: Path,
) -> None:
    fs: SSHFilesystem = await connect(ssh_server)
    base = workdir(ssh_server)
    _arrange(ssh_server, base, "640")
    (tmp_path / _NAME).write_bytes(_NEW)
    os.chmod(tmp_path / _NAME, 0o640)

    await run_task(lambda ctx: copy_files(ctx, [_local(tmp_path / _NAME)], VPath(base, fs), FileCopyOptions(overwrite="overwrite")))

    assert _remote(ssh_server, base, "content") == _NEW.decode()
    assert _remote(ssh_server, base, "%a") == "640"


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["2644", "1644"], ids=["setgid", "sticky"])
async def test_overwrite_keeps_the_setgid_and_sticky_bits(
    ssh_server: SshServer,
    connect: ConnectFactory,
    workdir: Callable[[SshServer], str],
    mode: str,
) -> None:
    """An overwrite that applies no source attributes (as the built-in ``cp``) keeps these bits of the old remote file."""
    fs: SSHFilesystem = await connect(ssh_server)
    base = workdir(ssh_server)
    _arrange(ssh_server, base, mode)

    destination = open_destination(VPath(f"{base}/{_NAME}", fs))
    destination.writer.write(_NEW)
    destination.writer.close()
    destination.commit()

    assert _remote(ssh_server, base, "content") == _NEW.decode()
    assert _remote(ssh_server, base, "%a") == mode


@pytest.mark.asyncio
async def test_new_file_is_opened_with_the_old_mode(
    ssh_server: SshServer,
    connect: ConnectFactory,
    workdir: Callable[[SshServer], str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The exclusive create carries the old mode, so the server never creates the file more permissive."""
    fs: SSHFilesystem = await connect(ssh_server)
    base = workdir(ssh_server)
    _arrange(ssh_server, base, "640")
    (tmp_path / _NAME).write_bytes(_NEW)
    os.chmod(tmp_path / _NAME, 0o640)
    sent_modes: list[int | None] = []
    client: Any = vars(fs)["_sftp_client"]
    original_request = client._request

    def spy(t: int, *args: Any) -> Any:
        if t == CMD_OPEN and args[1] & SFTP_FLAG_EXCL:
            sent_modes.append(getattr(args[2], "st_mode", None))
        return original_request(t, *args)

    monkeypatch.setattr(client, "_request", spy)

    await run_task(lambda ctx: copy_files(ctx, [_local(tmp_path / _NAME)], VPath(base, fs), FileCopyOptions(overwrite="overwrite")))

    assert sent_modes
    assert all(mode is not None and mode & ~0o640 == 0 for mode in sent_modes)
    assert _remote(ssh_server, base, "content") == _NEW.decode()


@pytest.mark.asyncio
async def test_failed_overwrite_restores_the_old_file(
    ssh_server: SshServer,
    connect: ConnectFactory,
    workdir: Callable[[SshServer], str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fs: SSHFilesystem = await connect(ssh_server)
    base = workdir(ssh_server)
    _arrange(ssh_server, base, "640")
    inode = _remote(ssh_server, base, "%i")
    (tmp_path / _NAME).write_bytes(_NEW)
    os.chmod(tmp_path / _NAME, 0o640)
    original_create = SSHFilesystem.create_file

    def failing_create(self: SSHFilesystem, path: VPath, mode: int, like: VPath | None = None) -> StreamWriterLike:
        return _FailingRemoteWriter(original_create(self, path, mode, like))

    monkeypatch.setattr(SSHFilesystem, "create_file", failing_create, raising=False)

    with pytest.raises(OSError, match="remote write failed"):
        await run_task(lambda ctx: copy_files(ctx, [_local(tmp_path / _NAME)], VPath(base, fs), FileCopyOptions(overwrite="overwrite")))

    assert _remote(ssh_server, base, "content") == _OLD.decode()
    assert _remote(ssh_server, base, "%i") == inode
    assert _remote(ssh_server, base, "%a") == "640"
    assert _names(ssh_server, base) == [_NAME]


@pytest.mark.asyncio
async def test_read_only_remote_file_is_refused(
    ssh_server: SshServer,
    connect: ConnectFactory,
    workdir: Callable[[SshServer], str],
    tmp_path: Path,
) -> None:
    fs: SSHFilesystem = await connect(ssh_server)
    base = workdir(ssh_server)
    _arrange(ssh_server, base, "440")
    inode = _remote(ssh_server, base, "%i")
    (tmp_path / _NAME).write_bytes(_NEW)

    with pytest.raises(PermissionError):
        await run_task(lambda ctx: copy_files(ctx, [_local(tmp_path / _NAME)], VPath(base, fs), FileCopyOptions(overwrite="overwrite")))

    assert _remote(ssh_server, base, "content") == _OLD.decode()
    assert _remote(ssh_server, base, "%i") == inode
    assert _names(ssh_server, base) == [_NAME]
