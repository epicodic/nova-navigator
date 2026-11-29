"""Unit tests for the move-aside destination step in ``nova_navigator.vfs.overwrite_guard``."""

import errno
import os
import stat
import struct
from pathlib import Path

import pytest

from nova_navigator.vfs.filesystems.local import LocalFilesystem
from nova_navigator.vfs.overwrite_guard import open_destination

_NEW = b"new-content"
_OLD = b"old-content"


def _write_new(path: Path) -> None:
    fs = LocalFilesystem()
    dst = fs.path(path)
    destination = open_destination(dst)
    try:
        destination.writer.write(_NEW)
        destination.writer.close()
    except BaseException as exc:
        destination.rollback(exc)
        raise
    destination.commit()


def _names(directory: Path) -> list[str]:
    return sorted(os.listdir(directory))


def test_chain_writes_the_target_and_keeps_the_links(tmp_path: Path) -> None:
    real = tmp_path / "real"
    real.write_bytes(_OLD)
    os.symlink("real", tmp_path / "l1")
    os.symlink("l1", tmp_path / "l2")

    _write_new(tmp_path / "l2")

    assert os.readlink(tmp_path / "l1") == "real"
    assert os.readlink(tmp_path / "l2") == "l1"
    assert real.read_bytes() == _NEW
    assert _names(tmp_path) == ["l1", "l2", "real"]


@pytest.mark.parametrize(
    ("before", "after"),
    [(0o6755, 0o755), (0o2750, 0o750), (0o2640, 0o2640), (0o4600, 0o600)],
)
def test_setuid_and_setgid_with_group_exec_are_dropped(tmp_path: Path, before: int, after: int) -> None:
    """The kernel's rule for a write: setuid always, setgid only with group execute."""
    target = tmp_path / "f"
    target.write_bytes(_OLD)
    os.chmod(target, before)

    _write_new(target)

    assert stat.S_IMODE(target.stat().st_mode) == after
    assert target.read_bytes() == _NEW


def test_create_file_does_not_chmod_when_the_mode_matches(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    target = tmp_path / "f"
    target.write_bytes(_OLD)
    os.chmod(target, 0o600)

    def no_chmod(*_args: object) -> None:
        raise PermissionError(errno.EPERM, "chmod not allowed")

    monkeypatch.setattr(os, "fchmod", no_chmod)

    _write_new(target)

    assert target.read_bytes() == _NEW


def test_failed_chmod_leaves_the_old_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    target = tmp_path / "f"
    target.write_bytes(_OLD)
    os.chmod(target, 0o644)
    inode = target.stat().st_ino

    def no_chmod(*_args: object) -> None:
        raise PermissionError(errno.EPERM, "chmod not allowed")

    monkeypatch.setattr(os, "fchmod", no_chmod)

    with pytest.raises(PermissionError):
        _write_new(target)

    assert target.read_bytes() == _OLD
    assert target.stat().st_ino == inode
    assert _names(tmp_path) == ["f"]


def test_rollback_puts_the_old_file_back(tmp_path: Path) -> None:
    target = tmp_path / "f"
    target.write_bytes(_OLD)
    inode = target.stat().st_ino
    destination = open_destination(LocalFilesystem().path(target))
    destination.writer.write(_NEW)
    destination.writer.close()

    destination.rollback(OSError(errno.EIO, "failed"))

    assert target.read_bytes() == _OLD
    assert target.stat().st_ino == inode
    assert _names(tmp_path) == ["f"]


def test_broken_link_is_written_through_and_not_moved(tmp_path: Path) -> None:
    os.symlink("target", tmp_path / "broken")

    _write_new(tmp_path / "broken")

    assert os.readlink(tmp_path / "broken") == "target"
    assert (tmp_path / "target").read_bytes() == _NEW
    assert _names(tmp_path) == ["broken", "target"]


def test_new_name_is_written_without_a_set_aside_entry(tmp_path: Path) -> None:
    _write_new(tmp_path / "fresh")

    assert (tmp_path / "fresh").read_bytes() == _NEW
    assert _names(tmp_path) == ["fresh"]


_ACL = "system.posix_acl_access"
_DEFAULT_ACL = "system.posix_acl_default"
_NO_ID = 0xFFFFFFFF


def _acl(named_user: int = 1234) -> bytes:
    """Return a POSIX ACL with one named user entry, in the kernel's xattr encoding (a minimal ACL has no xattr)."""
    entries = [(0x01, 6, _NO_ID), (0x02, 4, named_user), (0x04, 4, _NO_ID), (0x10, 4, _NO_ID), (0x20, 0, _NO_ID)]
    return struct.pack("<I", 2) + b"".join(struct.pack("<HHI", tag, perm, ident) for tag, perm, ident in entries)


def _no_xattr(path: Path, name: str) -> bool:
    try:
        os.getxattr(path, name, follow_symlinks=False)
    except OSError as exc:
        return exc.errno == errno.ENODATA
    return False


def test_overwrite_keeps_the_access_acl(tmp_path: Path) -> None:
    target = tmp_path / "f"
    target.write_bytes(_OLD)
    os.chmod(target, 0o640)
    acl = _acl()
    os.setxattr(target, _ACL, acl)
    inode = target.stat().st_ino

    _write_new(target)

    assert target.stat().st_ino != inode
    assert os.getxattr(target, _ACL) == acl
    assert stat.S_IMODE(target.stat().st_mode) == 0o640
    assert target.read_bytes() == _NEW


def test_inherited_acl_is_dropped_before_the_first_write(tmp_path: Path) -> None:
    folder = tmp_path / "folder"
    folder.mkdir()
    target = folder / "f"
    target.write_bytes(_OLD)
    os.chmod(target, 0o600)
    os.setxattr(folder, _DEFAULT_ACL, _acl())  # a new file here would inherit named entries

    destination = open_destination(LocalFilesystem().path(target))

    assert _no_xattr(target, _ACL)
    assert stat.S_IMODE(target.stat().st_mode) == 0o600
    destination.writer.write(_NEW)
    destination.writer.close()
    destination.commit()
    assert target.read_bytes() == _NEW
    assert _no_xattr(target, _ACL)


def test_failed_acl_copy_refuses_and_keeps_the_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    target = tmp_path / "f"
    target.write_bytes(_OLD)
    os.chmod(target, 0o640)
    os.setxattr(target, _ACL, _acl())
    inode = target.stat().st_ino

    def denied(*_args: object, **_kwargs: object) -> None:
        raise PermissionError(errno.EPERM, "ACL not permitted")

    monkeypatch.setattr(os, "setxattr", denied)

    with pytest.raises(PermissionError):
        _write_new(target)

    assert target.stat().st_ino == inode
    assert target.read_bytes() == _OLD
    assert _names(tmp_path) == ["f"]


def test_filesystem_without_acl_support_is_written(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    target = tmp_path / "f"
    target.write_bytes(_OLD)
    os.chmod(target, 0o600)

    def unsupported(*_args: object, **_kwargs: object) -> bytes:
        raise OSError(errno.ENOTSUP, "no ACL support")

    monkeypatch.setattr(os, "getxattr", unsupported)
    monkeypatch.setattr(os, "removexattr", unsupported)

    _write_new(target)

    assert target.read_bytes() == _NEW
    assert stat.S_IMODE(target.stat().st_mode) == 0o600
