"""A copy or a cross-device move that fails keeps the existing file at the destination.

A successful one replaces the file with a new one that has the source's permissions.
"""

import asyncio
import errno
import os
import stat
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal

import pytest

from nova_navigator.filemanager.tasks import FileCopyOptions, copy_file, copy_files, move_files
from nova_navigator.scheduler import TaskCancelled, TaskContext
from nova_navigator.vfs.filesystems.local import LocalFilesystem
from nova_navigator.vfs.overwrite_guard import RestoreError
from nova_navigator.vfs.types import Stat

from .common import force_cross_device, make_status, run_task

_READ_ONLY_DIR = stat.S_IRUSR | stat.S_IXUSR | stat.S_IRGRP | stat.S_IXGRP | stat.S_IROTH | stat.S_IXOTH
_NEW = bytes(range(256)) * 800  # about 200 KB: more than one copy chunk
_OLD = b"old-content"

Failure = Literal["read", "write", "enospc", "reader_close", "writer_close", "cancel", "interrupt"]


class _Interrupt(BaseException):
    """Stands in for an interrupt: it is not an Exception, so only a BaseException handler sees it."""


class _FailingWriter:
    """Wraps a destination writer and fails it as *kind* says."""

    def __init__(self, inner: Any, kind: Failure) -> None:
        self._inner = inner
        self._kind = kind
        self._failed = False

    def write(self, data: bytes) -> int:
        if self._kind in ("write", "enospc", "interrupt") and not self._failed:
            self._failed = True
            if self._kind == "enospc":
                raise OSError(errno.ENOSPC, "no space left")
            if self._kind == "interrupt":
                raise _Interrupt
            raise OSError(errno.EIO, "disk error")
        return self._inner.write(data)

    def close(self) -> None:
        self._inner.close()
        if self._kind == "writer_close":
            raise OSError(errno.EIO, "writer close failed")


class _FailingReader:
    """Wraps the source reader; fails it or cancels the copy as *kind* says."""

    def __init__(self, inner: Any, kind: Failure, cancel: threading.Event) -> None:
        self._inner = inner
        self._kind = kind
        self._cancel = cancel
        self._reads = 0

    def read(self, size: int) -> bytes:
        self._reads += 1
        if self._kind == "cancel" and self._reads == 1:
            self._cancel.set()
        if self._kind == "read" and self._reads == 2:
            raise OSError(errno.EIO, "source read failed")
        return self._inner.read(size)

    def close(self) -> None:
        self._inner.close()
        if self._kind == "reader_close":
            raise OSError(errno.EIO, "reader close failed")


def _inject(monkeypatch: pytest.MonkeyPatch, kind: Failure, cancel: threading.Event) -> None:
    """Make the destination writer and the source reader of LocalFilesystem fail as *kind* says.

    Both ``write`` and ``create_file`` are wrapped, so the injection works before and after the change.
    """
    if kind in ("read", "reader_close", "cancel"):
        original_read = LocalFilesystem.read

        def read(self: LocalFilesystem, path: Any) -> Any:
            return _FailingReader(original_read(self, path), kind, cancel)

        monkeypatch.setattr(LocalFilesystem, "read", read)
        return
    for name in ("write", "create_file"):
        original = getattr(LocalFilesystem, name, None)
        if original is None:
            continue

        def wrapped(self: LocalFilesystem, *args: Any, _original: Callable[..., Any] = original) -> Any:
            return _FailingWriter(_original(self, *args), kind)

        monkeypatch.setattr(LocalFilesystem, name, wrapped, raising=False)


_EXPECTED: dict[Failure, type[BaseException]] = {
    "read": OSError,
    "write": OSError,
    "enospc": OSError,
    "reader_close": OSError,
    "writer_close": OSError,
    "cancel": TaskCancelled,
    "interrupt": _Interrupt,
}


async def _run(src: Path, dst_dir: Path, *, move: bool = False, cancel: threading.Event | None = None) -> None:
    """Copy or move *src* into the folder *dst_dir*, as the user does: the destination is named after the source."""
    fs = LocalFilesystem()
    options = FileCopyOptions(overwrite="overwrite")
    status = make_status(cancel_event=cancel)
    if move:
        task = move_files
    else:
        task = copy_files
    await asyncio.wait_for(
        run_task(lambda ctx: task(ctx, [fs.path(src)], fs.path(dst_dir), options), None, status),
        timeout=20,
    )


def _names(directory: Path) -> list[str]:
    return sorted(os.listdir(directory))


def _layout(tmp_path: Path) -> tuple[Path, Path, Path, int]:
    """Return (source file, destination folder, existing destination file, its inode) with a hard link to it."""
    src = tmp_path / "src" / "a.txt"
    src.parent.mkdir()
    src.write_bytes(_NEW)
    dst_dir = tmp_path / "dst"
    dst_dir.mkdir()
    dst = dst_dir / "a.txt"
    dst.write_bytes(_OLD)
    os.chmod(dst, 0o640)
    os.link(dst, dst_dir / "hard")
    return src, dst_dir, dst, dst.stat().st_ino


