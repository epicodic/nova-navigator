"""Where an archive mount's bytes live and how a rebuilt archive is committed."""

from __future__ import annotations

import os
import shutil
from abc import ABC, abstractmethod
from pathlib import Path
from typing import TYPE_CHECKING

from ..vfs.vpath import VPath

if TYPE_CHECKING:
    # Only used in annotations below; a module-level import would cycle back through
    # nova_navigator.vfs.local_copy -> nova_navigator.vfs.filesystems.archive -> this module.
    from ..vfs.local_copy import LocalCopy

_CHUNK = 1024 * 1024


class ArchiveBacking(ABC):
    """Local archive bytes plus the operation that publishes a rebuilt archive."""

    @property
    @abstractmethod
    def source(self) -> VPath:
        """The archive file in its original filesystem."""

    @property
    @abstractmethod
    def local_path(self) -> Path:
        """Local file the archive reader opens."""

    @abstractmethod
    def prepare_write(self) -> None:
        """Make local_path current with the source before a rebuild."""

    @abstractmethod
    def commit(self, rebuilt: Path) -> None:
        """Publish *rebuilt* as the new archive; *rebuilt* is consumed."""


class LocalArchiveBacking(ArchiveBacking):
    """Archive mounted directly from a local file; commit replaces it in place."""

    def __init__(self, source: VPath) -> None:
        self._source = source

    @property
    def source(self) -> VPath:
        return self._source

    @property
    def local_path(self) -> Path:
        return Path(self._source.path)

    def prepare_write(self) -> None:
        pass

    def commit(self, rebuilt: Path) -> None:
        writer = self._source.filesystem.write_atomic(self._source)
        try:
            with rebuilt.open("rb") as reader:
                while chunk := reader.read(_CHUNK):
                    writer.write(chunk)
        except BaseException:
            writer.abort()
            raise
        writer.close()
        rebuilt.unlink()


class CopiedArchiveBacking(ArchiveBacking):
    """Archive mounted from a LocalCopy of a remote archive file."""

    def __init__(self, copy: LocalCopy) -> None:
        self._copy = copy

    @property
    def source(self) -> VPath:
        return self._copy.source

    @property
    def local_path(self) -> Path:
        return self._copy.path

    @property
    def copy(self) -> LocalCopy:
        """The underlying local copy of the archive file."""
        return self._copy

    def prepare_write(self) -> None:
        if self._copy.source_changed():
            self._copy.refresh()

    def commit(self, rebuilt: Path) -> None:
        """Replace the local copy with *rebuilt*, then upload it.

        If anything fails, including a cancellation, the local copy is put back as it was, so the
        mount keeps showing the old archive and a later write does not see a phantom change.
        """
        copy_path = self._copy.path
        backup = rebuilt.with_name(rebuilt.name + ".previous")
        keep_backup = False
        try:
            _keep_previous(copy_path, backup)
            try:
                rebuilt.replace(copy_path)
                self._copy.write_back()
            except BaseException:
                # If the restore fails, the backup is the only copy of the old archive and must stay.
                keep_backup = True
                os.replace(backup, copy_path)
                keep_backup = False
                raise
        finally:
            if not keep_backup:
                backup.unlink(missing_ok=True)


def _keep_previous(path: Path, backup: Path) -> None:
    """Make *backup* hold the bytes of *path* as they are now, so a later replace of *path* can be undone.

    A hard link is enough because the copy is only ever replaced, never written in place. A
    filesystem without hard links gets a real copy instead.
    """
    try:
        os.link(path, backup)
    except OSError:
        shutil.copy2(path, backup)
