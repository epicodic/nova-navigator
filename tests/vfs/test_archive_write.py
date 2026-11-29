"""Tests for writing archive members through ArchiveFilesystem."""

import asyncio
import errno
import io
import os
import shutil
import tarfile
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from nova_navigator.archive.backing import CopiedArchiveBacking, LocalArchiveBacking
from nova_navigator.vfs.filesystem import StreamReaderLike
from nova_navigator.vfs.filesystems import archive as archive_module
from nova_navigator.vfs.filesystems.archive import ArchiveFilesystem, _MemberWriter
from nova_navigator.vfs.filesystems.local import LocalFilesystem
from nova_navigator.vfs.local_copy import LocalCopy
from nova_navigator.vfs.vpath import VPath
from tests._utils.archive_mounts import INITIAL_MEMBERS, ArchiveFormat, MountedArchive, archive_bytes
from tests._utils.local_copy_helpers import FlakyUploadFs, SchemeFs, overwrite
from tests._utils.tar_fixtures import build_tar_with_symlink_tree


def _mount(tmp_path: Path, name: str = "a.zip") -> tuple[Path, ArchiveFilesystem]:
    archive = tmp_path / name
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("dir/edit.txt", b"old")
        z.writestr("keep.txt", b"keep")
    local = LocalFilesystem.singleton()
    fs = ArchiveFilesystem(local.path(tmp_path), LocalArchiveBacking(local.path(archive)), work_dir=tmp_path / "work")
    return archive, fs


def _write(fs: ArchiveFilesystem, member: str, data: bytes) -> None:
    writer = fs.write(fs.path(member))
    writer.write(data)
    writer.close()


def test_write_replaces_member_in_local_archive(tmp_path: Path) -> None:
    archive, fs = _mount(tmp_path)
    _write(fs, "/dir/edit.txt", b"new")
    with zipfile.ZipFile(archive) as z:
        assert z.read("dir/edit.txt") == b"new"
        assert z.read("keep.txt") == b"keep"
    assert fs.read(fs.path("/dir/edit.txt")).read(10) == b"new"
    assert fs.stat(fs.path("/dir/edit.txt")).size == 3


def test_read_only_format_rejects_write(tmp_path: Path) -> None:
    _, fs = _mount(tmp_path, "a.jar")
    assert fs.capabilities.read_only
    with pytest.raises(PermissionError):
        fs.write(fs.path("/dir/edit.txt"))


def test_zip_member_version_tag_is_crc(tmp_path: Path) -> None:
    _, fs = _mount(tmp_path)
    before = fs.version_tag(fs.path("/dir/edit.txt"))
    _write(fs, "/dir/edit.txt", b"new")
    assert fs.version_tag(fs.path("/dir/edit.txt")) != before


def test_failed_rebuild_leaves_archive_untouched(tmp_path: Path) -> None:
    archive, fs = _mount(tmp_path)
    original = archive.read_bytes()
    with zipfile.ZipFile(archive, "a") as z:
        z.writestr("dir/edit.txt", b"duplicate")
    duplicated = archive.read_bytes()
    fs.reload()
    writer = fs.write(fs.path("/dir/edit.txt"))
    writer.write(b"x")
    with pytest.raises(ValueError, match="Ambiguous"):
        writer.close()
    assert archive.read_bytes() == duplicated != original
    assert list((tmp_path / "work").iterdir()) == []