def _assert_kept(dst: Path, inode: int, dst_dir: Path) -> None:
    assert dst.read_bytes() == _OLD
    assert dst.stat().st_ino == inode
    assert stat.S_IMODE(dst.stat().st_mode) == 0o640
    assert (dst_dir / "hard").read_bytes() == _OLD
    assert _names(dst_dir) == ["a.txt", "hard"]


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["read", "write", "enospc", "reader_close", "writer_close", "cancel", "interrupt"])
async def test_failed_copy_keeps_the_destination(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: Failure) -> None:
    src, dst_dir, dst, inode = _layout(tmp_path)
    cancel = threading.Event()
    _inject(monkeypatch, kind, cancel)

    with pytest.raises(_EXPECTED[kind]):
        await _run(src, dst.parent, cancel=cancel)

    _assert_kept(dst, inode, dst_dir)


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["write", "writer_close"])
async def test_failed_cross_device_move_keeps_both(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: Failure) -> None:
    force_cross_device(monkeypatch)
    src, dst_dir, dst, inode = _layout(tmp_path)
    _inject(monkeypatch, kind, threading.Event())

    with pytest.raises(OSError, match=r"disk error|writer close failed"):
        await _run(src, dst.parent, move=True)

    assert src.read_bytes() == _NEW
    _assert_kept(dst, inode, dst_dir)


