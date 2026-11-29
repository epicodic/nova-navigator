from __future__ import annotations

import asyncio
import contextlib
import errno
import logging
import os
import signal
import subprocess
import tempfile
import threading
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from io import BufferedReader, BufferedWriter
from pathlib import Path, PurePath
from stat import S_IMODE, S_ISDIR, S_ISLNK, S_ISREG
from typing import Any, override

import watchdog.events
import watchdog.observers

from ..filesystem import AtomicWriterLike, Filesystem, FilesystemCapabilities, Stat, StreamReaderLike, StreamWriterLike
from ..tail_buffer import TailBuffer
from ..types import OUTPUT_TAIL_LIMIT, ExecResult
from ..vpath import VPath

logging.getLogger("watchdog").setLevel(logging.WARNING)

_BROKEN_LINK_ERRNOS = frozenset({errno.ENOENT, errno.ELOOP, errno.ENOTDIR})
_ACL_XATTR = "system.posix_acl_access"
_NO_ACL_ERRNOS = frozenset({errno.ENODATA, errno.ENOTSUP, errno.EOPNOTSUPP})  # no ACL, or no ACL support
_UNREADABLE_LINK_ERRNOS = frozenset({errno.EACCES})
_EXEC_POLL_INTERVAL = 0.05
_EXEC_READER_JOIN_TIMEOUT = 1.0
_EXEC_CHUNK_SIZE = 65536
_EXEC_KILL_GRACE = 2.0

# os.umask() reads/sets the process-wide umask as a side effect, with no thread-local
# variant, so probing it lazily at write time would race with concurrent worker
# threads. Capture it once at import time instead and restore it immediately.
_PROCESS_UMASK = os.umask(0o022)
os.umask(_PROCESS_UMASK)


def _pump_output(fd: int, tail: TailBuffer) -> None:
    """Copy everything readable from *fd* into *tail* until EOF."""
    while chunk := os.read(fd, _EXEC_CHUNK_SIZE):
        tail.append(chunk)


def _terminate_group(process: subprocess.Popen[bytes]) -> None:
    """Terminate *process*'s group, escalating to SIGKILL if it ignores SIGTERM."""
    with contextlib.suppress(ProcessLookupError):
        os.killpg(process.pid, signal.SIGTERM)
    try:
        process.wait(timeout=_EXEC_KILL_GRACE)
    except subprocess.TimeoutExpired:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
        process.wait()


def _device_of(path: PurePath) -> int | None:
    """Return the device ID a rename to or from *path* would act on, or None if undeterminable.

    An existing entry is examined with ``lstat`` so that a symlink counts as the link itself
    (which is what ``rename`` moves). A missing entry — typically a move target — takes the
    device of its nearest existing ancestor directory, since that is where it would be created.
    """
    try:
        return os.lstat(path).st_dev
    except FileNotFoundError:
        pass
    except OSError:
        return None
    for ancestor in path.parents:
        try:
            return os.stat(ancestor).st_dev
        except FileNotFoundError:
            continue
        except OSError:
            return None
    return None


def _is_broken_link_error(exc: OSError, lstat: os.stat_result) -> bool:
    """Tell whether following a link failed because its target is missing or unreadable.

    An unreadable target (EACCES) only counts when *lstat* is a symlink; otherwise the error is real.
    """
    if exc.errno in _BROKEN_LINK_ERRNOS:
        return True
    return exc.errno in _UNREADABLE_LINK_ERRNOS and S_ISLNK(lstat.st_mode)


class _FileWriter:
    """Writer over an open file; ``close`` closes the file."""

    def __init__(self, f: BufferedWriter) -> None:
        self._f = f

    def write(self, data: bytes) -> int:
        return self._f.write(data)

    def close(self) -> None:
        self._f.close()


def _read_acl(path: VPath) -> bytes | None:
    """Return the access ACL of *path* in the kernel's encoding, or None when it has none or has no ACL support."""
    try:
        return os.getxattr(path.path, _ACL_XATTR, follow_symlinks=False)
    except OSError as exc:
        if exc.errno in _NO_ACL_ERRNOS:
            return None
        raise


