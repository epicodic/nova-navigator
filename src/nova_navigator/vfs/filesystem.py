from __future__ import annotations

import contextlib
import tempfile
import threading
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import ExitStack, asynccontextmanager
from dataclasses import dataclass
from pathlib import PurePath
from typing import Protocol, runtime_checkable

from .types import ExecResult, Stat
from .vpath import VPath


class StreamReaderLike(Protocol):
    """Protocol for objects that can read binary data in fixed-size chunks."""

    def read(self, size: int) -> bytes: ...
    def close(self) -> None: ...


class StreamWriterLike(Protocol):
    """Protocol for objects that can write binary data."""

    def write(self, data: bytes) -> int: ...
    def close(self) -> None: ...


@runtime_checkable
class AtomicWriterLike(Protocol):
    """Writer whose ``close()`` publishes all data at once and ``abort()`` discards it.

    Callers must call exactly one of ``close()`` or ``abort()`` — typically ``abort()``
    from an ``except`` block when writing fails partway through. Use :func:`finish_writer`
    to do that.
    """

    def write(self, data: bytes) -> int: ...
    def close(self) -> None: ...
    def abort(self) -> None: ...


def finish_writer(writer: StreamWriterLike, *, failed: bool) -> None:
    """Finish *writer* after a copy: discard an atomic writer when *failed*, otherwise close it.

    An atomic writer aborted here keeps its destination unchanged. An error from ``abort()``
    is suppressed so it cannot replace the error that caused the abort. Any other writer is closed,
    as before, whether or not the copy failed.
    """
    if failed and isinstance(writer, AtomicWriterLike):
        with contextlib.suppress(Exception):
            writer.abort()
        return
    writer.close()


class _SpooledAtomicWriter:
    """Default atomic writer: spool locally, upload through ``write()`` on close.

    This is only as atomic as the backend's :meth:`Filesystem.write`: for backends
    whose ``write()`` truncates the destination before writing, a failure partway
    through the upload can leave a partial file in place. Backends that can do
    better (e.g. rename-based replacement) should override :meth:`Filesystem.write_atomic`
    for true all-or-nothing semantics.
    """

    def __init__(self, filesystem: Filesystem, path: VPath) -> None:
        self._filesystem = filesystem
        self._path = path
        with ExitStack() as stack:
            self._spool = stack.enter_context(tempfile.TemporaryFile())
            self._exit_stack = stack.pop_all()
        self._done = False

    def write(self, data: bytes) -> int:
        return self._spool.write(data)

    def close(self) -> None:
        if self._done:
            return
        self._done = True
        try:
            self._spool.seek(0)
            writer = self._filesystem.write(self._path)
            failed = True
            try:
                while chunk := self._spool.read(1024 * 1024):
                    writer.write(chunk)
                failed = False
            finally:
                finish_writer(writer, failed=failed)
        finally:
            self._exit_stack.close()

    def abort(self) -> None:
        if not self._done:
            self._done = True
            self._exit_stack.close()


@dataclass(frozen=True)
class FilesystemCapabilities:
    """Runtime capabilities of a filesystem instance."""

    streaming_iterdir: bool = False
    """True if iterdir yields items incrementally before all entries are ready.

    False means all items arrive in a single burst.
    The browser uses this flag to decide whether to show a spinner.
    """

    watch: bool = False
    """True if the filesystem can notify on directory changes."""

    symlinks: bool = False
    """True if this filesystem instance supports symbolic links."""

    permissions: bool = False
    """True if this filesystem instance exposes POSIX permission bits."""

    commands: bool = False
    """True if shell commands can be run with :meth:`Filesystem.exec_command`."""

    read_only: bool = False
    """True if the filesystem does not allow changes to its contents."""

    rename_replaces: bool = False
    """True if :meth:`Filesystem.rename` of a non-directory atomically replaces an existing destination entry."""

    move_aside_writes: bool = False
    """True if an existing regular file can be moved aside and a new file created at its name.

    Such a filesystem supports :meth:`Filesystem.is_regular_file`, :meth:`Filesystem.check_writable` and
    :meth:`Filesystem.create_file`.
    """


