"""A move or a replacement that fails keeps the old entry at the destination; a successful one leaves no extra files."""

import errno
import os
from pathlib import Path
from typing import Any, Literal

import pytest

from nova_navigator.filemanager.tasks import FileCopyOptions
from nova_navigator.vfs.filesystems.local import LocalFilesystem
from nova_navigator.vfs.overwrite_guard import RestoreError

from .common import copy_between, force_cross_device, move_between

_NEW = b"new-content"
_OLD = b"old-content"


class _Interrupt(BaseException):
    """Stands in for a cancel or an interrupt: it is not an Exception."""


def _fail_on(
    monkeypatch: pytest.MonkeyPatch,
    method: Literal["rename", "symlink", "mkdir"],
    target: Path,
    error: BaseException,
    *,
    failures: int | None = 1,
) -> None:
    """Make *method* raise *error* when it creates or replaces the entry at *target*.

    The first *failures* such calls fail (every call when None), so the restore that follows can succeed.
    For ``rename(src, dst)`` the new entry is *dst*; ``symlink`` and ``mkdir`` act on their first argument.
    """
    original = getattr(LocalFilesystem, method)
    remaining = [failures]

    def failing(self: LocalFilesystem, *args: Any) -> None:
        new_entry = args[1] if method == "rename" else args[0]
        if Path(str(new_entry.path)) == target and remaining[0] != 0:
            if remaining[0] is not None:
                remaining[0] -= 1
            raise error
        original(self, *args)

    monkeypatch.setattr(LocalFilesystem, method, failing)


def _names(directory: Path) -> list[str]:
    return sorted(os.listdir(directory))


def _move_options() -> FileCopyOptions:
    return FileCopyOptions(overwrite="overwrite")


