"""Shared helpers that mount a small archive, local or behind a remote, for write tests."""

from __future__ import annotations

import io
import tarfile
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from nova_navigator.archive.backing import CopiedArchiveBacking, LocalArchiveBacking
from nova_navigator.vfs.filesystems.archive import ArchiveFilesystem
from nova_navigator.vfs.filesystems.local import LocalFilesystem
from nova_navigator.vfs.local_copy import LocalCopy

from .local_copy_helpers import SchemeFs

Location = Literal["local", "remote"]
ArchiveFormat = Literal["zip", "tar.gz"]

INITIAL_MEMBERS = {"dir/edit.txt": b"old", "keep.txt": b"keep"}


@dataclass(frozen=True)
class MountedArchive:
    """An archive mounted read-write, plus a way to read the archive as currently stored."""

    fs: ArchiveFilesystem
    stored: Callable[[], bytes]
    fmt: ArchiveFormat

    def members(self) -> dict[str, bytes]:
        """The file members of the archive as currently stored."""
        data = self.stored()
        if self.fmt == "zip":
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                return {name: z.read(name) for name in z.namelist()}
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as t:
            files: dict[str, bytes] = {}
            for member in t.getmembers():
                if member.isfile():
                    fobj = t.extractfile(member)
                    assert fobj is not None
                    files[member.name] = fobj.read()
            return files


def archive_bytes(fmt: ArchiveFormat, members: dict[str, bytes] = INITIAL_MEMBERS) -> bytes:
    """Build an archive of *fmt* holding *members*."""
    buffer = io.BytesIO()
    if fmt == "zip":
        with zipfile.ZipFile(buffer, "w") as z:
            for name, data in members.items():
                z.writestr(name, data)
    else:
        with tarfile.open(fileobj=buffer, mode="w:gz") as t:
            for name, data in members.items():
                info = tarfile.TarInfo(name)
                info.size = len(data)
                t.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


def mount_archive(tmp_path: Path, location: Location, fmt: ArchiveFormat) -> MountedArchive:
    """Mount an archive of *fmt* with its own file under *tmp_path*, locally or as a remote copy."""
    name = "a.zip" if fmt == "zip" else "a.tar.gz"
    data = archive_bytes(fmt)
    if location == "local":
        archive = tmp_path / name
        archive.write_bytes(data)
        local = LocalFilesystem.singleton()
        fs = ArchiveFilesystem(local.path(tmp_path), LocalArchiveBacking(local.path(archive)), work_dir=tmp_path / "work")
        return MountedArchive(fs, archive.read_bytes, fmt)
    remote = SchemeFs({f"/archives/{name}": data})
    remote_path = remote.path(f"/archives/{name}")
    copy = LocalCopy.create(remote_path, tmp_path)
    fs = ArchiveFilesystem(remote_path.parent, CopiedArchiveBacking(copy), work_dir=tmp_path / "work")
    return MountedArchive(fs, lambda: _read_all(remote, f"/archives/{name}"), fmt)


def _read_all(fs: SchemeFs, path: str) -> bytes:
    reader = fs.read(fs.path(path))
    chunks: list[bytes] = []
    while chunk := reader.read(65536):
        chunks.append(chunk)
    reader.close()
    return b"".join(chunks)