class Filesystem(ABC):
    """Abstract base class for virtual filesystem implementations.

    Subclasses provide access to local disks, remote SSH hosts, archives, and
    other storage backends through a uniform path-oriented interface.  All path
    arguments must be :class:`~nova_navigator.vfs.vpath.VPath` instances that
    belong to *this* filesystem instance; :meth:`_assert_vpath` enforces this
    invariant.
    """

    def _assert_vpath(self, path: VPath) -> None:
        if path.filesystem != self:
            raise ValueError(f"VPath {path} does not belong to filesystem {self}")

    @property
    def capabilities(self) -> FilesystemCapabilities:
        """Return the runtime capabilities of this filesystem instance."""
        return FilesystemCapabilities()

    @property
    def scheme(self) -> str:
        """Short name of the filesystem type, e.g. ``"local"`` or ``"ssh"``.

        User-facing configuration (for example the user menu ``on`` field) matches against this value.
        """
        return ""

    def exec_command(
        self,
        command: str,
        cwd: VPath,
        should_cancel: Callable[[], bool] | None = None,
    ) -> ExecResult:
        """Run *command* with ``sh -c`` in *cwd* and wait for it to finish.

        Stdin is closed, stdout and stderr are merged, and only the last
        ``OUTPUT_TAIL_LIMIT`` bytes of output are kept.
        *should_cancel* is polled while the command runs; when it returns True the
        command is terminated and the result has ``exit_code == -1``.
        Only available when ``capabilities.commands`` is True.

        Raises:
            NotImplementedError: This filesystem cannot run commands.
        """
        raise NotImplementedError(f"{type(self).__name__} cannot run commands")

    def path(self, p: str | PurePath) -> VPath:
        """Create a :class:`~nova_navigator.vfs.vpath.VPath` bound to this filesystem."""
        return VPath(str(p), self)

    def uri_for_path(self, path: PurePath) -> str:
        """Return the URI string for *path* on this filesystem.

        The default implementation returns a home-relative path (``~/…``) when the
        path is inside the home directory, falling back to the absolute path string.
        Override in subclasses to include a scheme and authority, e.g. ``ssh://…``.
        """
        home = self.home()
        try:
            rel_path = path.relative_to(home.path)
            return str("~" / rel_path)
        except ValueError:
            return str(path)

    def resolve_link(self, path: VPath) -> VPath:
        """Return the resolved target path of the symbolic link at *path*."""
        self._assert_vpath(path)
        target = self.readlink(path)
        if target.startswith("/"):
            return self.path(target)
        return self.parent(path) / target

    def is_same_storage(self, other: Filesystem) -> bool:
        """Return True if a path means the same entry on this filesystem and on *other*."""
        return self == other

    @abstractmethod
    def is_same_device(self, path1: VPath, path2: VPath) -> bool:
        """Return True if *path1* and *path2* are on the same device (filesystem)."""

    @abstractmethod
    def cwd(self) -> VPath:
        """Return the current working directory path."""

    @abstractmethod
    def root(self) -> VPath:
        """Return the root directory path."""

    @abstractmethod
    def home(self) -> VPath:
        """Return the home directory path."""

    @abstractmethod
    def iterdir(
        self,
        path: VPath,
        *,
        cancel: threading.Event | None = None,
    ) -> AsyncIterator[VPath]:
        """Yield directory entries as they arrive, with stat pre-populated.

        Each yielded VPath has ``_stat`` already set from data bundled in the
        listing response; no separate ``stat()`` call is needed for the listing.
        Implementations must check ``cancel.is_set()`` between batches and stop
        cleanly when it is set.
        """

    @asynccontextmanager
    async def watch(
        self,
        path: VPath,
        callback: Callable[[VPath], Awaitable[None]],
    ) -> AsyncIterator[None]:
        """Async context manager that invokes callback when path changes.

        The default implementation is a no-op.
        Subclasses that support watching override this method and set
        ``capabilities.watch = True``.
        """
        yield  # default no-op; subclasses override

    @abstractmethod
    def stat(self, path: VPath) -> Stat:
        """Return the stats associated with the path."""

    @abstractmethod
    def parent(self, path: VPath) -> VPath:
        """Return the parent path of the given path."""

    @abstractmethod
    def read(self, path: VPath) -> StreamReaderLike:
        """Return a stream reader for the given path."""

    @abstractmethod
    def write(self, path: VPath) -> StreamWriterLike:
        """Return a stream writer for the given path."""

    @abstractmethod
    def remove(self, path: VPath) -> None:
        """Remove the file at the given path."""

    @abstractmethod
    def rename(self, src_path: VPath, dst_path: VPath) -> None:
        """Rename the file at *src_path* to *dst_path*."""

    @abstractmethod
    def rmdir(self, path: VPath) -> None:
        """Remove the directory at the given path (must be empty)."""

    @abstractmethod
    def mkdir(self, path: VPath) -> None:
        """Create a directory at the given path.

        If the directory already exists, FileExistsError is raised.
        If a parent directory in the path does not exist, FileNotFoundError is raised.
        """

    @abstractmethod
    def copy_stat(self, path: VPath, stat: Stat) -> None:
        """Apply file attributes from *stat* (modification time, permissions) to *path*.

        Filesystems that do not support setting attributes (e.g. read-only archive
        filesystems) should implement this as a no-op.
        """

    @abstractmethod
    def refresh(self, path: VPath | None = None) -> None:
        """Discard any cached data for *path* (or all cached data if *path* is None).

        The next read after this call will fetch fresh data from the source.
        Filesystems without caching should implement this as a no-op.
        """

    @abstractmethod
    def readlink(self, path: VPath) -> str:
        """Return the target text of the symbolic link at *path*, exactly as stored.

        Undecodable bytes are surrogate-escaped (``os.fsdecode`` style) so the text round-trips through :meth:`symlink`.
        Raises ``OSError`` if *path* is not a symbolic link.
        """

    @abstractmethod
    def supports_symlinks(self) -> bool:
        """Return True if :meth:`symlink` can create symbolic links on this filesystem."""

    @abstractmethod
    def symlink(self, path: VPath, target: str) -> None:
        """Create a symbolic link at *path* whose target text is *target*.

        The text is stored unchanged and the target need not exist.
        Raises ``FileExistsError`` (or ``OSError``) if *path* exists and ``OSError(ENOTSUP)`` if links are unsupported.
        """

    def real_path(self, path: VPath) -> VPath | None:
        """Return the canonical path of *path* with every symbolic link resolved, or ``None`` if this filesystem cannot tell.

        Raises ``FileNotFoundError`` or ``OSError`` if the path cannot be resolved (broken or looping link).
        """
        self._assert_vpath(path)
        return None

    def unwrap(self) -> Filesystem:
        """Return the concrete filesystem behind any wrapper layers.

        Base implementation returns ``self``.
        Wrapper filesystems (e.g. ``RemoteFilesystem``) override this to
        delegate to their inner filesystem recursively.
        """
        return self

    def write_atomic(self, path: VPath) -> AtomicWriterLike:
        """Return a writer that replaces *path* in one step on ``close()``.

        ``abort()`` discards the data and leaves *path* untouched. The default
        spools to a local temporary file and uploads with :meth:`write`; this is
        only as atomic as :meth:`write` itself, so a mid-upload failure may leave
        a partial destination for backends whose ``write()`` truncates. Backends
        that can guarantee true atomicity (e.g. via rename) should override this.
        """
        self._assert_vpath(path)
        return _SpooledAtomicWriter(self, path)

    def stat_uncached(self, path: VPath) -> Stat:
        """Return the current :class:`Stat` of *path*, never answered from a cache.

        The default is :meth:`stat`. Backends whose ``stat`` can be stale (listing caches, reader
        snapshots) override this to ask the underlying source.
        """
        return self.stat(path)

    def version_tag(self, path: VPath) -> str | None:
        """Opaque token that changes whenever *path* is rewritten or replaced; None if unavailable."""
        self._assert_vpath(path)
        return None

    def is_regular_file(self, path: VPath) -> bool:
        """Return True if *path* is a regular file, following links; only with ``move_aside_writes``."""
        raise NotImplementedError(f"{type(self).__name__} cannot tell regular files")

    def check_writable(self, path: VPath) -> None:
        """Raise the error a write to the existing regular file *path* would raise, without changing it.

        Only with ``move_aside_writes``. The file is opened for writing without truncation.
        """
        raise NotImplementedError(f"{type(self).__name__} cannot probe writability")

    def create_file(self, path: VPath, mode: int, like: VPath | None = None) -> StreamWriterLike:
        """Create a new file exclusively at *path* and return a writer for it; only with ``move_aside_writes``.

        The file gets *mode* before any data is written, and is never more permissive than *mode* at any moment.
        *like* is the entry the file replaces (already moved aside); filesystems that keep ACLs copy it from there.
        Raises ``FileExistsError`` when *path* exists on a local filesystem; SSH raises a plain ``OSError`` for an existing name.
        """
        raise NotImplementedError(f"{type(self).__name__} cannot create files exclusively")
