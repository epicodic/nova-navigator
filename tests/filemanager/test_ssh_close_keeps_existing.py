"""A copy, a cross-device move or a cp onto SSH keeps the existing file when the server fails the close of the new one."""

import asyncio
import os
import stat
from collections.abc import Generator
from pathlib import Path

import paramiko
import pytest

from nova_navigator.filemanager.tasks import FileCopyOptions, copy_files, move_files
from nova_navigator.terminal.vfs_shell.interpreter import VfsShellInterpreter
from nova_navigator.vfs.filesystems.local import LocalFilesystem
from nova_navigator.vfs.filesystems.ssh import SSHFilesystem
from nova_widgets import Response
from tests._utils.stub_ssh_server import StubSSHServer, fail_write_closes
from tests.filemanager.common import make_status, run_task
from tests.filemanager.test_folder_appears_during_question import _replace_with_folder_while_asked

_LOGIN = ("testuser", "testpass")
_NEW = b"new-content" * 1000
_OLD = b"old-content"


class _AcceptAnyHostKey(paramiko.MissingHostKeyPolicy):
    def missing_host_key(self, client: paramiko.SSHClient, hostname: str, key: paramiko.PKey) -> None:
        return


@pytest.fixture(scope="module")
def ssh_server(tmp_path_factory: pytest.TempPathFactory) -> Generator[StubSSHServer, None, None]:
    server = StubSSHServer(root_dir=tmp_path_factory.mktemp("close_keeps_existing_root"))
    server.start()
    yield server
    server.stop()


@pytest.fixture
def remote(ssh_server: StubSSHServer) -> Generator[SSHFilesystem, None, None]:
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(_AcceptAnyHostKey())
    filesystem = SSHFilesystem(hostname=ssh_server.host, port=ssh_server.port, username=_LOGIN[0], password=_LOGIN[1], ssh_client=client)
    yield filesystem
    filesystem.close()
    client.close()


def _layout(tmp_path: Path) -> tuple[Path, Path, int]:
    """Return (local source, existing remote destination, its inode); the destination folder is *tmp_path*/dst."""
    src = tmp_path / "src" / "a.txt"
    src.parent.mkdir()
    src.write_bytes(_NEW)
    dst_dir = tmp_path / "dst"
    dst_dir.mkdir()
    dst = dst_dir / "a.txt"
    dst.write_bytes(_OLD)
    os.chmod(dst, 0o640)
    return src, dst, dst.stat().st_ino


def _assert_remote_kept(dst: Path, inode: int) -> None:
    assert dst.read_bytes() == _OLD
    assert dst.stat().st_ino == inode
    assert stat.S_IMODE(dst.stat().st_mode) == 0o640
    assert sorted(os.listdir(dst.parent)) == ["a.txt"]


@pytest.mark.asyncio
async def test_copy_onto_ssh_keeps_the_file_when_the_server_fails_the_close(tmp_path: Path, remote: SSHFilesystem, monkeypatch: pytest.MonkeyPatch) -> None:
    src, dst, inode = _layout(tmp_path)
    failures = fail_write_closes(monkeypatch)
    local = LocalFilesystem()

    with pytest.raises(OSError, match="disk quota exceeded"):
        await asyncio.wait_for(
            run_task(
                lambda ctx: copy_files(ctx, [local.path(src)], remote.path(dst.parent), FileCopyOptions(overwrite="overwrite")),
                None,
                make_status(),
            ),
            timeout=20,
        )

    assert failures["fail_closes"]
    _assert_remote_kept(dst, inode)


@pytest.mark.asyncio
async def test_cross_device_move_onto_ssh_keeps_source_and_file_when_the_server_fails_the_close(tmp_path: Path, remote: SSHFilesystem, monkeypatch: pytest.MonkeyPatch) -> None:
    src, dst, inode = _layout(tmp_path)
    failures = fail_write_closes(monkeypatch)
    local = LocalFilesystem()

    with pytest.raises(OSError, match="disk quota exceeded"):
        await asyncio.wait_for(
            run_task(
                lambda ctx: move_files(ctx, [local.path(src)], remote.path(dst.parent), FileCopyOptions(overwrite="overwrite")),
                None,
                make_status(),
            ),
            timeout=20,
        )

    assert failures["fail_closes"]
    assert src.read_bytes() == _NEW
    _assert_remote_kept(dst, inode)


@pytest.mark.asyncio
async def test_cp_onto_ssh_restores_the_file_when_the_server_fails_the_close(tmp_path: Path, remote: SSHFilesystem, monkeypatch: pytest.MonkeyPatch) -> None:
    _src, dst, inode = _layout(tmp_path)
    failures = fail_write_closes(monkeypatch)
    output: list[str] = []
    # The interpreter works on the server, where both files are, and cp writes the new file there.
    interp = VfsShellInterpreter(remote, remote.path(tmp_path), cols=80, rows=24)

    status = await interp.execute("cp src/a.txt dst/a.txt", output.append, output.append)

    assert status != 0
    assert failures["fail_closes"]
    _assert_remote_kept(dst, inode)


@pytest.mark.asyncio
async def test_move_onto_ssh_does_not_replace_a_folder_that_appeared_during_the_question(tmp_path: Path, remote: SSHFilesystem, monkeypatch: pytest.MonkeyPatch) -> None:
    # SSH never reports a same-device move, so the move copies the file and then removes the source.
    src = tmp_path / "src.txt"
    src.write_bytes(_NEW)
    dst_dir = tmp_path / "dst"
    dst_dir.mkdir()
    (dst_dir / "src.txt").write_bytes(_OLD)
    _replace_with_folder_while_asked(monkeypatch, dst_dir / "src.txt")

    with pytest.raises(OSError, match="Failure"):
        await asyncio.wait_for(
            run_task(
                lambda ctx: move_files(ctx, [remote.path(src)], remote.path(dst_dir), FileCopyOptions(overwrite="ask")),
                [Response.YES],
                make_status(),
            ),
            timeout=20,
        )

    assert src.read_bytes() == _NEW
    assert (dst_dir / "src.txt" / "important").read_bytes() == b"important"
