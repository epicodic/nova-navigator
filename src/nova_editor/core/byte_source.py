"""Byte-range access to the original file: protocol, change detection, and a pread source with a block cache.

The implementation is `os.pread` behind a small LRU block cache (DEC-9). A memory map is never used: a truncated
file must raise `SourceChanged`, never a signal (REQ-14).
"""

from __future__ import annotations

import contextlib
import os
import threading
from bisect import bisect_left, bisect_right
from collections import OrderedDict
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from enum import Enum
from itertools import pairwise
from pathlib import Path
from typing import Protocol, Self

BLOCK_SIZE = 64 * 1024
CACHE_BLOCKS = 128


class ChangeKind(Enum):
    """How a file differs from the identity held at open time."""

    UNCHANGED = "unchanged"
    MODIFIED = "modified"
    TRUNCATED = "truncated"
    REPLACED = "replaced"
    DELETED = "deleted"
    CREATED = "created"
    EXISTS = "exists"
    UNREADABLE = "unreadable"


@dataclass(frozen=True)
class FileIdentity:
    """Device, inode, size and mtime of a file, taken from `os.stat` or `os.fstat`."""

    dev: int
    ino: int
    size: int
    mtime_ns: int

    @classmethod
    def from_stat(cls, info: os.stat_result) -> FileIdentity:
        """Return the identity recorded in `info`."""
        return cls(info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)


class SourceChanged(Exception):
    """The file changed underneath the editor: size or mtime differs, a read came back short, or the OS reported an I/O error.

    `kind` is `TRUNCATED` for a short read or a smaller size, `UNREADABLE` for an `OSError`, `MODIFIED` otherwise.
    """

    def __init__(self, message: str, kind: ChangeKind = ChangeKind.MODIFIED) -> None:
        super().__init__(message)
        self.kind = kind


class ByteSource(Protocol):
    """A read-only, random-access byte source of a fixed length."""

    def length(self) -> int:
        """Return the length recorded at open time."""
        ...

    def read(self, offset: int, size: int, *, cache: bool = True) -> bytes:
        """Return `min(size, length - offset)` bytes at `offset`, or `b""` at or beyond the end.

        `cache=False` marks a bulk scan read that must not evict blocks the UI uses.
        Raises `SourceChanged` when the underlying data changed.
        """
        ...

    def close(self) -> None:
        """Release the source.

        Callers that share the source with a background scan should `cancel()` and `join()` the scan before closing.
        """
        ...


@dataclass(frozen=True)
class OverlayRange:
    """A range `[a, b)` of the original whose pre-patch bytes `read(x, y)` still returns."""

    a: int
    b: int
    read: Callable[[int, int], bytes]


