"""A failed or cancelled copy or move into an archive member leaves the archive exactly as it was."""

from __future__ import annotations

import errno
import threading
from pathlib import Path

import pytest

from nova_navigator.filemanager.tasks import FileCopyOptions, copy_file, move_files
from nova_navigator.scheduler import TaskCancelled
from nova_navigator.vfs.filesystems import archive as archive_module
from tests._utils.archive_mounts import INITIAL_MEMBERS, ArchiveFormat, Location, mount_archive
from tests._utils.mock_filesystem import MockFilesystem

from .common import make_status, run_task

MOUNTS = pytest.mark.parametrize(
    ("location", "fmt"),
    [("local", "zip"), ("local", "tar.gz"), ("remote", "zip"), ("remote", "tar.gz")],
    ids=["local-zip", "local-tar.gz", "remote-zip", "remote-tar.gz"],
)
OVERWRITE = FileCopyOptions(overwrite="overwrite")


@MOUNTS
@pytest.mark.asyncio
async def test_failed_copy_keeps_the_old_member(location: Location, fmt: ArchiveFormat, tmp_path: Path) -> None:
    mounted = mount_archive(tmp_path, location, fmt)
    src_fs = MockFilesystem({"/src/new.txt": b"NEW"}, read_errors={"/src/new.txt": OSError(errno.EIO, "read failed")})

    with pytest.raises(OSError, match="read failed"):
        await run_task(lambda ctx: copy_file(ctx, src_fs.path("/src/new.txt"), mounted.fs.path("/dir/edit.txt"), OVERWRITE))

    assert mounted.members() == INITIAL_MEMBERS


@MOUNTS
@pytest.mark.asyncio
async def test_failed_copy_adds_no_member(location: Location, fmt: ArchiveFormat, tmp_path: Path) -> None:
    mounted = mount_archive(tmp_path, location, fmt)
    src_fs = MockFilesystem({"/src/new.txt": b"NEW"}, read_errors={"/src/new.txt": OSError(errno.EIO, "read failed")})

    with pytest.raises(OSError, match="read failed"):
        await run_task(lambda ctx: copy_file(ctx, src_fs.path("/src/new.txt"), mounted.fs.path("/dir/added.txt")))

    assert mounted.members() == INITIAL_MEMBERS


@MOUNTS
@pytest.mark.asyncio
async def test_cancelled_copy_keeps_the_old_member(location: Location, fmt: ArchiveFormat, tmp_path: Path) -> None:
    mounted = mount_archive(tmp_path, location, fmt)
    src_fs = MockFilesystem({"/src/new.txt": b"NEW"})
    cancel = threading.Event()
    cancel.set()

    with pytest.raises(TaskCancelled):
        await run_task(
            lambda ctx: copy_file(ctx, src_fs.path("/src/new.txt"), mounted.fs.path("/dir/edit.txt"), OVERWRITE),
            status=make_status(cancel_event=cancel),
        )

    assert mounted.members() == INITIAL_MEMBERS


@MOUNTS
@pytest.mark.asyncio
async def test_failed_move_keeps_source_and_member(location: Location, fmt: ArchiveFormat, tmp_path: Path) -> None:
    mounted = mount_archive(tmp_path, location, fmt)
    src_fs = MockFilesystem({"/src/new.txt": b"NEW"}, read_errors={"/src/new.txt": OSError(errno.EIO, "read failed")})

    with pytest.raises(OSError, match="read failed"):
        await run_task(lambda ctx: move_files(ctx, [src_fs.path("/src/new.txt")], mounted.fs.path("/dir/edit.txt"), OVERWRITE))

    assert src_fs.exists("/src/new.txt")
    assert mounted.members() == INITIAL_MEMBERS


@MOUNTS
@pytest.mark.asyncio
async def test_failed_member_write_commits_nothing(location: Location, fmt: ArchiveFormat, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    mounted = mount_archive(tmp_path, location, fmt)
    src_fs = MockFilesystem({"/src/new.txt": b"NEW"})

    def no_space(_self: archive_module._MemberWriter, _data: bytes) -> int:
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(archive_module._MemberWriter, "write", no_space)

    with pytest.raises(OSError, match="No space left on device") as excinfo:
        await run_task(lambda ctx: copy_file(ctx, src_fs.path("/src/new.txt"), mounted.fs.path("/dir/edit.txt"), OVERWRITE))

    assert excinfo.value.errno == errno.ENOSPC
    assert mounted.members() == INITIAL_MEMBERS


@MOUNTS
@pytest.mark.asyncio
async def test_failing_reader_close_commits_nothing(location: Location, fmt: ArchiveFormat, tmp_path: Path) -> None:
    mounted = mount_archive(tmp_path, location, fmt)
    src_fs = MockFilesystem(
        {"/src/new.txt": b"NEW"},
        read_close_errors={"/src/new.txt": OSError(errno.EIO, "close failed")},
    )

    with pytest.raises(OSError, match="close failed"):
        await run_task(lambda ctx: copy_file(ctx, src_fs.path("/src/new.txt"), mounted.fs.path("/dir/edit.txt"), OVERWRITE))

    assert mounted.members() == INITIAL_MEMBERS


@MOUNTS
@pytest.mark.asyncio
async def test_close_failure_after_a_full_write_is_reported(location: Location, fmt: ArchiveFormat, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    mounted = mount_archive(tmp_path, location, fmt)
    src_fs = MockFilesystem({"/src/new.txt": b"NEW"})

    def commit_fails(_member: str, _spool: Path) -> None:
        raise OSError(errno.EIO, "commit failed")

    monkeypatch.setattr(mounted.fs, "_commit_member", commit_fails)

    with pytest.raises(OSError, match="commit failed"):
        await run_task(lambda ctx: copy_file(ctx, src_fs.path("/src/new.txt"), mounted.fs.path("/dir/edit.txt"), OVERWRITE))

    assert mounted.members() == INITIAL_MEMBERS


@pytest.mark.asyncio
async def test_failed_copy_to_a_plain_destination_still_removes_it() -> None:
    src_fs = MockFilesystem({"/src/new.txt": b"NEW"})
    dst_fs = MockFilesystem(
        {"/home/user/other.txt": b"original"},
        write_errors={"/home/user/other.txt": OSError(errno.ENOSPC, "No space left on device")},
    )

    with pytest.raises(OSError, match="No space left"):
        await run_task(
            lambda ctx: copy_file(ctx, src_fs.path("/src/new.txt"), dst_fs.path("/home/user/other.txt"), OVERWRITE),
        )

    assert not dst_fs.exists("/home/user/other.txt")