def _set_acl(fd: int, acl: bytes | None) -> None:
    """Give the open file *fd* exactly the access ACL *acl*, or none (dropping one it inherited from its folder)."""
    if acl is not None:
        os.setxattr(fd, _ACL_XATTR, acl)
        return
    try:
        os.removexattr(fd, _ACL_XATTR)
    except OSError as exc:
        if exc.errno not in _NO_ACL_ERRNOS:
            raise


class _LocalAtomicWriter:
    """Write a sibling temporary file and ``os.replace()`` it over the target."""

    def __init__(self, target: Path) -> None:
        if target.is_symlink():
            raise ValueError(f"Cannot atomically replace a symlink: {target}")
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".nn-tmp", dir=target.parent)
        self._target = target
        self._tmp = Path(name)
        self._file = os.fdopen(fd, "wb")
        self._done = False

    def write(self, data: bytes) -> int:
        return self._file.write(data)

    def close(self) -> None:
        if self._done:
            return
        self._done = True
        try:
            self._file.flush()
            try:
                mode = S_IMODE(os.stat(self._target).st_mode)
            except FileNotFoundError:
                mode = 0o666 & ~_PROCESS_UMASK
            os.fchmod(self._file.fileno(), mode)
            os.fsync(self._file.fileno())
            self._file.close()
            os.replace(self._tmp, self._target)
        except BaseException:
            try:
                with contextlib.suppress(OSError):
                    self._file.close()
            finally:
                with contextlib.suppress(OSError):
                    self._tmp.unlink(missing_ok=True)
            raise

    def abort(self) -> None:
        if not self._done:
            self._done = True
            try:
                with contextlib.suppress(OSError):
                    self._file.close()
            finally:
                with contextlib.suppress(OSError):
                    self._tmp.unlink(missing_ok=True)


