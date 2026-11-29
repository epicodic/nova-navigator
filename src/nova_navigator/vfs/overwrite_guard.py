"""Guards that keep an existing destination entry when a write or replacement fails.

An existing regular file on a filesystem with ``move_aside_writes`` is moved to a hidden sibling, a new file is
created at its name, and the sibling is deleted only after the new file was written and closed.
On any failure the new file is removed and the sibling is moved back, so the old file keeps its inode.
"""

from __future__ import annotations

import contextlib
import errno
import logging
import secrets
from collections.abc import Iterator
from dataclasses import dataclass
from stat import S_ISGID, S_ISUID, S_IXGRP

from .filesystem import StreamWriterLike
from .local_copy import MAX_LINK_HOPS
from .vpath import VPath

_logger = logging.getLogger(__name__)


class RestoreError(OSError):
    """Raised when a failed replacement could not put the old entry back.

    The message names the place where the old entry still is.
    """


_ASIDE_NAME_BYTES = 200


def _aside_path(path: VPath) -> VPath:
    """Return a hidden sibling name that the old entry at *path* is kept under while it is set aside."""
    stem = path.name.encode("utf-8", "surrogateescape")[:_ASIDE_NAME_BYTES].decode("utf-8", "surrogateescape")
    return path.parent / f".{stem}.{secrets.token_hex(4)}.nn-old"


def _put_back(path: VPath, aside: VPath, cause: BaseException) -> None:
    """Rename the set-aside entry back to *path*; never overwrite what is there now.

    Raises RestoreError, naming where the old entry is, when *path* is occupied or the rename fails.
    """
    message = f"Restore failed, old entry is in {aside.uri}: {path.uri}"
    try:
        path.filesystem.stat_uncached(path)
    except FileNotFoundError:
        pass
    except OSError as exc:
        raise RestoreError(message) from exc
    else:
        raise RestoreError(message) from cause
    try:
        path.filesystem.rename(aside, path)
    except OSError as exc:
        raise RestoreError(message) from exc


def _renamed(path: VPath, aside: VPath) -> bool | None:
    """Tell whether the entry is now at *aside* and not at *path*: True, False, or None when that cannot be told."""
    try:
        path.filesystem.stat_uncached(aside)
        aside_exists = True
    except FileNotFoundError:
        aside_exists = False
    except OSError:
        return None
    try:
        path.filesystem.stat_uncached(path)
        path_exists = True
    except FileNotFoundError:
        path_exists = False
    except OSError:
        return None
    if aside_exists and not path_exists:
        return True
    if path_exists and not aside_exists:
        return False
    return None


def _move_aside(path: VPath, aside: VPath) -> None:
    """Rename *path* to *aside*. When the rename raises, the old entry is put back if the rename did happen.

    The original error is raised once the entry is in place again, or when the rename did not happen. Raises
    RestoreError, naming the aside path and chained from the original error, when that cannot be confirmed or undone.
    """
    try:
        path.filesystem.rename(path, aside)
    except OSError as exc:
        renamed = _renamed(path, aside)
        if renamed is False:
            raise
        message = f"Move aside failed, old entry may be in {aside.uri}: {path.uri}"
        if renamed is None:
            raise RestoreError(message) from exc
        try:
            path.filesystem.rename(aside, path)
        except OSError:
            raise RestoreError(message) from exc
        raise


def _discard_aside(aside: VPath) -> None:
    """Delete a set-aside entry after its replacement succeeded; a failure is only logged."""
    try:
        aside.filesystem.remove(aside)
    except OSError:
        _logger.warning("Could not remove the set-aside entry %s", aside.uri, exc_info=True)