class PreadSource:
    """`os.pread` with one shared LRU block cache and change detection."""

    def __init__(self, path: Path | str, *, block_size: int = BLOCK_SIZE, cache_blocks: int = CACHE_BLOCKS) -> None:
        if block_size <= 0 or cache_blocks <= 0:
            raise ValueError("block_size and cache_blocks must be positive")
        fd = os.open(path, os.O_RDONLY)
        try:
            self._setup(fd, None, block_size, cache_blocks)
        except BaseException:
            os.close(fd)
            raise

    @classmethod
    def from_fd(cls, fd: int, *, identity: FileIdentity | None = None, block_size: int = BLOCK_SIZE, cache_blocks: int = CACHE_BLOCKS) -> Self:
        """Adopt the open read-only descriptor `fd`; `close()` closes it.

        `identity` is the identity of the descriptor when the caller already has it; otherwise it is taken with `os.fstat`.
        On an error the descriptor stays open and belongs to the caller.
        """
        if block_size <= 0 or cache_blocks <= 0:
            raise ValueError("block_size and cache_blocks must be positive")
        source = cls.__new__(cls)
        source._setup(fd, identity, block_size, cache_blocks)
        return source

    def _setup(self, fd: int, identity: FileIdentity | None, block_size: int, cache_blocks: int) -> None:
        self._fd = fd
        held = identity if identity is not None else FileIdentity.from_stat(os.fstat(fd))
        self._identity = held
        self._size = held.size
        self._mtime_ns = held.mtime_ns
        self._block_size = block_size
        self._max_blocks = cache_blocks
        self._cache: OrderedDict[int, bytes] = OrderedDict()
        self._lock = threading.Condition()  # guards _cache, _failed and the close state; never held across I/O
        self._failed: SourceChanged | None = None
        self._overlay: tuple[OverlayRange, ...] = ()  # replaced, never mutated; read under _lock
        self._overlay_starts: tuple[int, ...] = ()
        self._patching = False  # while set, the descriptor check compares the size only
        self._patch_generation = 0  # counts the changes of `_patching` and of the held identity; a stat that spans one is repeated
        self._inflight = 0
        self._closing = False
        self._closed = False

    def begin_patch(self, ranges: Sequence[OverlayRange]) -> None:
        """Install the read overlay for `ranges` and open the patch window; call it before the first byte is written.

        From here on every read of the source (cached, uncached, through `unverified_reader`) returns `range.read(x, y)`
        instead of the file bytes inside a range, and the descriptor check compares the size only, so the mtime change of
        the caller's own `pwrite` does not fail the source. A size change still does.
        The call is additive across saves and atomic: on `ValueError` nothing changed.

        Raises:
            ValueError: A range is empty, lies outside `[0, length)` or overlaps another range or an installed one.
        """
        added = sorted(ranges, key=lambda item: item.a)
        for item in added:
            if item.a < 0 or item.b <= item.a or item.b > self._size:
                raise ValueError(f"overlay range [{item.a}, {item.b}) is empty or outside the source")
        for before, after in pairwise(added):
            if after.a < before.b:
                raise ValueError(f"overlay ranges [{before.a}, {before.b}) and [{after.a}, {after.b}) overlap")
        with self._lock:
            if self._closing:
                raise ValueError("patch of a closed source")
            merged = sorted((*self._overlay, *added), key=lambda item: item.a)
            for before, after in pairwise(merged):
                if after.a < before.b:
                    raise ValueError(f"overlay ranges [{before.a}, {before.b}) and [{after.a}, {after.b}) overlap")
            self._overlay = tuple(merged)
            self._overlay_starts = tuple(item.a for item in merged)
            self._patching = True
            self._patch_generation += 1

    def end_patch(self, identity: FileIdentity) -> None:
        """Close the patch window and adopt `identity` (size and mtime) as the held identity; the overlay stays.

        Raises:
            SourceChanged: The size of `identity` or of the descriptor differs from the held size, or the inode changed, or the descriptor cannot be read (`UNREADABLE`).
                The source is then failed for good and the window is closed.
        """
        try:
            if identity.size != self._size or identity.dev != self._identity.dev or identity.ino != self._identity.ino:
                kind = ChangeKind.TRUNCATED if identity.size < self._size else ChangeKind.MODIFIED
                raise SourceChanged(f"file changed during the patch: size {self._size} -> {identity.size}", kind)
            try:
                with self._holding_descriptor("patch"):
                    info = os.fstat(self._fd)
            except (OSError, ValueError) as error:  # ValueError: the source is closed
                raise SourceChanged(f"descriptor check failed at the end of the patch: {error}", ChangeKind.UNREADABLE) from error
            if info.st_size != self._size:
                kind = ChangeKind.TRUNCATED if info.st_size < self._size else ChangeKind.MODIFIED
                raise SourceChanged(f"file changed during the patch: size {self._size} -> {info.st_size}", kind)
        except SourceChanged as error:
            with self._lock:
                self._patching = False
                self._patch_generation += 1
            raise self._fail(error) from error
        with self._lock:  # one critical section: no reader sees the window closed and the old identity together
            self._identity = identity
            self._mtime_ns = identity.mtime_ns
            self._patching = False
            self._patch_generation += 1

    def abort_patch(self) -> None:
        """Close the patch window without adopting a new identity (nothing was written); the overlay stays."""
        with self._lock:
            self._patching = False
            self._patch_generation += 1

    def _mask(self, offset: int, data: bytes) -> bytes:
        """Return `data`, read at `offset`, with the bytes inside overlay ranges replaced by their pre-patch bytes."""
        with self._lock:
            overlay = self._overlay
            starts = self._overlay_starts
        if not overlay or not data:
            return data
        end = offset + len(data)
        first = max(bisect_right(starts, offset) - 1, 0)
        last = bisect_left(starts, end)
        out: bytearray | None = None
        for item in overlay[first:last]:
            lo = max(item.a, offset)
            hi = min(item.b, end)
            if hi <= lo:
                continue
            old = item.read(lo, hi)
            if len(old) != hi - lo:
                raise ValueError(f"overlay read of [{lo}, {hi}) returned {len(old)} bytes")
            if out is None:
                out = bytearray(data)
            out[lo - offset : hi - offset] = old
        return data if out is None else bytes(out)

    def length(self) -> int:
        return self._size

    def identity(self) -> FileIdentity:
        """Return the identity of the descriptor recorded when the source was opened, or adopted by the last `end_patch`."""
        return self._identity

    def check(self) -> None:
        """Run the descriptor check of a read without reading any content.

        Raises:
            SourceChanged: The size or mtime of the descriptor differs from the recorded ones, or an earlier read failed this source.
            ValueError: The source is closed.
        """
        with self._holding_descriptor("check"):
            self._check()

    def unverified_reader(self) -> ByteSource:
        """Return a reader of the same descriptor that skips the size and mtime check.

        Only a short read fails it (`SourceChanged` with kind `TRUNCATED`); it neither uses nor fills the shared cache and
        never marks this source failed. It is valid until this source is closed; its own `close()` does nothing.
        """
        return _UnverifiedReader(self._size, self._read_unverified)

    def read(self, offset: int, size: int, *, cache: bool = True) -> bytes:
        if offset < 0 or size < 0:
            raise ValueError("offset and size must not be negative")
        with self._holding_descriptor("read"):
            return self._read(offset, size, cache)

    @contextlib.contextmanager
    def _holding_descriptor(self, operation: str) -> Iterator[None]:
        """Keep the descriptor open for the block: `close` waits for it. Every use of `_fd` needs this, a mere `os.fstat` too.

        Once closed, the number may belong to any other file of the process.

        Raises:
            ValueError: The source is closed or closing; `operation` names the refused use.
        """
        with self._lock:
            if self._closing:
                raise ValueError(f"{operation} of a closed source")
            self._inflight += 1
        try:
            yield
        finally:
            with self._lock:
                self._inflight -= 1
                if self._inflight == 0:
                    self._lock.notify_all()

    def _read(self, offset: int, size: int, cache: bool) -> bytes:
        self._check()
        end = min(offset + size, self._size)
        if end <= offset:
            return b""
        if not cache or end - offset > self._block_size * self._max_blocks:
            return self._mask(offset, self._pread_exact(offset, end - offset))
        first = offset // self._block_size
        last = (end - 1) // self._block_size
        data = b"".join(self._block(index) for index in range(first, last + 1))
        skip = offset - first * self._block_size
        return self._mask(offset, data[skip : skip + (end - offset)])

    def close(self) -> None:
        """Close the file descriptor once every use of it in flight (a read or a stat) has finished.

        This call blocks until those already in flight return; it never interrupts them.
        Reads and checks that start after `close` began raise `ValueError`.
        A second `close()` waits until the first one finished and then returns, also when `os.close` raised.
        Callers that share the source with a background scan should `cancel()` and `join()` the scan before closing, otherwise
        the scan's next read raises `ValueError` on its thread.
        """
        with self._lock:
            if self._closing:
                while not self._closed:
                    self._lock.wait()
                return
            self._closing = True
            while self._inflight:
                self._lock.wait()
            try:
                os.close(self._fd)
            finally:
                self._closed = True
                self._lock.notify_all()

    def _check(self) -> None:
        with self._lock:
            failed = self._failed
        if failed is not None:
            raise failed
        self._check_stat()

    def _check_stat(self) -> None:
        while True:
            with self._lock:
                generation, patching, held_mtime = self._patch_generation, self._patching, self._mtime_ns
            info = os.fstat(self._fd)
            with self._lock:
                settled = generation == self._patch_generation
            if settled:  # no patch window opened or closed while the descriptor was read: the snapshot above is the state `info` belongs to
                break
        if info.st_size != self._size or (not patching and info.st_mtime_ns != held_mtime):
            kind = ChangeKind.TRUNCATED if info.st_size < self._size else ChangeKind.MODIFIED
            raise self._fail(SourceChanged(f"file changed: size {self._size} -> {info.st_size}, mtime_ns {held_mtime} -> {info.st_mtime_ns}", kind))

    def _fail(self, error: SourceChanged) -> SourceChanged:
        with self._lock:
            if self._failed is None:
                self._failed = error
            return self._failed

    def _block(self, index: int) -> bytes:
        with self._lock:
            block = self._cache.get(index)
            if block is not None:
                self._cache.move_to_end(index)
                return block
        offset = index * self._block_size
        block = self._pread_exact(offset, min(self._block_size, self._size - offset))
        with self._lock:
            self._cache[index] = block
            self._cache.move_to_end(index)
            while len(self._cache) > self._max_blocks:
                self._cache.popitem(last=False)
        return block

    def _pread_exact(self, offset: int, size: int) -> bytes:
        """Read exactly `size` bytes or fail the source: a short read means the file shrank (REQ-14)."""
        try:
            return self._pread_raw(offset, size)
        except SourceChanged as error:
            raise self._fail(error) from error.__cause__

    def _pread_raw(self, offset: int, size: int) -> bytes:
        """Read exactly `size` bytes or raise `SourceChanged` without recording the failure."""
        chunks: list[bytes] = []
        got = 0
        while got < size:
            try:
                data = os.pread(self._fd, size - got, offset + got)
            except OSError as error:
                raise SourceChanged(f"read failed at {offset + got}: {error}", ChangeKind.UNREADABLE) from error
            if not data:
                break
            chunks.append(data)
            got += len(data)
        if got < size:
            raise SourceChanged(f"short read at {offset}: wanted {size}, got {got}", ChangeKind.TRUNCATED)
        return chunks[0] if len(chunks) == 1 else b"".join(chunks)

    def _read_unverified(self, offset: int, size: int) -> bytes:
        if offset < 0 or size < 0:
            raise ValueError("offset and size must not be negative")
        with self._holding_descriptor("read"):
            end = min(offset + size, self._size)
            if end <= offset:
                return b""
            return self._mask(offset, self._pread_raw(offset, end - offset))


class _UnverifiedReader:
    """A `ByteSource` over a `PreadSource` descriptor that checks only for short reads."""

    def __init__(self, length: int, read: Callable[[int, int], bytes]) -> None:
        self._length = length
        self._read = read

    def length(self) -> int:
        return self._length

    def read(self, offset: int, size: int, *, cache: bool = True) -> bytes:
        del cache  # accepted for the protocol; this reader never uses the cache
        return self._read(offset, size)

    def close(self) -> None:
        """Do nothing: the descriptor belongs to the `PreadSource`."""