class LocalFilesystem(Filesystem):
    """Filesystem implementation for the local operating-system filesystem.

    A singleton (:meth:`singleton`) is provided for the common case where a
    single process-wide instance is sufficient.
    """

    _singleton: LocalFilesystem | None = None

    @staticmethod
    def singleton() -> LocalFilesystem:
        """Return the process-wide singleton :class:`LocalFilesystem` instance."""
        if LocalFilesystem._singleton is None:
            LocalFilesystem._singleton = LocalFilesystem()
        return LocalFilesystem._singleton

    def __eq__(self, value: object) -> bool:
        return isinstance(value, LocalFilesystem)

    def __hash__(self) -> int:
        return hash("LocalFilesystem")

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}"

    @property
    @override
    def capabilities(self) -> FilesystemCapabilities:
        return FilesystemCapabilities(
            streaming_iterdir=True,
            watch=True,
            symlinks=True,
            permissions=True,
            commands=True,
            rename_replaces=True,
            move_aside_writes=True,
        )

    @property
    @override
    def scheme(self) -> str:
        return "local"

    @override
    def exec_command(
        self,
        command: str,
        cwd: VPath,
        should_cancel: Callable[[], bool] | None = None,
    ) -> ExecResult:
        self._assert_vpath(cwd)
        process = subprocess.Popen(
            ["sh", "-c", command],
            cwd=cwd.path.as_posix(),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        assert process.stdout is not None
        tail = TailBuffer(OUTPUT_TAIL_LIMIT)
        reader = threading.Thread(target=_pump_output, args=(process.stdout.fileno(), tail), daemon=True)
        reader.start()
        cancelled = False
        while True:
            try:
                process.wait(timeout=_EXEC_POLL_INTERVAL)
                break
            except subprocess.TimeoutExpired:
                if should_cancel is not None and should_cancel():
                    _terminate_group(process)
                    cancelled = True
                    break
        # A background child may keep the pipe open; never wait for it forever.
        reader.join(timeout=_EXEC_READER_JOIN_TIMEOUT)
        if not reader.is_alive():
            process.stdout.close()
        return ExecResult(exit_code=-1 if cancelled else process.returncode, output=tail.text())

    @override
    def is_same_device(self, path1: VPath, path2: VPath) -> bool:
        self._assert_vpath(path1)
        if not isinstance(path2.filesystem, LocalFilesystem):
            return False
        dev1 = _device_of(path1.path)
        dev2 = _device_of(path2.path)
        return dev1 is not None and dev1 == dev2

    @override
    def path(self, p: str | PurePath) -> VPath:
        return VPath(os.path.expanduser(str(p)), self)

    @override
    def cwd(self) -> VPath:
        return VPath(os.getcwd(), self)

    @override
    def root(self) -> VPath:
        return VPath("/", self)

    @override
    def home(self) -> VPath:
        return VPath(os.path.expanduser("~"), self)

    @override
    async def iterdir(
        self,
        path: VPath,
        *,
        cancel: threading.Event | None = None,
    ) -> AsyncIterator[VPath]:
        self._assert_vpath(path)
        with os.scandir(path.path) as scanner:
            for entry in scanner:
                if cancel is not None and cancel.is_set():
                    return
                vp = VPath(entry.path, self)
                try:
                    lstat = entry.stat(follow_symlinks=False)
                    try:
                        fstat = entry.stat(follow_symlinks=True)
                        is_broken_symlink = False
                    except OSError as exc:
                        if not _is_broken_link_error(exc, lstat):
                            raise
                        fstat = lstat
                        is_broken_symlink = True
                    is_hidden = entry.name.startswith(".") if os.name != "nt" else bool(lstat.st_file_attributes & 0x2)
                    vp._stat = Stat(
                        size=fstat.st_size,
                        modified=fstat.st_mtime,
                        mode=S_IMODE(lstat.st_mode),
                        is_hidden=is_hidden,
                        is_directory=S_ISDIR(fstat.st_mode),
                        is_executable=fstat.st_mode & 0o111 != 0,
                        is_symlink=S_ISLNK(lstat.st_mode),
                        is_broken_symlink=is_broken_symlink,
                    )
                except OSError:
                    vp._stat = Stat()
                yield vp

    @asynccontextmanager
    @override
    async def watch(
        self,
        path: VPath,
        callback: Callable[[VPath], Awaitable[None]],
    ) -> AsyncIterator[None]:
        """Watch *path* for changes using watchdog (inotify on Linux).

        Debounces rapid change events with a 0.2 s timer.
        The callback is scheduled on the running event loop from the watchdog thread.
        """
        self._assert_vpath(path)
        loop = asyncio.get_running_loop()

        class _DebounceHandler(watchdog.events.FileSystemEventHandler):
            _DEBOUNCE_INTERVAL: float = 0.2
            _timer: threading.Timer | None = None
            _stopped: bool = False
            _lock: threading.Lock

            def __init__(self) -> None:
                super().__init__()
                self._lock = threading.Lock()

            def _fire(self) -> None:
                with self._lock:
                    if self._stopped:
                        return

                async def _invoke() -> None:
                    await callback(path)

                asyncio.run_coroutine_threadsafe(_invoke(), loop)

            def on_any_event(self, event: watchdog.events.FileSystemEvent) -> None:
                if not isinstance(event, watchdog.events.DirModifiedEvent):
                    return
                with self._lock:
                    if self._timer is not None:
                        self._timer.cancel()
                    self._timer = threading.Timer(self._DEBOUNCE_INTERVAL, self._fire)
                    self._timer.start()

            def stop(self) -> None:
                with self._lock:
                    self._stopped = True
                    if self._timer is not None:
                        self._timer.cancel()
                        self._timer = None

        handler = _DebounceHandler()
        observer = watchdog.observers.Observer()
        observer.start()
        watch_handle = observer.schedule(handler, path.path.as_posix(), recursive=False)
        try:
            yield
        finally:
            handler.stop()
            observer.unschedule(watch_handle)
            observer.stop()
            observer.join()

    @override
    def parent(self, path: VPath) -> VPath:
        self._assert_vpath(path)
        return VPath(path.path.parent, self)

    @override
    def stat(self, path: VPath) -> Stat:
        self._assert_vpath(path)
        lstat = os.stat(path, follow_symlinks=False)

        try:
            stat = os.stat(path, follow_symlinks=True)
            is_broken_symlink = False
        except OSError as exc:
            if not _is_broken_link_error(exc, lstat):
                raise
            stat = lstat
            is_broken_symlink = True

        if os.name != "nt":
            is_hidden = path.name.startswith(".")
        else:
            is_hidden = stat.st_file_attributes & 0x2  # = FILE_ATTRIBUTE_HIDDEN

        return Stat(
            size=stat.st_size,
            modified=stat.st_mtime,
            mode=S_IMODE(lstat.st_mode),
            is_hidden=is_hidden,
            is_directory=S_ISDIR(stat.st_mode),
            is_executable=stat.st_mode & 0o111 != 0,
            is_symlink=S_ISLNK(lstat.st_mode),
            is_broken_symlink=is_broken_symlink,
        )

    @override
    def read(self, path: VPath) -> StreamReaderLike:
        self._assert_vpath(path)

        class StreamReaderWrapper:
            def __init__(self, f: Any) -> None:
                assert isinstance(f, BufferedReader)
                self._f = f

            def read(self, size: int) -> bytes:
                return self._f.read(size)

            def close(self) -> None:
                self._f.close()

        return StreamReaderWrapper(open(path.path, mode="rb"))

    @override
    def write(self, path: VPath) -> StreamWriterLike:
        self._assert_vpath(path)
        os.makedirs(path.path.parent, exist_ok=True)
        return _FileWriter(open(path.path, "wb"))

    @override
    def is_regular_file(self, path: VPath) -> bool:
        self._assert_vpath(path)
        return S_ISREG(os.stat(path.path).st_mode)

    @override
    def check_writable(self, path: VPath) -> None:
        self._assert_vpath(path)
        os.close(os.open(path.path, os.O_WRONLY | os.O_CREAT, 0o666))  # no truncation: content and mtime stay

    @override
    def create_file(self, path: VPath, mode: int, like: VPath | None = None) -> StreamWriterLike:
        self._assert_vpath(path)
        acl = None if like is None else _read_acl(like)
        # Created with the owner bits only: an inherited default ACL can widen the named entries at creation, and
        # the group bits then hold the mask of those entries. The ACL and the mode are set before any data is written.
        fd = os.open(path.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode & 0o700)
        try:
            _set_acl(fd, acl)
            if S_IMODE(os.fstat(fd).st_mode) != mode:
                os.fchmod(fd, mode)
            file = os.fdopen(fd, "wb")
        except BaseException:
            with contextlib.suppress(OSError):
                os.close(fd)
            with contextlib.suppress(OSError):
                os.remove(path.path)
            raise
        return _FileWriter(file)

    @override
    def write_atomic(self, path: VPath) -> AtomicWriterLike:
        self._assert_vpath(path)
        return _LocalAtomicWriter(Path(path.path))

    @override
    def version_tag(self, path: VPath) -> str | None:
        self._assert_vpath(path)
        st = os.stat(path.path)
        return f"{st.st_dev}:{st.st_ino}:{st.st_mtime_ns}:{st.st_size}"

    @override
    def remove(self, path: VPath) -> None:
        self._assert_vpath(path)
        os.remove(path.path)

    @override
    def rename(self, src_path: VPath, dst_path: VPath) -> None:
        self._assert_vpath(src_path)
        self._assert_vpath(dst_path)
        os.rename(src_path.path, dst_path.path)

    @override
    def rmdir(self, path: VPath) -> None:
        self._assert_vpath(path)
        os.rmdir(path.path)

    @override
    def mkdir(self, path: VPath) -> None:
        self._assert_vpath(path)
        os.mkdir(path.path)

    @override
    def copy_stat(self, path: VPath, stat: Stat) -> None:
        self._assert_vpath(path)
        p = path.path
        if stat.modified >= 0:
            os.utime(p, (stat.modified, stat.modified), follow_symlinks=False)
        if stat.mode >= 0:
            os.chmod(p, stat.mode, follow_symlinks=False)

    @override
    def readlink(self, path: VPath) -> str:
        self._assert_vpath(path)
        return os.readlink(path.path)

    @override
    def supports_symlinks(self) -> bool:
        return True

    @override
    def symlink(self, path: VPath, target: str) -> None:
        self._assert_vpath(path)
        os.symlink(target, path.path)

    @override
    def real_path(self, path: VPath) -> VPath | None:
        self._assert_vpath(path)
        return VPath(os.path.realpath(path.path, strict=True), self)

    @override
    def refresh(self, path: VPath | None = None) -> None:
        pass  # no caching in LocalFilesystem