@contextlib.contextmanager
def set_aside(path: VPath, *, exists: bool) -> Iterator[VPath | None]:
    """Run the body in place of the entry at *path*, keeping that entry until the body succeeds.

    The old entry is renamed to a hidden sibling first, and the body receives that sibling's path.
    On success it is deleted; on any failure, including an interrupt, it is renamed back.
    When *exists* is False nothing is moved, the body runs unchanged and receives None.
    """
    if not exists:
        yield None
        return
    aside = _aside_path(path)
    _move_aside(path, aside)
    try:
        yield aside
    except BaseException as exc:
        _put_back(path, aside, exc)
        raise
    _discard_aside(aside)


def write_mode(mode: int) -> int:
    """Return the permission bits a write keeps: setuid is dropped, and setgid too when group execute is set."""
    kept = mode & ~S_ISUID
    if kept & S_IXGRP:
        kept &= ~S_ISGID
    return kept


@dataclass
class Destination:
    """A destination opened by :func:`open_destination`.

    The caller writes through *writer*, closes it, and then calls exactly one of :meth:`commit` (success) or
    :meth:`rollback` (failure). Nothing is moved when *target* is None.
    """

    writer: StreamWriterLike
    remove_partial: bool
    """True when a failed write may remove the destination (a write that is not moved aside), as before."""
    target: VPath | None = None
    aside: VPath | None = None

    def commit(self) -> None:
        """Delete the old file: the new one was written and closed. A failure to delete it is only logged."""
        if self.aside is not None:
            _discard_aside(self.aside)
            self.aside = None

    def rollback(self, cause: BaseException) -> None:
        """Remove the new file and move the old one back to its name; *cause* is the error that caused the rollback.

        Raises RestoreError, chained from *cause* or from the failing step, when the old file cannot be put back.
        """
        if self.aside is None or self.target is None:
            return
        with contextlib.suppress(OSError):
            self.target.filesystem.remove(self.target)
        _put_back(self.target, self.aside, cause)
        self.aside = None


def _existing_target(dst: VPath) -> VPath | None:
    """Return the regular file that a write through *dst* replaces, following links, or None if there is none.

    The link itself is never returned: a write goes to the file the links lead to, and the links stay unchanged.
    """
    target = dst
    for _ in range(MAX_LINK_HOPS + 1):
        try:
            link_stat = target.filesystem.stat_uncached(target)
        except FileNotFoundError:
            return None
        if not link_stat.is_symlink:
            return target
        target = target.parent / target.filesystem.readlink(target)
    raise OSError(errno.ELOOP, "Too many levels of symbolic links", str(dst.path))


def open_destination(dst: VPath) -> Destination:
    """Open *dst* for writing a new file, keeping the existing file there until the new one is complete.

    Filesystems without ``move_aside_writes`` write in place as before.
    A missing or broken link is written as before. A directory or a non-regular file (FIFO, device, socket) is
    written without being moved or removed. Otherwise the existing file is probed for writability (nothing changed on
    failure), moved aside, and a new file is created at its name with the old mode.
    """
    filesystem = dst.filesystem
    if not filesystem.capabilities.move_aside_writes:
        return Destination(filesystem.write(dst), remove_partial=True)
    try:
        dst_stat = filesystem.stat_uncached(dst)
    except FileNotFoundError:
        return Destination(filesystem.write(dst), remove_partial=True)
    if dst_stat.is_broken_symlink:
        return Destination(filesystem.write(dst), remove_partial=True)
    if dst_stat.is_directory or not filesystem.is_regular_file(dst):
        return Destination(filesystem.write(dst), remove_partial=False)
    filesystem.check_writable(dst)
    target = _existing_target(dst)
    if target is None:
        return Destination(filesystem.write(dst), remove_partial=False)
    mode = write_mode(filesystem.stat_uncached(target).mode)
    aside = _aside_path(target)
    _move_aside(target, aside)
    try:
        writer = filesystem.create_file(target, mode, aside)
    except BaseException as exc:
        _put_back(target, aside, exc)
        raise
    return Destination(writer, remove_partial=False, target=target, aside=aside)