def test_concurrent_reads_survive_a_slow_commit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A reader must never see ``self._archive`` pointing at an already-closed reader.

    Slows down the backing's commit() so a batch of concurrent fs.read() calls overlaps the
    window where the rebuilt archive is being published; before the race fix, roughly half of
    a similar batch failed with "Attempt to use ZIP archive that was already closed".
    """
    _, fs = _mount(tmp_path)
    assert fs._backing is not None
    real_commit = fs._backing.commit

    def slow_commit(rebuilt: Path) -> None:
        time.sleep(0.05)
        real_commit(rebuilt)

    monkeypatch.setattr(fs._backing, "commit", slow_commit)

    def read_keep() -> bytes:
        reader = fs.read(fs.path("/keep.txt"))
        try:
            return reader.read(10)
        finally:
            reader.close()

    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(read_keep) for _ in range(100)]
        _write(fs, "/dir/edit.txt", b"new")
        results = [future.result() for future in futures]

    assert results == [b"keep"] * 100


# ---------------------------------------------------------------------------
# Task 12: archives mounted from a remote filesystem (CopiedArchiveBacking)
# ---------------------------------------------------------------------------


def _zip_bytes(members: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, data in members.items():
            archive.writestr(name, data)
    return buffer.getvalue()


def _targz_bytes(members: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        for name, data in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


def _read_remote(fs: SchemeFs, path: str) -> bytes:
    """Read *path*'s full content back out of the mock filesystem."""
    reader = fs.read(fs.path(path))
    chunks: list[bytes] = []
    while chunk := reader.read(65536):
        chunks.append(chunk)
    reader.close()
    return b"".join(chunks)


def _mount_remote(fs: SchemeFs, remote_path: str, root: Path) -> tuple[ArchiveFilesystem, LocalCopy]:
    """Mount *remote_path* the way a remote archive is mounted in production: through a LocalCopy."""
    zip_vpath = fs.path(remote_path)
    copy = LocalCopy.create(zip_vpath, root)
    backing = CopiedArchiveBacking(copy)
    archive_fs = ArchiveFilesystem(zip_vpath.parent, backing, work_dir=root / "work")
    return archive_fs, copy


def test_write_replaces_member_on_remote_zip(tmp_path: Path) -> None:
    fs = SchemeFs({"/archives/a.zip": _zip_bytes({"dir/edit.txt": b"old", "keep.txt": b"keep"})})
    archive_fs, _ = _mount_remote(fs, "/archives/a.zip", tmp_path)

    _write(archive_fs, "/dir/edit.txt", b"new")

    with zipfile.ZipFile(io.BytesIO(_read_remote(fs, "/archives/a.zip"))) as z:
        assert z.read("dir/edit.txt") == b"new"
        assert z.read("keep.txt") == b"keep"


def test_write_replaces_member_on_remote_targz(tmp_path: Path) -> None:
    """Cheap tar.gz variant of the ZIP write-through-a-remote-copy test above."""
    fs = SchemeFs({"/archives/a.tar.gz": _targz_bytes({"dir/edit.txt": b"old", "keep.txt": b"keep"})})
    archive_fs, _ = _mount_remote(fs, "/archives/a.tar.gz", tmp_path)

    _write(archive_fs, "/dir/edit.txt", b"new")

    with tarfile.open(fileobj=io.BytesIO(_read_remote(fs, "/archives/a.tar.gz")), mode="r:gz") as t:
        edit_member = t.extractfile("dir/edit.txt")
        keep_member = t.extractfile("keep.txt")
        assert edit_member is not None
        assert edit_member.read() == b"new"
        assert keep_member is not None
        assert keep_member.read() == b"keep"


def test_write_after_remote_change_keeps_both_edits(tmp_path: Path) -> None:
    """prepare_write() re-downloads a remotely-changed archive so an overwrite doesn't lose it.

    Member A (dir/edit.txt) is written locally first; then member B (keep.txt) is changed
    directly on the remote, independently of this mount. Writing member A again must not
    clobber the remote change to member B: CopiedArchiveBacking.prepare_write() notices the
    source changed since the last download and refreshes the local copy before rebuilding.
    """
    fs = SchemeFs({"/archives/a.zip": _zip_bytes({"dir/edit.txt": b"old", "keep.txt": b"keep"})})
    archive_fs, _ = _mount_remote(fs, "/archives/a.zip", tmp_path)

    _write(archive_fs, "/dir/edit.txt", b"new")

    # Someone else replaces the whole archive on the remote, changing keep.txt, independent
    # of our local copy; overwrite() bumps the mock's recorded mtime so it is detected.
    overwrite(fs, "/archives/a.zip", _zip_bytes({"dir/edit.txt": b"new", "keep.txt": b"changed"}))

    _write(archive_fs, "/dir/edit.txt", b"newer")

    with zipfile.ZipFile(io.BytesIO(_read_remote(fs, "/archives/a.zip"))) as z:
        assert z.read("dir/edit.txt") == b"newer"
        assert z.read("keep.txt") == b"changed"


