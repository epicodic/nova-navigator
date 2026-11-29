"""RemoteFilesystem — wraps any Filesystem under a ``remote://name`` URI."""

from __future__ import annotations

import threading
from collections.abc import AsyncIterator, Callable
from pathlib import PurePath
from typing import override

from nova_navigator.vfs.filesystem import (
    AtomicWriterLike,
    Filesystem,
    FilesystemCapabilities,
    StreamReaderLike,
    StreamWriterLike,
)
from nova_navigator.vfs.types import ExecResult, Stat
from nova_navigator.vfs.vpath import VPath


def _rebind(path: VPath, filesystem: Filesystem) -> VPath:
    """Return a copy of *path* bound to *filesystem*, keeping its cached stat."""
    bound = VPath(path.path, filesystem)
    bound._stat = path._stat
    return bound


class RemoteFilesystem(Filesystem):
    """Wraps a concrete Filesystem and presents it under a ``remote://name`` URI.

    All filesystem operations are delegated to the inner filesystem with VPath
    re-binding so that paths stay consistent across the wrapper boundary.
    ``__getattr__`` provides a safety-net fallback for any attributes not
    explicitly overridden (non-abstract methods added in the future, etc.).
    """

    def __init__(self, name: str, inner: Filesystem) -> None:
        self._remote_name = name
        self._inner = inner

    def __getattr__(self, attr: str) -> object:
        return getattr(self._inner, attr)

    def __repr__(self) -> str:
        return f"RemoteFilesystem({self._remote_name!r}, {self._inner!r})"

    def __eq__(self, value: object) -> bool:
        """Equal when both wrap equal inner filesystems (the same connection), whatever the remote name."""
        return isinstance(value, RemoteFilesystem) and self._inner == value._inner

    def __hash__(self) -> int:
        return hash(self._inner)

    @override
    def unwrap(self) -> Filesystem:
        return self._inner.unwrap()

    # ------------------------------------------------------------------
    # Path re-binding helpers
    # ------------------------------------------------------------------

    def _to_inner(self, path: VPath) -> VPath:
        """Return *path* rebound to the inner filesystem when it belongs to this wrapper.

        A path on any other filesystem is returned unchanged, so the inner filesystem sees the real location.
        """
        if path.filesystem != self:
            return path
        return _rebind(path, self._inner)

    def _to_peer_inner(self, path: VPath) -> VPath:
        """Return *path* rebound to the inner filesystem of its own wrapper, for paths that may belong to another remote.

        Used by the two-path methods: a destination on another named remote is judged by that remote's inner
        filesystem, and a path on a plain filesystem is returned unchanged.
        """
        fs = path.filesystem
        if isinstance(fs, RemoteFilesystem):
            return _rebind(path, fs._inner)
        return path

    def _from_inner(self, path: VPath) -> VPath:
        """Return a copy of *path* bound to this filesystem."""
        outer_path = VPath(path.path, self)
        outer_path._stat = path._stat
        return outer_path

    # ------------------------------------------------------------------
    # URI override
    # ------------------------------------------------------------------

    @override
    def uri_for_path(self, path: PurePath) -> str:
        return f"remote://{self._remote_name}{path}"

    # ------------------------------------------------------------------
    # Capabilities (non-abstract, must explicitly delegate)
    # ------------------------------------------------------------------

    @property
    @override
    def capabilities(self) -> FilesystemCapabilities:
        return self._inner.capabilities

    @property
    @override
    def scheme(self) -> str:
        return self._inner.scheme

    @override
    def exec_command(
        self,
        command: str,
        cwd: VPath,
        should_cancel: Callable[[], bool] | None = None,
    ) -> ExecResult:
        return self._inner.exec_command(command, self._to_inner(cwd), should_cancel)

    # ------------------------------------------------------------------
    # Abstract method implementations — all delegate to inner
    # ------------------------------------------------------------------

    @override
    def is_same_device(self, path1: VPath, path2: VPath) -> bool:
        return self._inner.is_same_device(self._to_peer_inner(path1), self._to_peer_inner(path2))

    @override
    def cwd(self) -> VPath:
        return self._from_inner(self._inner.cwd())

    @override
    def root(self) -> VPath:
        return self._from_inner(self._inner.root())

    @override
    def home(self) -> VPath:
        return self._from_inner(self._inner.home())

    @override
    async def iterdir(
        self,
        path: VPath,
        *,
        cancel: threading.Event | None = None,
    ) -> AsyncIterator[VPath]:
        async for p in self._inner.iterdir(self._to_inner(path), cancel=cancel):
            yield self._from_inner(p)

    @override
    def stat(self, path: VPath) -> Stat:
        return self._inner.stat(self._to_inner(path))

    @override
    def parent(self, path: VPath) -> VPath:
        return self._from_inner(self._inner.parent(self._to_inner(path)))

    @override
    def read(self, path: VPath) -> StreamReaderLike:
        return self._inner.read(self._to_inner(path))

    @override
    def write(self, path: VPath) -> StreamWriterLike:
        return self._inner.write(self._to_inner(path))

    @override
    def remove(self, path: VPath) -> None:
        self._inner.remove(self._to_inner(path))

    @override
    def rename(self, src_path: VPath, dst_path: VPath) -> None:
        self._inner.rename(self._to_inner(src_path), self._to_peer_inner(dst_path))

    @override
    def rmdir(self, path: VPath) -> None:
        self._inner.rmdir(self._to_inner(path))

    @override
    def mkdir(self, path: VPath) -> None:
        self._inner.mkdir(self._to_inner(path))

    @override
    def copy_stat(self, path: VPath, stat: Stat) -> None:
        self._inner.copy_stat(self._to_inner(path), stat)

    @override
    def refresh(self, path: VPath | None = None) -> None:
        self._inner.refresh(self._to_inner(path) if path is not None else None)

    @override
    def readlink(self, path: VPath) -> str:
        return self._inner.readlink(self._to_inner(path))

    @override
    def supports_symlinks(self) -> bool:
        return self._inner.supports_symlinks()

    @override
    def symlink(self, path: VPath, target: str) -> None:
        self._inner.symlink(self._to_inner(path), target)

    @override
    def real_path(self, path: VPath) -> VPath | None:
        # Explicit override: the __getattr__ fallback would hand the inner filesystem a VPath bound to this wrapper.
        inner = self._inner.real_path(self._to_inner(path))
        return None if inner is None else self._from_inner(inner)

    @override
    def write_atomic(self, path: VPath) -> AtomicWriterLike:
        # Explicit override: the __getattr__ fallback would pass a VPath still
        # bound to this wrapper, which fails the inner filesystem's _assert_vpath.
        return self._inner.write_atomic(self._to_inner(path))

    @override
    def version_tag(self, path: VPath) -> str | None:
        # Explicit override for the same reason as write_atomic above.
        return self._inner.version_tag(self._to_inner(path))

    @override
    def stat_uncached(self, path: VPath) -> Stat:
        # Explicit override for the same reason as write_atomic above; the base default would call this wrapper's stat.
        return self._inner.stat_uncached(self._to_inner(path))

    @override
    def is_regular_file(self, path: VPath) -> bool:
        return self._inner.is_regular_file(self._to_inner(path))

    @override
    def check_writable(self, path: VPath) -> None:
        self._inner.check_writable(self._to_inner(path))

    @override
    def create_file(self, path: VPath, mode: int, like: VPath | None = None) -> StreamWriterLike:
        return self._inner.create_file(self._to_inner(path), mode, None if like is None else self._to_inner(like))
