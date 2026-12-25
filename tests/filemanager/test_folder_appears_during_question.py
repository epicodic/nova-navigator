"""A real folder that appears at the destination while the overwrite question is open is never set aside or replaced."""

import asyncio
import os
from pathlib import Path
from typing import Any

import pytest

from nova_navigator.filemanager import tasks
from nova_navigator.filemanager.tasks import FileCopyOptions, copy_files
from nova_navigator.vfs.filesystems.local import LocalFilesystem
from nova_widgets import Response

from .common import make_status, run_task

_KEPT = b"important"


def _replace_with_folder_while_asked(monkeypatch: pytest.MonkeyPatch, entry: Path) -> None:
    """Replace *entry* with a folder holding a file, once the overwrite question is answered yes."""
    original = tasks._overwrite_allowed

    async def swap_then_allow(*args: Any, **kwargs: Any) -> bool:
        os.remove(entry)
        entry.mkdir()
        (entry / "important").write_bytes(_KEPT)
        return await original(*args, **kwargs)

    monkeypatch.setattr(tasks, "_overwrite_allowed", swap_then_allow)


async def _copy(src: Path, dst_dir: Path, options: FileCopyOptions) -> None:
    fs = LocalFilesystem()
    await asyncio.wait_for(
        run_task(lambda ctx: copy_files(ctx, [fs.path(src)], fs.path(dst_dir), options), [Response.YES], make_status()),
        timeout=20,
    )


@pytest.mark.asyncio
async def test_folder_appearing_where_a_file_was_is_kept_and_the_copy_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "src" / "d").mkdir(parents=True)
    (tmp_path / "src" / "d" / "f").write_bytes(b"new")
    dst_dir = tmp_path / "dst"
    dst_dir.mkdir()
    (dst_dir / "d").write_bytes(b"old")
    _replace_with_folder_while_asked(monkeypatch, dst_dir / "d")

    with pytest.raises(IsADirectoryError):
        await _copy(tmp_path / "src" / "d", dst_dir, FileCopyOptions(overwrite="ask"))

    assert (dst_dir / "d" / "important").read_bytes() == _KEPT
    assert sorted(os.listdir(dst_dir)) == ["d"]


@pytest.mark.asyncio
async def test_folder_appearing_where_a_link_target_file_was_is_kept_and_the_link_copy_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "src").mkdir()
    os.symlink("target", tmp_path / "src" / "l")
    dst_dir = tmp_path / "dst"
    dst_dir.mkdir()
    (dst_dir / "l").write_bytes(b"old")
    _replace_with_folder_while_asked(monkeypatch, dst_dir / "l")

    with pytest.raises(IsADirectoryError):
        await _copy(tmp_path / "src" / "l", dst_dir, FileCopyOptions(overwrite="ask"))

    assert (dst_dir / "l" / "important").read_bytes() == _KEPT
    assert sorted(os.listdir(dst_dir)) == ["l"]