@pytest.mark.asyncio
async def test_failed_same_device_move_keeps_destination(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fs = LocalFilesystem()
    src = tmp_path / "src" / "a.txt"
    src.parent.mkdir()
    src.write_bytes(_NEW)
    dst_dir = tmp_path / "dst"
    dst_dir.mkdir()
    (dst_dir / "a.txt").write_bytes(_OLD)
    _fail_on(monkeypatch, "rename", dst_dir / "a.txt", OSError(errno.EACCES, "denied"))

    with pytest.raises(OSError, match="denied"):
        await move_between((fs, fs), [src], dst_dir, _move_options())

    assert (dst_dir / "a.txt").read_bytes() == _OLD
    assert src.read_bytes() == _NEW
    assert _names(dst_dir) == ["a.txt"]


@pytest.mark.asyncio
async def test_failed_same_device_move_into_merged_folder_keeps_destination(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fs = LocalFilesystem()
    src_dir = tmp_path / "src" / "d"
    src_dir.mkdir(parents=True)
    (src_dir / "a.txt").write_bytes(_NEW)
    dst_dir = tmp_path / "dst"
    (dst_dir / "d").mkdir(parents=True)
    (dst_dir / "d" / "a.txt").write_bytes(_OLD)
    _fail_on(monkeypatch, "rename", dst_dir / "d" / "a.txt", OSError(errno.EACCES, "denied"))

    with pytest.raises(OSError, match="denied"):
        await move_between((fs, fs), [src_dir], dst_dir, _move_options())

    assert (dst_dir / "d" / "a.txt").read_bytes() == _OLD
    assert (src_dir / "a.txt").read_bytes() == _NEW
    assert _names(dst_dir / "d") == ["a.txt"]


@pytest.mark.asyncio
async def test_failed_folder_move_onto_file_keeps_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fs = LocalFilesystem()
    src_dir = tmp_path / "src" / "d"
    src_dir.mkdir(parents=True)
    (src_dir / "x.txt").write_bytes(_NEW)
    dst_dir = tmp_path / "dst"
    dst_dir.mkdir()
    (dst_dir / "d").write_bytes(_OLD)
    _fail_on(monkeypatch, "rename", dst_dir / "d", OSError(errno.EACCES, "denied"))

    with pytest.raises(OSError, match="denied"):
        await move_between((fs, fs), [src_dir], dst_dir, _move_options())

    assert (dst_dir / "d").read_bytes() == _OLD
    assert (src_dir / "x.txt").read_bytes() == _NEW
    assert _names(dst_dir) == ["d"]


@pytest.mark.asyncio
async def test_failed_link_copy_keeps_the_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fs = LocalFilesystem()
    target = tmp_path / "target.txt"
    target.write_bytes(_NEW)
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    (src_dir / "s").symlink_to(target)
    dst_dir = tmp_path / "dst"
    dst_dir.mkdir()
    (dst_dir / "s").write_bytes(_OLD)
    _fail_on(monkeypatch, "symlink", dst_dir / "s", OSError(errno.EPERM, "no links"))

    with pytest.raises(OSError, match="no links"):
        await copy_between((fs, fs), [src_dir / "s"], dst_dir, _move_options())

    assert not (dst_dir / "s").is_symlink()
    assert (dst_dir / "s").read_bytes() == _OLD
    assert _names(dst_dir) == ["s"]


@pytest.mark.asyncio
async def test_failed_folder_copy_onto_file_keeps_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fs = LocalFilesystem()
    src_dir = tmp_path / "src" / "d"
    src_dir.mkdir(parents=True)
    (src_dir / "x.txt").write_bytes(_NEW)
    dst_dir = tmp_path / "dst"
    dst_dir.mkdir()
    (dst_dir / "d").write_bytes(_OLD)
    _fail_on(monkeypatch, "mkdir", dst_dir / "d", OSError(errno.EACCES, "denied"))

    with pytest.raises(OSError, match="denied"):
        await copy_between((fs, fs), [src_dir], dst_dir, _move_options())

    assert (dst_dir / "d").read_bytes() == _OLD
    assert _names(dst_dir) == ["d"]


@pytest.mark.asyncio
async def test_interrupt_during_replacement_restores_the_old_entry(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fs = LocalFilesystem()
    src = tmp_path / "src" / "a.txt"
    src.parent.mkdir()
    src.write_bytes(_NEW)
    dst_dir = tmp_path / "dst"
    dst_dir.mkdir()
    (dst_dir / "a.txt").write_bytes(_OLD)
    _fail_on(monkeypatch, "rename", dst_dir / "a.txt", _Interrupt())

    with pytest.raises(_Interrupt):
        await move_between((fs, fs), [src], dst_dir, _move_options())

    assert (dst_dir / "a.txt").read_bytes() == _OLD
    assert _names(dst_dir) == ["a.txt"]


@pytest.mark.asyncio
async def test_failed_restore_keeps_the_old_entry_and_names_it(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fs = LocalFilesystem()
    src_dir = tmp_path / "src" / "d"
    src_dir.mkdir(parents=True)
    (src_dir / "x.txt").write_bytes(_NEW)
    dst_dir = tmp_path / "dst"
    dst_dir.mkdir()
    (dst_dir / "d").write_bytes(_OLD)
    # Both the move and the restore rename onto the same name, so the restore fails as well.
    _fail_on(monkeypatch, "rename", dst_dir / "d", OSError(errno.EACCES, "denied"), failures=None)

    with pytest.raises(RestoreError, match=r"\.nn-old"):
        await move_between((fs, fs), [src_dir], dst_dir, _move_options())

    kept = [name for name in _names(dst_dir) if name.endswith(".nn-old")]
    assert len(kept) == 1
    assert (dst_dir / kept[0]).read_bytes() == _OLD
    assert (src_dir / "x.txt").read_bytes() == _NEW


@pytest.mark.asyncio
async def test_exdev_from_a_same_device_rename_keeps_the_destination(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fs = LocalFilesystem()
    src = tmp_path / "src" / "a.txt"
    src.parent.mkdir()
    src.write_bytes(_NEW)
    dst_dir = tmp_path / "dst"
    dst_dir.mkdir()
    (dst_dir / "a.txt").write_bytes(_OLD)
    _fail_on(monkeypatch, "rename", dst_dir / "a.txt", OSError(errno.EXDEV, "cross-device"))

    with pytest.raises(OSError, match="cross-device"):
        await move_between((fs, fs), [src], dst_dir, _move_options())

    assert (dst_dir / "a.txt").read_bytes() == _OLD
    assert src.read_bytes() == _NEW


@pytest.mark.asyncio
async def test_cross_device_move_onto_existing_file_replaces_it(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fs = LocalFilesystem()
    src = tmp_path / "src" / "a.txt"
    src.parent.mkdir()
    src.write_bytes(_NEW)
    dst_dir = tmp_path / "dst"
    dst_dir.mkdir()
    (dst_dir / "a.txt").write_bytes(_OLD)
    force_cross_device(monkeypatch)

    await move_between((fs, fs), [src], dst_dir, _move_options())

    assert (dst_dir / "a.txt").read_bytes() == _NEW
    assert not src.exists()
    assert _names(dst_dir) == ["a.txt"]


@pytest.mark.asyncio
async def test_move_onto_file_leaves_no_extra_files(tmp_path: Path) -> None:
    fs = LocalFilesystem()
    src = tmp_path / "src" / "a.txt"
    src.parent.mkdir()
    src.write_bytes(_NEW)
    dst_dir = tmp_path / "dst"
    dst_dir.mkdir()
    (dst_dir / "a.txt").write_bytes(_OLD)

    await move_between((fs, fs), [src], dst_dir, _move_options())

    assert _names(dst_dir) == ["a.txt"]
    assert (dst_dir / "a.txt").read_bytes() == _NEW
    assert not src.exists()


@pytest.mark.asyncio
async def test_move_link_onto_file_replaces_it_without_extra_files(tmp_path: Path) -> None:
    fs = LocalFilesystem()
    target = tmp_path / "target.txt"
    target.write_bytes(_NEW)
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    (src_dir / "s").symlink_to(target)
    dst_dir = tmp_path / "dst"
    dst_dir.mkdir()
    (dst_dir / "s").write_bytes(_OLD)

    await move_between((fs, fs), [src_dir / "s"], dst_dir, _move_options())

    assert _names(dst_dir) == ["s"]
    assert (dst_dir / "s").is_symlink()
    assert os.readlink(dst_dir / "s") == str(target)
    assert target.read_bytes() == _NEW


@pytest.mark.asyncio
async def test_folder_move_onto_file_leaves_no_extra_files(tmp_path: Path) -> None:
    fs = LocalFilesystem()
    src_dir = tmp_path / "src" / "d"
    src_dir.mkdir(parents=True)
    (src_dir / "x.txt").write_bytes(_NEW)
    dst_dir = tmp_path / "dst"
    dst_dir.mkdir()
    (dst_dir / "d").write_bytes(_OLD)

    await move_between((fs, fs), [src_dir], dst_dir, _move_options())

    assert _names(dst_dir) == ["d"]
    assert (dst_dir / "d" / "x.txt").read_bytes() == _NEW
    assert not src_dir.exists()


@pytest.mark.asyncio
async def test_folder_copy_onto_file_leaves_no_extra_files(tmp_path: Path) -> None:
    fs = LocalFilesystem()
    src_dir = tmp_path / "src" / "d"
    src_dir.mkdir(parents=True)
    (src_dir / "x.txt").write_bytes(_NEW)
    dst_dir = tmp_path / "dst"
    dst_dir.mkdir()
    (dst_dir / "d").write_bytes(_OLD)

    await copy_between((fs, fs), [src_dir], dst_dir, _move_options())

    assert _names(dst_dir) == ["d"]
    assert (dst_dir / "d" / "x.txt").read_bytes() == _NEW