@pytest.mark.asyncio
async def test_cross_device_move_replaces_the_destination(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    force_cross_device(monkeypatch)
    src, dst_dir, dst, _inode = _layout(tmp_path)

    await _run(src, dst.parent, move=True)

    assert not src.exists()
    assert dst.read_bytes() == _NEW
    assert _names(dst_dir) == ["a.txt", "hard"]
    assert (dst_dir / "hard").read_bytes() == _OLD


@pytest.mark.asyncio
async def test_failed_copy_keeps_a_fifo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    src = tmp_path / "a.txt"
    src.write_bytes(_NEW)
    fifo_dir = tmp_path / "dst"
    fifo_dir.mkdir()
    fifo = fifo_dir / "a.txt"
    os.mkfifo(fifo)
    received: list[bytes] = []

    def reader() -> None:
        with open(fifo, "rb") as f:  # blocks until the writer opens; ends at EOF when the writer is closed
            received.append(f.read())

    thread = threading.Thread(target=reader, daemon=True)
    thread.start()
    _inject(monkeypatch, "write", threading.Event())

    with pytest.raises(OSError, match="disk error"):
        await _run(src, fifo_dir)
    thread.join(timeout=20)

    assert stat.S_ISFIFO(os.stat(fifo).st_mode)
    assert not thread.is_alive()


@pytest.mark.asyncio
async def test_overwrite_writes_a_fifo(tmp_path: Path) -> None:
    src = tmp_path / "a.txt"
    src.write_bytes(_NEW)
    fifo_dir = tmp_path / "dst"
    fifo_dir.mkdir()
    fifo = fifo_dir / "a.txt"
    os.mkfifo(fifo)
    received: list[bytes] = []

    def reader() -> None:
        with open(fifo, "rb") as f:
            received.append(f.read())

    thread = threading.Thread(target=reader, daemon=True)
    thread.start()

    await _run(src, fifo_dir)
    thread.join(timeout=20)

    assert stat.S_ISFIFO(os.stat(fifo).st_mode)
    assert received == [_NEW]
    assert _names(fifo_dir) == ["a.txt"]


@pytest.mark.asyncio
async def test_failed_restore_names_the_old_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    src, dst_dir, dst, _inode = _layout(tmp_path)
    _inject(monkeypatch, "write", threading.Event())
    original_rename = LocalFilesystem.rename

    def rename(self: LocalFilesystem, src_path: Any, dst_path: Any) -> None:
        if Path(dst_path.path) == dst and ".nn-old" in Path(src_path.path).name:
            raise OSError(errno.EIO, "rename back failed")
        original_rename(self, src_path, dst_path)

    monkeypatch.setattr(LocalFilesystem, "rename", rename)

    with pytest.raises(RestoreError, match=r"\.a\.txt\.[0-9a-f]{8}\.nn-old"):
        await _run(src, dst.parent)

    aside = [name for name in _names(dst_dir) if name.endswith(".nn-old")]
    assert len(aside) == 1
    assert (dst_dir / aside[0]).read_bytes() == _OLD


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", [0o640, 0o600, 0o200, 0o755])
async def test_overwrite_keeps_permissions(tmp_path: Path, mode: int) -> None:
    """A source without a mode leaves the new file with the old file's permissions."""
    fs = LocalFilesystem()
    src = tmp_path / "src.txt"
    src.write_bytes(_NEW)
    dst = tmp_path / "dst.txt"
    dst.write_bytes(_OLD)
    os.chmod(dst, mode)
    inode = dst.stat().st_ino
    source = fs.path(src).with_stat(Stat(size=len(_NEW), modified=-1, mode=-1))

    async def task(ctx: TaskContext) -> None:
        await copy_file(ctx, source, fs.path(dst), FileCopyOptions(overwrite="overwrite"))

    await asyncio.wait_for(run_task(task, None), timeout=20)

    assert dst.stat().st_ino != inode
    assert stat.S_IMODE(dst.stat().st_mode) == mode
    os.chmod(dst, 0o600)
    assert dst.read_bytes() == _NEW


@pytest.mark.asyncio
async def test_overwrite_takes_the_source_permissions(tmp_path: Path) -> None:
    src, _dst_dir, dst, _inode = _layout(tmp_path)
    os.chmod(src, 0o644)

    await _run(src, dst.parent)

    assert dst.read_bytes() == _NEW
    assert stat.S_IMODE(dst.stat().st_mode) == 0o644


@pytest.mark.asyncio
async def test_new_file_is_never_more_permissive_than_the_old(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The mode of the new file is already the old one when its first byte is written."""
    src, _dst_dir, dst, _inode = _layout(tmp_path)
    seen: list[int] = []
    original_write = LocalFilesystem.write

    class _Probe:
        def __init__(self, inner: Any) -> None:
            self._inner = inner

        def write(self, data: bytes) -> int:
            if not seen:
                seen.append(stat.S_IMODE(os.stat(dst).st_mode))
            return self._inner.write(data)

        def close(self) -> None:
            self._inner.close()

    def write(self: LocalFilesystem, path: Any) -> Any:
        return _Probe(original_write(self, path))

    monkeypatch.setattr(LocalFilesystem, "write", write)
    original_create = getattr(LocalFilesystem, "create_file", None)
    if original_create is not None:

        def create(self: LocalFilesystem, *args: Any) -> Any:
            return _Probe(original_create(self, *args))

        monkeypatch.setattr(LocalFilesystem, "create_file", create)

    await _run(src, dst.parent)

    assert seen
    assert seen[0] & ~0o640 == 0


@pytest.mark.asyncio
@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores file permission bits")
async def test_read_only_file_is_refused_and_untouched(tmp_path: Path) -> None:
    src, dst_dir, dst, inode = _layout(tmp_path)
    os.chmod(dst, 0o444)

    with pytest.raises(PermissionError):
        await _run(src, dst.parent)

    assert dst.stat().st_ino == inode
    assert dst.read_bytes() == _OLD
    assert _names(dst_dir) == ["a.txt", "hard"]


@pytest.mark.asyncio
@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores directory permission bits")
async def test_read_only_folder_is_refused_and_untouched(tmp_path: Path) -> None:
    src, dst_dir, dst, inode = _layout(tmp_path)
    folder_mode = stat.S_IMODE(dst_dir.stat().st_mode)
    os.chmod(dst_dir, _READ_ONLY_DIR)
    try:
        with pytest.raises(PermissionError):
            await _run(src, dst.parent)
        assert dst.stat().st_ino == inode
        assert dst.read_bytes() == _OLD
    finally:
        os.chmod(dst_dir, folder_mode)
    assert _names(dst_dir) == ["a.txt", "hard"]


@pytest.mark.asyncio
async def test_failed_move_aside_refuses_and_keeps_the_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    src, dst_dir, dst, inode = _layout(tmp_path)
    original_rename = LocalFilesystem.rename

    def rename(self: LocalFilesystem, src_path: Any, dst_path: Any) -> None:
        if Path(src_path.path) == dst:
            raise PermissionError(errno.EPERM, "not permitted")
        original_rename(self, src_path, dst_path)

    monkeypatch.setattr(LocalFilesystem, "rename", rename)

    with pytest.raises(PermissionError):
        await _run(src, dst.parent)

    _assert_kept(dst, inode, dst_dir)


@pytest.mark.asyncio
async def test_overwrite_leaves_no_extra_files(tmp_path: Path) -> None:
    src, dst_dir, dst, _inode = _layout(tmp_path)
    (dst_dir / "hard").unlink()

    await _run(src, dst.parent)

    assert dst.read_bytes() == _NEW
    assert _names(dst_dir) == ["a.txt"]


@pytest.mark.asyncio
async def test_long_name_overwrite(tmp_path: Path) -> None:
    name = "n" * 250
    src = tmp_path / "src" / name
    src.parent.mkdir()
    src.write_bytes(_NEW)
    dst_dir = tmp_path / "dst"
    dst_dir.mkdir()
    dst = dst_dir / name
    dst.write_bytes(_OLD)

    await _run(src, dst.parent)

    assert dst.read_bytes() == _NEW
    assert _names(dst_dir) == [name]


@pytest.mark.asyncio
async def test_discard_failure_does_not_fail_the_copy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    src, dst_dir, dst, _inode = _layout(tmp_path)
    (dst_dir / "hard").unlink()
    original_remove = LocalFilesystem.remove

    def remove(self: LocalFilesystem, path: Any) -> None:
        if Path(path.path).name.endswith(".nn-old"):
            raise OSError(errno.EIO, "cannot delete")
        original_remove(self, path)

    monkeypatch.setattr(LocalFilesystem, "remove", remove)

    await _run(src, dst.parent)

    assert dst.read_bytes() == _NEW
    assert len([name for name in _names(dst_dir) if name.endswith(".nn-old")]) == 1
