"""Tests for cp command."""

from __future__ import annotations

import errno
import os
import stat
import threading
from pathlib import Path
from typing import Any

import pytest

from nova_navigator.terminal.vfs_shell.interpreter import VfsShellInterpreter
from nova_navigator.vfs.filesystems.local import LocalFilesystem
from nova_navigator.vfs.vpath import VPath
from tests._utils.archive_mounts import INITIAL_MEMBERS, Location, mount_archive
from tests._utils.mock_filesystem import MockFilesystem


@pytest.fixture
def fs() -> MockFilesystem:
    return MockFilesystem(
        {
            "/home/user/src.txt": b"source content",
            "/home/user/dir/a.txt": b"a content",
            "/home/user/dest": None,
        }
    )


@pytest.mark.asyncio
async def test_cp_file(fs: MockFilesystem) -> None:
    interp = VfsShellInterpreter(fs, fs.cwd(), cols=80, rows=24)
    output: list[str] = []
    exit_code = await interp.execute("cp src.txt copy.txt", output.append, output.append)
    assert exit_code == 0
    assert fs.exists("/home/user/copy.txt")


@pytest.mark.asyncio
async def test_cp_recursive_directory(fs: MockFilesystem) -> None:
    interp = VfsShellInterpreter(fs, fs.cwd(), cols=80, rows=24)
    output: list[str] = []
    exit_code = await interp.execute("cp -r dir dest/dir_copy", output.append, output.append)
    assert exit_code == 0
    assert fs.exists("/home/user/dest/dir_copy")
    assert fs.exists("/home/user/dest/dir_copy/a.txt")


@pytest.mark.asyncio
async def test_cp_directory_without_r_fails(fs: MockFilesystem) -> None:
    interp = VfsShellInterpreter(fs, fs.cwd(), cols=80, rows=24)
    output: list[str] = []
    exit_code = await interp.execute("cp dir dest/copy", output.append, output.append)
    assert exit_code != 0


@pytest.mark.asyncio
async def test_cp_r_recreates_dir_link_and_does_not_descend() -> None:
    fs = MockFilesystem(
        {"/outside/keep.txt": b"keep", "/home/user/src/f.txt": b"f"},
        links={"/home/user/src/out": "/outside", "/home/user/src/up": ".."},
    )
    interp = VfsShellInterpreter(fs, fs.cwd(), cols=80, rows=24)
    output: list[str] = []
    assert await interp.execute("cp -r src dst", output.append, output.append) == 0
    assert fs.readlink(fs.path("/home/user/dst/out")) == "/outside"
    assert fs.readlink(fs.path("/home/user/dst/up")) == ".."
    assert fs.exists("/home/user/dst/f.txt")
    assert fs.stat(fs.path("/home/user/dst/out")).is_symlink


@pytest.mark.asyncio
async def test_cp_r_on_filesystem_without_links_copies_file_link_and_skips_directory_link() -> None:
    fs = MockFilesystem(
        {"/home/user/src/f.txt": b"f", "/home/user/src/d/g.txt": b"g"},
        links={"/home/user/src/lf": "f.txt", "/home/user/src/ld": "d"},
        symlinks=False,
    )
    interp = VfsShellInterpreter(fs, fs.cwd(), cols=80, rows=24)
    output: list[str] = []
    exit_code = await interp.execute("cp -r src dst", output.append, output.append)
    assert exit_code != 0
    assert fs.read(fs.path("/home/user/dst/lf")).read(10) == b"f"
    assert not fs.exists("/home/user/dst/ld")
    assert fs.exists("/home/user/dst/d/g.txt")  # the rest of the tree is still copied
    assert any("skipping link" in text for text in output)