def test_write_into_remote_archive_after_failed_refresh_refreshes_again(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A failed refresh leaves the baseline old, so the next write refreshes again and keeps the other writer's change."""
    fs = SchemeFs({"/archives/a.zip": _zip_bytes({"dir/edit.txt": b"old", "keep.txt": b"keep"})})
    archive_fs, _ = _mount_remote(fs, "/archives/a.zip", tmp_path)
    overwrite(fs, "/archives/a.zip", _zip_bytes({"dir/edit.txt": b"old", "keep.txt": b"changed"}))

    original_read = fs.read
    failed = False

    def flaky_read(path: VPath) -> StreamReaderLike:
        nonlocal failed
        if not failed:
            failed = True
            raise OSError(errno.EIO, "Input/output error")
        return original_read(path)

    monkeypatch.setattr(fs, "read", flaky_read)
    with pytest.raises(OSError, match="Input/output error"):
        archive_fs.refresh_from_source()

    _write(archive_fs, "/dir/edit.txt", b"new")

    with zipfile.ZipFile(io.BytesIO(_read_remote(fs, "/archives/a.zip"))) as z:
        assert z.read("dir/edit.txt") == b"new"
        assert z.read("keep.txt") == b"changed"


def test_close_does_not_delete_remote_local_copy(tmp_path: Path) -> None:
    """ArchiveFilesystem.close() only closes the archive reader; it never deletes the LocalCopy.

    The LocalCopy's lifetime (and cleanup of the process root on quit) belongs to a later
    LocalCopyManager task, not to ArchiveFilesystem.close().
    """
    fs = SchemeFs({"/archives/a.zip": _zip_bytes({"dir/edit.txt": b"old", "keep.txt": b"keep"})})
    archive_fs, copy = _mount_remote(fs, "/archives/a.zip", tmp_path)

    assert copy.path.exists()
    archive_fs.close()
    assert copy.path.exists()


def test_refresh_from_source_downloads_when_source_changed(tmp_path: Path) -> None:
    """A changed remote archive is re-downloaded and the reader reopened onto the new bytes."""
    fs = SchemeFs({"/archives/a.zip": _zip_bytes({"dir/edit.txt": b"old", "keep.txt": b"keep"})})
    archive_fs, _ = _mount_remote(fs, "/archives/a.zip", tmp_path)
    assert archive_fs.read(archive_fs.path("/keep.txt")).read(10) == b"keep"

    overwrite(fs, "/archives/a.zip", _zip_bytes({"dir/edit.txt": b"old", "keep.txt": b"changed"}))
    archive_fs.refresh_from_source()

    assert archive_fs.read(archive_fs.path("/keep.txt")).read(10) == b"changed"


def test_refresh_from_source_skips_download_when_source_unchanged(tmp_path: Path) -> None:
    """An unchanged remote source is not re-downloaded (CopiedArchiveBacking.prepare_write() no-ops)."""
    fs = SchemeFs({"/archives/a.zip": _zip_bytes({"dir/edit.txt": b"old", "keep.txt": b"keep"})})
    archive_fs, _ = _mount_remote(fs, "/archives/a.zip", tmp_path)
    reads_before = len(fs.readers)

    archive_fs.refresh_from_source()

    assert len(fs.readers) == reads_before
    assert archive_fs.read(archive_fs.path("/keep.txt")).read(10) == b"keep"


def test_mkdir_is_implicit_no_op_on_writable_archive(tmp_path: Path) -> None:
    archive, fs = _mount(tmp_path)
    fs.mkdir(fs.path("/newdir"))
    with zipfile.ZipFile(archive) as z:
        assert sorted(z.namelist()) == ["dir/edit.txt", "keep.txt"]
    _write(fs, "/newdir/a.txt", b"a")
    assert fs.stat(fs.path("/newdir")).is_directory
    assert fs.read(fs.path("/newdir/a.txt")).read(10) == b"a"


def test_mkdir_nested_before_parent_has_members_is_allowed(tmp_path: Path) -> None:
    _, fs = _mount(tmp_path)
    fs.mkdir(fs.path("/a"))
    fs.mkdir(fs.path("/a/b"))
    _write(fs, "/a/b/c.txt", b"c")
    assert fs.stat(fs.path("/a/b")).is_directory


def test_mkdir_on_read_only_archive_raises_permission_error(tmp_path: Path) -> None:
    _, fs = _mount(tmp_path, "a.jar")
    with pytest.raises(PermissionError):
        fs.mkdir(fs.path("/newdir"))


def test_mkdir_existing_raises_file_exists(tmp_path: Path) -> None:
    _, fs = _mount(tmp_path)
    with pytest.raises(FileExistsError):
        fs.mkdir(fs.path("/dir"))
    with pytest.raises(FileExistsError):
        fs.mkdir(fs.path("/keep.txt"))


def test_mkdir_below_a_file_raises_not_a_directory(tmp_path: Path) -> None:
    _, fs = _mount(tmp_path)
    with pytest.raises(NotADirectoryError):
        fs.mkdir(fs.path("/keep.txt/sub"))


def test_rmdir_remove_rename_stay_unsupported(tmp_path: Path) -> None:
    _, fs = _mount(tmp_path)
    for call in (
        lambda: fs.rmdir(fs.path("/dir")),
        lambda: fs.remove(fs.path("/keep.txt")),
        lambda: fs.rename(fs.path("/keep.txt"), fs.path("/k2")),
    ):
        with pytest.raises(OSError, match="does not support"):
            call()


def test_write_member_keeps_tar_symlink_members(tmp_path: Path) -> None:
    source = tmp_path / "s.tar.gz"
    build_tar_with_symlink_tree(source)
    local = LocalFilesystem.singleton()
    fs = ArchiveFilesystem(local.path(tmp_path), LocalArchiveBacking(local.path(source)), work_dir=tmp_path / "work")

    def members() -> dict[str, tuple[bytes, str]]:
        with tarfile.open(source) as t:
            return {m.name: (m.type, m.linkname) for m in t.getmembers()}

    before = members()
    _write(fs, "/new.txt", b"n")
    after = members()
    assert {name: value for name, value in after.items() if name != "new.txt"} == before
    assert after["lnk"] == (tarfile.SYMTYPE, "real")
    assert fs.readlink(fs.path("/lnk")) == "real"


def test_write_keeps_zip_symlink_entry(tmp_path: Path) -> None:
    archive = tmp_path / "z.zip"
    with zipfile.ZipFile(archive, "w") as z:
        info = zipfile.ZipInfo("lnk")
        info.external_attr = 0o120777 << 16
        z.writestr(info, "keep.txt")
        z.writestr("keep.txt", b"keep")
    local = LocalFilesystem.singleton()
    fs = ArchiveFilesystem(local.path(tmp_path), LocalArchiveBacking(local.path(archive)), work_dir=tmp_path / "work")
    _write(fs, "/new.txt", b"n")
    with zipfile.ZipFile(archive) as z:
        assert z.getinfo("lnk").external_attr >> 16 == 0o120777
        assert z.read("lnk") == b"keep.txt"


def test_abort_removes_the_spool_when_flush_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    archive, fs = _mount(tmp_path)
    writer = fs.write(fs.path("/dir/edit.txt"))
    assert isinstance(writer, _MemberWriter)
    writer.write(b"new")
    spool = writer._path
    real_close = writer._exit_stack.close

    def flush_then_fail() -> None:
        real_close()
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(writer._exit_stack, "close", flush_then_fail)

    writer.abort()

    assert not spool.exists()
    with zipfile.ZipFile(archive) as z:
        assert z.read("dir/edit.txt") == b"old"


# ---------------------------------------------------------------------------
# A failed upload restores the local archive copy (CopiedArchiveBacking.commit)
# ---------------------------------------------------------------------------

_FORMATS = pytest.mark.parametrize("fmt", ["zip", "tar.gz"])


def _flaky_mount(tmp_path: Path, fmt: ArchiveFormat) -> tuple[FlakyUploadFs, str, ArchiveFilesystem]:
    """Mount a remote archive of *fmt* whose uploads fail while ``fs.error`` is set."""
    remote_path = "/archives/a.zip" if fmt == "zip" else "/archives/a.tar.gz"
    fs = FlakyUploadFs({remote_path: archive_bytes(fmt)})
    archive_fs, _ = _mount_remote(fs, remote_path, tmp_path)
    return fs, remote_path, archive_fs


def _listed_names(archive_fs: ArchiveFilesystem) -> set[str]:
    """The names directly under the mount's root, as its listing shows them."""

    async def collect() -> set[str]:
        return {vp.name async for vp in archive_fs.iterdir(archive_fs.path("/"))}

    return asyncio.run(collect())


def _remote_members(archive_fs: ArchiveFilesystem, fs: SchemeFs, remote_path: str, fmt: ArchiveFormat) -> dict[str, bytes]:
    """The members of the archive as stored on the remote *fs*."""
    return MountedArchive(archive_fs, lambda: _read_remote(fs, remote_path), fmt).members()


@_FORMATS
def test_failed_upload_lists_no_new_member(tmp_path: Path, fmt: ArchiveFormat) -> None:
    _, _, archive_fs = _flaky_mount(tmp_path, fmt)

    with pytest.raises(OSError, match="No space left"):
        _write(archive_fs, "/new.txt", b"n")

    assert "new.txt" not in _listed_names(archive_fs)


@_FORMATS
def test_failed_upload_keeps_the_old_member_content(tmp_path: Path, fmt: ArchiveFormat) -> None:
    fs, remote_path, archive_fs = _flaky_mount(tmp_path, fmt)

    with pytest.raises(OSError, match="No space left"):
        _write(archive_fs, "/dir/edit.txt", b"new")

    assert archive_fs.read(archive_fs.path("/dir/edit.txt")).read(10) == b"old"
    assert _remote_members(archive_fs, fs, remote_path, fmt) == INITIAL_MEMBERS


@_FORMATS
def test_write_after_a_failed_upload_succeeds(tmp_path: Path, fmt: ArchiveFormat) -> None:
    fs, remote_path, archive_fs = _flaky_mount(tmp_path, fmt)
    with pytest.raises(OSError, match="No space left"):
        _write(archive_fs, "/new.txt", b"n")

    fs.error = None
    _write(archive_fs, "/dir/edit.txt", b"newer")

    assert _remote_members(archive_fs, fs, remote_path, fmt) == {"dir/edit.txt": b"newer", "keep.txt": b"keep"}
    assert archive_fs.read(archive_fs.path("/dir/edit.txt")).read(10) == b"newer"


@_FORMATS
def test_failed_upload_restores_without_hard_links(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fmt: ArchiveFormat) -> None:
    fs, remote_path, archive_fs = _flaky_mount(tmp_path, fmt)
    link_attempts: list[str] = []

    def no_hard_links(_src: str, dst: str) -> None:
        link_attempts.append(str(dst))
        raise OSError(errno.EPERM, "hard links are not supported")

    monkeypatch.setattr(os, "link", no_hard_links)

    with pytest.raises(OSError, match="No space left"):
        _write(archive_fs, "/dir/edit.txt", b"new")

    assert link_attempts, "the backup should have been attempted as a hard link first"
    assert archive_fs.read(archive_fs.path("/dir/edit.txt")).read(10) == b"old"
    assert _remote_members(archive_fs, fs, remote_path, fmt) == INITIAL_MEMBERS


@_FORMATS
def test_failed_upload_leaves_nothing_in_the_work_directory(tmp_path: Path, fmt: ArchiveFormat) -> None:
    _, _, archive_fs = _flaky_mount(tmp_path, fmt)

    with pytest.raises(OSError, match="No space left"):
        _write(archive_fs, "/dir/edit.txt", b"new")

    assert list((tmp_path / "work").iterdir()) == []


def test_failed_backup_leaves_nothing_in_the_work_directory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A backup that cannot be made (no hard link, and the copy fails half way) is removed and changes nothing."""
    fs, remote_path, archive_fs = _flaky_mount(tmp_path, "zip")

    def no_hard_links(_src: str, _dst: str) -> None:
        raise OSError(errno.EPERM, "hard links are not supported")

    def partial_copy(_src: str, dst: str) -> None:
        Path(dst).write_bytes(b"partial")
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(os, "link", no_hard_links)
    monkeypatch.setattr(shutil, "copy2", partial_copy)

    with pytest.raises(OSError, match="No space left"):
        _write(archive_fs, "/dir/edit.txt", b"new")

    assert list((tmp_path / "work").iterdir()) == []
    assert archive_fs.read(archive_fs.path("/dir/edit.txt")).read(10) == b"old"
    assert _remote_members(archive_fs, fs, remote_path, "zip") == INITIAL_MEMBERS


def test_cancelled_upload_restores_the_archive_copy(tmp_path: Path) -> None:
    fs, remote_path, archive_fs = _flaky_mount(tmp_path, "zip")
    fs.error = asyncio.CancelledError()

    with pytest.raises(asyncio.CancelledError):
        _write(archive_fs, "/new.txt", b"n")

    assert "new.txt" not in _listed_names(archive_fs)
    assert _remote_members(archive_fs, fs, remote_path, "zip") == INITIAL_MEMBERS
    assert list((tmp_path / "work").iterdir()) == []


def test_failed_upload_of_a_nested_archive_restores_both_levels(tmp_path: Path) -> None:
    outer_root = tmp_path / "outer"
    outer_root.mkdir()
    inner_root = tmp_path / "inner"
    inner_root.mkdir()
    fs = FlakyUploadFs({"/archives/outer.zip": _zip_bytes({"inner.zip": archive_bytes("zip")})})
    outer_fs, _ = _mount_remote(fs, "/archives/outer.zip", outer_root)
    inner_source = outer_fs.path("/inner.zip")
    inner_copy = LocalCopy.create(inner_source, inner_root)
    inner_fs = ArchiveFilesystem(inner_source.parent, CopiedArchiveBacking(inner_copy), work_dir=inner_root / "work")

    with pytest.raises(OSError, match="No space left"):
        _write(inner_fs, "/dir/edit.txt", b"new")

    assert inner_fs.read(inner_fs.path("/dir/edit.txt")).read(10) == b"old"
    with zipfile.ZipFile(io.BytesIO(_read_remote(fs, "/archives/outer.zip"))) as z:
        assert z.read("inner.zip") == archive_bytes("zip")
    assert list((inner_root / "work").iterdir()) == []
    assert list((outer_root / "work").iterdir()) == []


def test_writing_until_close_or_abort(tmp_path: Path) -> None:
    fs = SchemeFs({"/archives/a.zip": _zip_bytes({"dir/edit.txt": b"old", "keep.txt": b"keep"})})
    archive_fs, _ = _mount_remote(fs, "/archives/a.zip", tmp_path)

    writer = archive_fs.write(archive_fs.path("/dir/edit.txt"))
    assert archive_fs.writing
    writer.write(b"new")
    writer.close()
    writer.abort()
    writer.close()
    assert not archive_fs.writing

    aborted = archive_fs.write(archive_fs.path("/keep.txt"))
    assert archive_fs.writing
    aborted.abort()
    aborted.close()
    assert not archive_fs.writing


def test_not_writing_after_a_failed_commit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fs = SchemeFs({"/archives/a.zip": _zip_bytes({"dir/edit.txt": b"old", "keep.txt": b"keep"})})
    archive_fs, _ = _mount_remote(fs, "/archives/a.zip", tmp_path)

    def full_disk(*_args: object) -> None:
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(archive_module, "rebuild_zip", full_disk)
    writer = archive_fs.write(archive_fs.path("/dir/edit.txt"))
    writer.write(b"new")
    with pytest.raises(OSError, match="No space left"):
        writer.close()

    assert not archive_fs.writing
    writer.close()
    writer.abort()
    assert not archive_fs.writing


def test_not_writing_when_the_writer_cannot_be_created(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _archive, archive_fs = _mount(tmp_path)

    def no_spool(*_args: object, **_kwargs: object) -> None:
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(archive_module.tempfile, "NamedTemporaryFile", no_spool)
    with pytest.raises(OSError, match="No space left"):
        archive_fs.write(archive_fs.path("/keep.txt"))

    assert not archive_fs.writing


def test_concurrent_writers_are_counted(tmp_path: Path) -> None:
    fs = SchemeFs({"/archives/a.zip": _zip_bytes({"dir/edit.txt": b"old", "keep.txt": b"keep"})})
    archive_fs, _ = _mount_remote(fs, "/archives/a.zip", tmp_path)

    first = archive_fs.write(archive_fs.path("/dir/edit.txt"))
    second = archive_fs.write(archive_fs.path("/keep.txt"))
    first.write(b"new")
    first.close()
    assert archive_fs.writing

    second.abort()
    assert not archive_fs.writing


def test_close_if_idle_leaves_a_busy_mount_open(tmp_path: Path) -> None:
    fs = SchemeFs({"/archives/a.zip": _zip_bytes({"dir/edit.txt": b"old", "keep.txt": b"keep"})})
    archive_fs, _ = _mount_remote(fs, "/archives/a.zip", tmp_path)

    writer = archive_fs.write(archive_fs.path("/dir/edit.txt"))
    assert archive_fs.close_if_idle(refuse_writes=True) is False
    writer.write(b"new")
    writer.close()
    with zipfile.ZipFile(io.BytesIO(_read_remote(fs, "/archives/a.zip"))) as z:
        assert z.read("dir/edit.txt") == b"new"

    assert archive_fs.close_if_idle(refuse_writes=True) is True
    with pytest.raises(OSError, match="closed"):
        archive_fs.write(archive_fs.path("/keep.txt"))


def test_failed_restore_keeps_the_backup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """When the upload fails and the restore fails too, the backup is the only copy of the old archive and stays."""
    _, _, archive_fs = _flaky_mount(tmp_path, "zip")
    real_replace = os.replace

    def failing_restore(src: str | os.PathLike[str], dst: str | os.PathLike[str]) -> None:
        if str(src).endswith(".previous"):
            raise OSError(errno.EIO, "restore failed")
        real_replace(src, dst)

    monkeypatch.setattr(os, "replace", failing_restore)

    with pytest.raises(OSError, match="restore failed"):
        _write(archive_fs, "/dir/edit.txt", b"new")

    backups = list(tmp_path.rglob("*.previous"))
    assert len(backups) == 1
    with zipfile.ZipFile(backups[0]) as z:
        assert {name: z.read(name) for name in z.namelist()} == INITIAL_MEMBERS