@pytest.mark.asyncio
async def test_cp_without_r_still_copies_link_to_file_as_content() -> None:
    fs = MockFilesystem({"/home/user/f.txt": b"content"}, links={"/home/user/l": "f.txt"})
    interp = VfsShellInterpreter(fs, fs.cwd(), cols=80, rows=24)
    output: list[str] = []
    assert await interp.execute("cp l copy", output.append, output.append) == 0
    assert fs.read(fs.path("/home/user/copy")).read(10) == b"content"


@pytest.mark.asyncio
async def test_cp_without_r_omits_directory_link() -> None:
    fs = MockFilesystem({"/home/user/d/g.txt": b"g"}, links={"/home/user/ld": "d"})
    interp = VfsShellInterpreter(fs, fs.cwd(), cols=80, rows=24)
    output: list[str] = []
    assert await interp.execute("cp ld copy", output.append, output.append) != 0
    assert any("omitting directory" in text for text in output)


@pytest.mark.asyncio
async def test_cp_r_on_local_filesystem_copies_link_only(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "keep.txt").write_text("keep")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "out").symlink_to(outside, target_is_directory=True)
    local = LocalFilesystem()
    interp = VfsShellInterpreter(local, local.path(tmp_path), cols=80, rows=24)
    output: list[str] = []
    assert await interp.execute("cp -r src dst", output.append, output.append) == 0
    assert (tmp_path / "dst" / "out").is_symlink()
    assert sorted(p.name for p in outside.iterdir()) == ["keep.txt"]


def _cp_tree_on_disk(root: Path) -> None:
    (root / "d" / "sub").mkdir(parents=True)
    (root / "d" / "f").write_bytes(b"data-f")
    (root / "link").symlink_to("d/f")
    (root / "hard").hardlink_to(root / "d" / "f")
    (root / "alias").symlink_to("d")


@pytest.mark.asyncio
@pytest.mark.parametrize("command", ["cp d/f d/f", "cp d/f d/./f", "cp d/f link", "cp link d/f", "cp d/f hard", "cp d/f alias/f"])
async def test_cp_onto_itself_is_refused(tmp_path: Path, command: str) -> None:
    _cp_tree_on_disk(tmp_path)
    local = LocalFilesystem()
    interp = VfsShellInterpreter(local, local.path(tmp_path), cols=80, rows=24)
    output: list[str] = []

    exit_code = await interp.execute(command, output.append, output.append)

    assert exit_code == 1
    assert "are the same file" in "".join(output)
    assert (tmp_path / "d" / "f").read_bytes() == b"data-f"
    assert _aside_leftovers(tmp_path) == []


@pytest.mark.asyncio
@pytest.mark.parametrize("destination", ["d", "d/sub", "d/new", "alias"])
async def test_cp_r_into_itself_is_refused(tmp_path: Path, destination: str) -> None:
    _cp_tree_on_disk(tmp_path)
    local = LocalFilesystem()
    interp = VfsShellInterpreter(local, local.path(tmp_path), cols=80, rows=24)
    output: list[str] = []

    exit_code = await interp.execute(f"cp -r d {destination}", output.append, output.append)

    assert exit_code == 1
    assert "into itself" in "".join(output)
    assert (tmp_path / "d" / "f").read_bytes() == b"data-f"
    assert sorted(p.name for p in (tmp_path / "d").iterdir()) == ["f", "sub"]
    assert list((tmp_path / "d" / "sub").iterdir()) == []


@pytest.mark.asyncio
async def test_cp_through_a_chain_of_twenty_links_is_refused(tmp_path: Path) -> None:
    (tmp_path / "f").write_bytes(b"data-f")
    (tmp_path / "l0").symlink_to("f")
    for i in range(1, 20):
        (tmp_path / f"l{i}").symlink_to(f"l{i - 1}")
    local = LocalFilesystem()
    interp = VfsShellInterpreter(local, local.path(tmp_path), cols=80, rows=24)
    output: list[str] = []

    exit_code = await interp.execute("cp f l19", output.append, output.append)

    assert exit_code == 1
    assert "are the same file" in "".join(output)
    assert (tmp_path / "f").read_bytes() == b"data-f"


class _ReadFailsAfterFirstChunk:
    """A reader that yields one chunk and then fails, like a read that breaks partway through."""

    def __init__(self, error: BaseException) -> None:
        self._calls = 0
        self._error = error

    def read(self, size: int) -> bytes:
        self._calls += 1
        if self._calls > 1:
            raise self._error
        return b"NEW"

    def close(self) -> None:
        pass


class _Interrupt(BaseException):
    """Stands in for an interrupt that is not an OSError."""


@pytest.mark.parametrize("location", ["local", "remote"])
@pytest.mark.parametrize("error", [OSError(errno.EIO, "read failed"), _Interrupt()], ids=["oserror", "interrupt"])
@pytest.mark.asyncio
async def test_cp_failed_read_keeps_archive_member(location: Location, error: BaseException, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    mounted = mount_archive(tmp_path, location, "zip")
    monkeypatch.setattr(mounted.fs, "read", lambda _path: _ReadFailsAfterFirstChunk(error))
    interp = VfsShellInterpreter(mounted.fs, mounted.fs.root(), cols=80, rows=24)
    output: list[str] = []

    try:
        exit_code = await interp.execute("cp /keep.txt /dir/edit.txt", output.append, output.append)
    except _Interrupt:
        exit_code = None

    assert exit_code != 0
    assert mounted.members() == INITIAL_MEMBERS


class _ReadCloseFails:
    """A reader that yields the whole content and then fails to close, like a source that breaks on close."""

    def __init__(self) -> None:
        self._sent = False

    def read(self, size: int) -> bytes:
        if self._sent:
            return b""
        self._sent = True
        return b"NEW"

    def close(self) -> None:
        raise OSError(errno.EIO, "close failed")


@pytest.mark.parametrize("location", ["local", "remote"])
@pytest.mark.asyncio
async def test_cp_failing_reader_close_keeps_archive_member(location: Location, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    mounted = mount_archive(tmp_path, location, "zip")
    monkeypatch.setattr(mounted.fs, "read", lambda _path: _ReadCloseFails())
    interp = VfsShellInterpreter(mounted.fs, mounted.fs.root(), cols=80, rows=24)
    output: list[str] = []

    exit_code = await interp.execute("cp /keep.txt /dir/edit.txt", output.append, output.append)

    assert exit_code != 0
    assert mounted.members() == INITIAL_MEMBERS


_READ_ONLY_DIR = stat.S_IRUSR | stat.S_IXUSR | stat.S_IRGRP | stat.S_IXGRP | stat.S_IROTH | stat.S_IXOTH
_CP_NEW = b"new-content"
_CP_OLD = b"old-content"


class _CpInterrupt(BaseException):
    """Stands in for an interrupt: it is not an OSError, so only a BaseException handler sees it."""


class _CpFailingReader:
    """Wraps the source reader and fails it as *kind* says."""

    def __init__(self, inner: Any, kind: str) -> None:
        self._inner = inner
        self._kind = kind
        self._reads = 0

    def read(self, size: int) -> bytes:
        self._reads += 1
        if self._kind == "read" and self._reads == 2:
            raise OSError(errno.EIO, "source read failed")
        return self._inner.read(size)

    def close(self) -> None:
        self._inner.close()
        if self._kind == "reader_close":
            raise OSError(errno.EIO, "reader close failed")


class _CpFailingWriter:
    """Wraps the destination writer and fails it as *kind* says."""

    def __init__(self, inner: Any, kind: str) -> None:
        self._inner = inner
        self._kind = kind

    def write(self, data: bytes) -> int:
        if self._kind == "interrupt":
            raise _CpInterrupt
        if self._kind == "write":
            raise OSError(errno.EIO, "disk error")
        return self._inner.write(data)

    def close(self) -> None:
        self._inner.close()
        if self._kind == "writer_close":
            raise OSError(errno.EIO, "writer close failed")


def _inject_cp_failure(monkeypatch: pytest.MonkeyPatch, kind: str) -> None:
    """Make LocalFilesystem's source reader or destination writer fail as *kind* says.

    Both ``write`` and ``create_file`` are wrapped, so the injection works before and after the change.
    """
    if kind in ("read", "reader_close"):
        original_read = LocalFilesystem.read

        def read(self: LocalFilesystem, path: VPath) -> Any:
            return _CpFailingReader(original_read(self, path), kind)

        monkeypatch.setattr(LocalFilesystem, "read", read)
        return
    for name in ("write", "create_file"):
        original = getattr(LocalFilesystem, name, None)
        if original is None:
            continue

        def wrapped(self: LocalFilesystem, *args: Any, _original: Any = original) -> Any:
            return _CpFailingWriter(_original(self, *args), kind)

        monkeypatch.setattr(LocalFilesystem, name, wrapped, raising=False)


def _cp_layout(tmp_path: Path) -> tuple[Path, Path]:
    """Return (source file, existing destination file with a hard link to it, mode 0640)."""
    src = tmp_path / "src.txt"
    src.write_bytes(_CP_NEW)
    dst = tmp_path / "dst.txt"
    dst.write_bytes(_CP_OLD)
    os.chmod(dst, 0o640)
    os.link(dst, tmp_path / "hard.txt")
    return src, dst


def _assert_cp_kept(dst: Path, inode: int, folder: Path) -> None:
    assert dst.read_bytes() == _CP_OLD
    assert dst.stat().st_ino == inode
    assert stat.S_IMODE(dst.stat().st_mode) == 0o640
    assert (folder / "hard.txt").read_bytes() == _CP_OLD
    assert sorted(os.listdir(folder)) == ["dst.txt", "hard.txt", "src.txt"]


def _aside_leftovers(folder: Path) -> list[str]:
    return sorted(p.name for p in folder.rglob("*") if p.name.endswith(".nn-old"))


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["read", "interrupt", "write", "writer_close", "reader_close"])
async def test_cp_failure_keeps_the_destination(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str) -> None:
    _src, dst = _cp_layout(tmp_path)
    inode = dst.stat().st_ino
    _inject_cp_failure(monkeypatch, kind)
    local = LocalFilesystem()
    interp = VfsShellInterpreter(local, local.path(tmp_path), cols=80, rows=24)
    output: list[str] = []

    if kind == "interrupt":
        with pytest.raises(_CpInterrupt):
            await interp.execute("cp src.txt dst.txt", output.append, output.append)
    else:
        assert await interp.execute("cp src.txt dst.txt", output.append, output.append) != 0
        assert "cp: cannot create" in "".join(output)

    _assert_cp_kept(dst, inode, tmp_path)
    assert _aside_leftovers(tmp_path) == []


@pytest.mark.asyncio
@pytest.mark.parametrize("layout", ["link", "chain", "relative-link-in-other-folder"])
async def test_cp_failure_through_a_link_restores_the_target(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, layout: str) -> None:
    (tmp_path / "d").mkdir()
    target = tmp_path / "d" / "f.txt"
    target.write_bytes(_CP_OLD)
    inode = target.stat().st_ino
    (tmp_path / "src.txt").write_bytes(_CP_NEW)
    if layout == "link":
        (tmp_path / "l").symlink_to("d/f.txt")
        command, link = "cp src.txt l", tmp_path / "l"
    elif layout == "chain":
        (tmp_path / "l1").symlink_to("d/f.txt")
        (tmp_path / "l").symlink_to("l1")
        command, link = "cp src.txt l", tmp_path / "l"
    else:
        (tmp_path / "other").mkdir()
        (tmp_path / "other" / "l").symlink_to("../d/f.txt")
        command, link = "cp src.txt other/l", tmp_path / "other" / "l"
    _inject_cp_failure(monkeypatch, "write")
    local = LocalFilesystem()
    interp = VfsShellInterpreter(local, local.path(tmp_path), cols=80, rows=24)
    output: list[str] = []

    assert await interp.execute(command, output.append, output.append) != 0

    assert target.read_bytes() == _CP_OLD
    assert target.stat().st_ino == inode
    assert link.is_symlink()
    assert os.readlink(link) == ("d/f.txt" if layout == "link" else "l1" if layout == "chain" else "../d/f.txt")
    assert sorted(os.listdir(tmp_path / "d")) == ["f.txt"]
    assert _aside_leftovers(tmp_path) == []


@pytest.mark.asyncio
async def test_cp_recursive_failure_keeps_the_destination(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.txt").write_bytes(_CP_NEW)
    (tmp_path / "dst").mkdir()
    dst = tmp_path / "dst" / "a.txt"
    dst.write_bytes(_CP_OLD)
    os.chmod(dst, 0o640)
    inode = dst.stat().st_ino
    _inject_cp_failure(monkeypatch, "write")
    local = LocalFilesystem()
    interp = VfsShellInterpreter(local, local.path(tmp_path), cols=80, rows=24)
    output: list[str] = []

    assert await interp.execute("cp -r src dst", output.append, output.append) != 0

    assert dst.read_bytes() == _CP_OLD
    assert dst.stat().st_ino == inode
    assert stat.S_IMODE(dst.stat().st_mode) == 0o640
    assert os.listdir(tmp_path / "dst") == ["a.txt"]
    assert _aside_leftovers(tmp_path) == []


@pytest.mark.asyncio
async def test_cp_failed_restore_reports_the_kept_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _src, dst = _cp_layout(tmp_path)
    _inject_cp_failure(monkeypatch, "write")
    original_rename = LocalFilesystem.rename

    def rename(self: LocalFilesystem, src: VPath, dst_path: VPath) -> None:
        if src.name.endswith(".nn-old") and not dst_path.name.endswith(".nn-old"):  # the put-back
            raise OSError(errno.EACCES, "rename back refused")
        original_rename(self, src, dst_path)

    monkeypatch.setattr(LocalFilesystem, "rename", rename)
    local = LocalFilesystem()
    interp = VfsShellInterpreter(local, local.path(tmp_path), cols=80, rows=24)
    output: list[str] = []

    assert await interp.execute("cp src.txt dst.txt", output.append, output.append) != 0

    kept = _aside_leftovers(tmp_path)
    assert len(kept) == 1
    text = "".join(output)
    assert "Restore failed" in text
    assert kept[0] in text
    assert (tmp_path / kept[0]).read_bytes() == _CP_OLD
    assert not dst.exists()


@pytest.mark.asyncio
async def test_cp_overwrite_keeps_mode_not_mtime(tmp_path: Path) -> None:
    for mode in (0o600, 0o755):
        (tmp_path / "src.txt").write_bytes(_CP_NEW)
        dst = tmp_path / "dst.txt"
        dst.write_bytes(_CP_OLD)
        os.chmod(dst, mode)
        os.utime(dst, (1000, 1000))
        local = LocalFilesystem()
        interp = VfsShellInterpreter(local, local.path(tmp_path), cols=80, rows=24)
        old_umask = os.umask(0o077)
        try:
            assert await interp.execute("cp src.txt dst.txt", [].append, [].append) == 0
        finally:
            os.umask(old_umask)

        assert dst.read_bytes() == _CP_NEW
        assert stat.S_IMODE(dst.stat().st_mode) == mode
        assert dst.stat().st_mtime != 1000
        assert sorted(os.listdir(tmp_path)) == ["dst.txt", "src.txt"]
        os.remove(dst)


@pytest.mark.asyncio
async def test_cp_through_a_link_writes_the_target_and_keeps_the_link(tmp_path: Path) -> None:
    (tmp_path / "d").mkdir()
    (tmp_path / "d" / "f.txt").write_bytes(_CP_OLD)
    (tmp_path / "l").symlink_to("d/f.txt")
    (tmp_path / "src.txt").write_bytes(_CP_NEW)
    local = LocalFilesystem()
    interp = VfsShellInterpreter(local, local.path(tmp_path), cols=80, rows=24)

    assert await interp.execute("cp src.txt l", [].append, [].append) == 0

    assert (tmp_path / "d" / "f.txt").read_bytes() == _CP_NEW
    assert (tmp_path / "l").is_symlink()
    assert os.readlink(tmp_path / "l") == "d/f.txt"
    assert sorted(os.listdir(tmp_path / "d")) == ["f.txt"]


@pytest.mark.asyncio
async def test_cp_onto_a_broken_link_creates_the_target(tmp_path: Path) -> None:
    (tmp_path / "l").symlink_to("missing.txt")
    (tmp_path / "src.txt").write_bytes(_CP_NEW)
    local = LocalFilesystem()
    interp = VfsShellInterpreter(local, local.path(tmp_path), cols=80, rows=24)

    assert await interp.execute("cp src.txt l", [].append, [].append) == 0

    assert (tmp_path / "missing.txt").read_bytes() == _CP_NEW
    assert (tmp_path / "l").is_symlink()
    assert _aside_leftovers(tmp_path) == []


@pytest.mark.asyncio
@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores file permission bits")
async def test_cp_onto_a_read_only_file_fails_and_keeps_it(tmp_path: Path) -> None:
    _src, dst = _cp_layout(tmp_path)
    os.chmod(dst, 0o440)
    inode = dst.stat().st_ino
    local = LocalFilesystem()
    interp = VfsShellInterpreter(local, local.path(tmp_path), cols=80, rows=24)
    output: list[str] = []

    assert await interp.execute("cp src.txt dst.txt", output.append, output.append) != 0

    assert "cp: cannot create" in "".join(output)
    assert dst.read_bytes() == _CP_OLD
    assert dst.stat().st_ino == inode
    assert _aside_leftovers(tmp_path) == []


@pytest.mark.asyncio
@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores directory permission bits")
async def test_cp_in_a_read_only_folder_is_refused(tmp_path: Path) -> None:
    folder = tmp_path / "ro"
    folder.mkdir()
    dst = folder / "dst.txt"
    dst.write_bytes(_CP_OLD)
    (tmp_path / "src.txt").write_bytes(_CP_NEW)
    local = LocalFilesystem()
    interp = VfsShellInterpreter(local, local.path(tmp_path), cols=80, rows=24)
    output: list[str] = []
    os.chmod(folder, _READ_ONLY_DIR)
    try:
        assert await interp.execute("cp src.txt ro/dst.txt", output.append, output.append) != 0
    finally:
        os.chmod(folder, stat.S_IRWXU)

    assert dst.read_bytes() == _CP_OLD
    assert sorted(os.listdir(folder)) == ["dst.txt"]


@pytest.mark.asyncio
async def test_cp_writes_to_a_fifo(tmp_path: Path) -> None:
    (tmp_path / "src.txt").write_bytes(_CP_NEW)
    fifo = tmp_path / "pipe"
    os.mkfifo(fifo)
    received: list[bytes] = []

    def reader() -> None:
        with open(fifo, "rb") as f:  # blocks until cp opens the fifo for writing
            received.append(f.read())

    thread = threading.Thread(target=reader, daemon=True)
    thread.start()
    local = LocalFilesystem()
    interp = VfsShellInterpreter(local, local.path(tmp_path), cols=80, rows=24)

    assert await interp.execute("cp src.txt pipe", [].append, [].append) == 0
    thread.join(timeout=20)

    assert stat.S_ISFIFO(os.stat(fifo).st_mode)
    assert received == [_CP_NEW]
    assert _aside_leftovers(tmp_path) == []
