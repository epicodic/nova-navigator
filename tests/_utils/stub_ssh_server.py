"""In-process stub SSH / SFTP server for integration tests.

Listens on 127.0.0.1:0 (OS-assigned port).
Accepts all authentication and records each login in ``auth_log``.
Optionally forwards ``direct-tcpip`` channels to servers named in a forward map.
SFTP operations are backed by the real local filesystem (no sandboxing).
exec_command requests are executed via zsh in a subprocess.

Usage::

    server = StubSSHServer(root_dir=Path("/tmp/test_remote"))
    server.start()
    # ... connect SSHFilesystem to server.host:server.port ...
    server.stop()
"""

from __future__ import annotations

import contextlib
import errno as _errno
import fcntl
import os
import pty
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import termios
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Literal, Protocol

import paramiko
import pytest
from paramiko.common import (
    AUTH_FAILED,
    AUTH_SUCCESSFUL,
    OPEN_FAILED_ADMINISTRATIVELY_PROHIBITED,
    OPEN_FAILED_CONNECT_FAILED,
    OPEN_SUCCEEDED,
)
from paramiko.sftp import SFTP_FAILURE, SFTP_OK


def make_host_key(kind: str = "rsa") -> paramiko.PKey:
    """Generate a server host key (``"rsa"`` or ``"ecdsa"``)."""
    if kind == "ecdsa":
        return paramiko.ECDSAKey.generate()
    return paramiko.RSAKey.generate(bits=2048)


type NonGnuMode = Literal["illegal-option", "missing", "silent-failure", "replaces-invalid-bytes"]

_REAL_STAT = shutil.which("stat") or "/usr/bin/stat"
# A `stat` that works but writes U+FFFD for bytes that are not UTF-8, as uutils `stat` (Ubuntu 26.04) does with `%n`.
_REPLACING_STAT = f"""#!{sys.executable} -I
import subprocess
import sys

result = subprocess.run([{_REAL_STAT!r}, *sys.argv[1:]], capture_output=True, check=False)
sys.stdout.buffer.write(result.stdout.decode("utf-8", "replace").encode("utf-8"))
sys.stderr.buffer.write(result.stderr)
sys.exit(result.returncode)
"""

# A `stat` that cannot print a format, as on BSD, macOS or BusyBox; find itself stays in place, so an empty directory
# still lists with exit 0 and a non-empty one fails with empty stdout (the shape a real non-GNU remote has).
_STAT_SHIMS: dict[str, str] = {
    "illegal-option": '#!/bin/sh\necho "stat: illegal option -- -" >&2\nexit 1\n',
    "missing": '#!/bin/sh\necho "stat: command not found" >&2\nexit 127\n',
    # A BusyBox-style `find` that reports the failed `stat` on stderr but still exits 0: exit 0, empty stdout, error text.
    "silent-failure": '#!/bin/sh\necho "stat: unrecognized option: printf" >&2\nexit 0\n',
    "replaces-invalid-bytes": _REPLACING_STAT,
}


class _RawName(str):
    """A file name that goes over the wire as its original bytes (undecodable bytes are surrogate escapes in the str)."""

    __slots__ = ()

    def encode(self, encoding: str = "utf-8", errors: str = "strict") -> bytes:
        return os.fsencode(str(self))


class _RawNameAttributes(paramiko.SFTPAttributes):
    """Directory entry attributes whose long-name line survives surrogate-escaped names."""

    def asbytes(self) -> bytes:
        return str(self).encode("utf-8", "surrogateescape")


# ---------------------------------------------------------------------------
# SFTP handle
# ---------------------------------------------------------------------------


class StubSFTPHandle(paramiko.SFTPHandle):
    """SFTP file handle backed by a real OS file descriptor.

    The parent class (paramiko.SFTPHandle) already implements read() and
    write() using self.readfile / self.writefile, and close() shuts them down.
    We only need to override stat() and chattr().
    """

    # Declare attributes that exist on the base class at runtime but are
    # omitted from the paramiko stubs.
    readfile: IO[bytes] | None
    writefile: IO[bytes] | None

    def stat(self) -> paramiko.SFTPAttributes | int:
        """Return stat attributes for the open file descriptor."""
        fobj = self.readfile or self.writefile
        if fobj is None:
            return SFTP_FAILURE
        try:
            return paramiko.SFTPAttributes.from_stat(os.fstat(fobj.fileno()))
        except OSError as exc:
            return paramiko.SFTPServer.convert_errno(exc.errno or _errno.EIO)

    def chattr(self, attr: paramiko.SFTPAttributes) -> int:  # type: ignore[override]
        """No-op: attribute changes on an open handle are not needed for tests."""
        return SFTP_OK


# ---------------------------------------------------------------------------
# SFTP server interface
# ---------------------------------------------------------------------------


class StubSFTPServerInterface(paramiko.SFTPServerInterface):
    """SFTP server interface backed by the real local filesystem.

    Paths received from clients are treated as absolute OS paths;
    no sandboxing is applied.  For test use only.
    """

    def __init__(self, server: paramiko.ServerInterface, root_dir: Path) -> None:
        super().__init__(server)
        self._root = root_dir

    # -- directory listing ---------------------------------------------------

    def list_folder(self, path: str) -> list[paramiko.SFTPAttributes] | int:
        """List directory contents."""
        try:
            entries: list[paramiko.SFTPAttributes] = []
            for name in os.listdir(path):
                fp = os.path.join(path, name)
                try:
                    s = os.lstat(fp)
                except OSError:
                    continue
                attr = _RawNameAttributes.from_stat(s)
                attr.filename = _RawName(name)
                entries.append(attr)
            return entries
        except OSError as exc:
            return paramiko.SFTPServer.convert_errno(exc.errno or _errno.EIO)

    def stat(self, path: str) -> paramiko.SFTPAttributes | int:
        """Return stat attributes (following symlinks)."""
        try:
            return paramiko.SFTPAttributes.from_stat(os.stat(path))
        except OSError as exc:
            return paramiko.SFTPServer.convert_errno(exc.errno or _errno.EIO)

    def lstat(self, path: str) -> paramiko.SFTPAttributes | int:
        """Return stat attributes (not following symlinks)."""
        try:
            return paramiko.SFTPAttributes.from_stat(os.lstat(path))
        except OSError as exc:
            return paramiko.SFTPServer.convert_errno(exc.errno or _errno.EIO)

    # -- file I/O ------------------------------------------------------------

    def open(self, path: str, flags: int, attr: paramiko.SFTPAttributes) -> StubSFTPHandle | int:
        """Open or create a file, returning an SFTPHandle."""
        try:
            # Like OpenSSH: a file created by this request gets the permissions the client sent, if any.
            permissions = 0o666 if attr.st_mode is None else attr.st_mode & 0o777
            fd = os.open(path, flags, permissions)
            if flags & os.O_WRONLY and not (flags & os.O_RDWR):
                binary_mode = "wb"
            elif flags & os.O_RDWR:
                binary_mode = "r+b"
            else:
                binary_mode = "rb"
            fobj = open(fd, binary_mode)  # noqa: SIM115
            handle = StubSFTPHandle(flags)
            if flags & os.O_WRONLY and not (flags & os.O_RDWR):
                handle.writefile = fobj
            elif flags & os.O_RDWR:
                handle.readfile = fobj
                handle.writefile = fobj
            else:
                handle.readfile = fobj
            return handle
        except OSError as exc:
            return paramiko.SFTPServer.convert_errno(exc.errno or _errno.EIO)

    # -- file / directory operations -----------------------------------------

    def remove(self, path: str) -> int:
        """Delete a file."""
        try:
            os.remove(path)
            return SFTP_OK
        except OSError as exc:
            return paramiko.SFTPServer.convert_errno(exc.errno or _errno.EIO)

    def rename(self, oldpath: str, newpath: str) -> int:
        """Rename / move a file."""
        try:
            os.rename(oldpath, newpath)
            return SFTP_OK
        except OSError as exc:
            return paramiko.SFTPServer.convert_errno(exc.errno or _errno.EIO)

    def posix_rename(self, oldpath: str, newpath: str) -> int:
        """Rename / move a file, overwriting newpath if it already exists (OpenSSH extension)."""
        try:
            os.replace(oldpath, newpath)
            return SFTP_OK
        except OSError as exc:
            return paramiko.SFTPServer.convert_errno(exc.errno or _errno.EIO)

    def mkdir(self, path: str, attr: paramiko.SFTPAttributes) -> int:
        """Create a directory."""
        try:
            os.mkdir(path)
            return SFTP_OK
        except OSError as exc:
            return paramiko.SFTPServer.convert_errno(exc.errno or _errno.EIO)

    def rmdir(self, path: str) -> int:
        """Remove an empty directory."""
        try:
            os.rmdir(path)
            return SFTP_OK
        except OSError as exc:
            return paramiko.SFTPServer.convert_errno(exc.errno or _errno.EIO)

    def canonicalize(self, path: str) -> str:
        """Return the absolute path with symbolic links resolved (OpenSSH's SSH_FXP_REALPATH does); '.' resolves to root_dir."""
        if path == ".":
            return str(self._root)
        return os.path.realpath(path)

    def chattr(self, path: str, attr: paramiko.SFTPAttributes) -> int:  # type: ignore[override]
        """Apply utime / chmod from *attr* to *path*."""
        try:
            if attr.st_atime is not None and attr.st_mtime is not None:
                os.utime(path, (attr.st_atime, attr.st_mtime))
            if attr.st_mode is not None:
                os.chmod(path, attr.st_mode & 0o7777)  # like OpenSSH: setuid, setgid and sticky bits too
            return SFTP_OK
        except OSError as exc:
            return paramiko.SFTPServer.convert_errno(exc.errno or _errno.EIO)

    def readlink(self, path: str) -> str | int:
        """Return the target of the symbolic link at *path*."""
        try:
            return os.readlink(path)
        except OSError as exc:
            return paramiko.SFTPServer.convert_errno(exc.errno or _errno.EIO)

    def symlink(self, target_path: str, path: str) -> int:
        """Create a symbolic link at *path* pointing to *target_path*."""
        try:
            os.symlink(target_path, path)
            return SFTP_OK
        except OSError as exc:
            return paramiko.SFTPServer.convert_errno(exc.errno or _errno.EIO)


# ---------------------------------------------------------------------------
# SSH server interface
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AuthRecord:
    """One login attempt seen by the server (``method`` is ``"password"`` or ``"publickey"``)."""

    username: str
    method: str
    key_base64: str | None


class StubSSHServerInterface(paramiko.ServerInterface):
    """SSH ServerInterface: accepts all auth, handles exec and sftp channels."""

    def __init__(
        self,
        exec_delay: float = 0.0,
        reject_publickey: bool = False,
        *,
        forward_map: dict[tuple[str, int], tuple[str, int]] | None = None,
        auth_log: list[AuthRecord] | None = None,
        forwarded: list[tuple[str, int]] | None = None,
        hang_sftp: bool = False,
        exec_env: dict[str, str] | None = None,
        refuse_exec: bool = False,
    ) -> None:
        self._exec_delay = exec_delay
        self._exec_env = exec_env
        self._refuse_exec = refuse_exec
        self._reject_publickey = reject_publickey
        self._forward_map = forward_map
        self._auth_log: list[AuthRecord] = auth_log if auth_log is not None else []
        self._forwarded: list[tuple[str, int]] = forwarded if forwarded is not None else []
        self.pending_forwards: dict[int, tuple[str, int]] = {}
        self._hang_sftp = hang_sftp
        self._pty_rows: int = 24
        self._pty_cols: int = 80
        self._pty_master_fd: int = -1
        # Held while the master is written, resized or closed, so a closed (and reused) descriptor is never touched.
        self._pty_lock = threading.Lock()

    def check_auth_password(self, username: str, password: str) -> int:
        """Accept any password."""
        self._auth_log.append(AuthRecord(username, "password", None))
        return AUTH_SUCCESSFUL

    def check_auth_publickey(self, username: str, key: paramiko.PKey) -> int:
        """Accept any public key unless the server was told to reject them."""
        self._auth_log.append(AuthRecord(username, "publickey", key.get_base64()))
        return AUTH_FAILED if self._reject_publickey else AUTH_SUCCESSFUL

    def get_allowed_auths(self, username: str) -> str:
        """Advertise both password and publickey auth methods."""
        return "password,publickey"

    def check_channel_request(self, kind: str, chanid: int) -> int:
        """Allow only session channels."""
        if kind == "session":
            return OPEN_SUCCEEDED
        return OPEN_FAILED_ADMINISTRATIVELY_PROHIBITED

    def check_channel_direct_tcpip_request(
        self,
        chanid: int,
        origin: tuple[str, int],
        destination: tuple[str, int],
    ) -> int:
        """Open the channel only for destinations in the forward map (else prohibited / connect failed)."""
        if self._forward_map is None:
            return OPEN_FAILED_ADMINISTRATIVELY_PROHIBITED
        target = self._forward_map.get(destination)
        if target is None:
            return OPEN_FAILED_CONNECT_FAILED
        self._forwarded.append(destination)
        self.pending_forwards[chanid] = target
        return OPEN_SUCCEEDED

    def check_channel_subsystem_request(self, channel: paramiko.Channel, name: str) -> bool:
        """Accept ``sftp`` without starting a handler when the server should hang."""
        if self._hang_sftp and name == "sftp":
            return True
        return super().check_channel_subsystem_request(channel, name)

    def check_channel_exec_request(self, channel: paramiko.Channel, command: bytes) -> bool:
        """Execute *command* via zsh and pipe stdout/stderr back through the channel (or refuse the request)."""
        if self._refuse_exec:
            return False

        def _run() -> None:
            if self._exec_delay > 0:
                time.sleep(self._exec_delay)
            try:
                result = subprocess.run(["zsh", "-c", command.decode()], capture_output=True, check=False, env=self._exec_env)
            except OSError as error:
                # Without an exit status the client waits forever, so a missing tool must be answered.
                channel.sendall_stderr(f"stub ssh server cannot run zsh: {error}\n".encode())
                channel.send_exit_status(127)
                channel.close()
                return
            channel.sendall(result.stdout)
            if result.stderr:
                channel.sendall_stderr(result.stderr)
            channel.send_exit_status(result.returncode)
            channel.close()

        threading.Thread(target=_run, daemon=True, name="stub-ssh-exec").start()
        return True

    def check_channel_pty_request(
        self,
        channel: paramiko.Channel,
        term: bytes,
        width: int,
        height: int,
        pixelwidth: int,
        pixelheight: int,
        modes: bytes,
    ) -> bool:
        """Store PTY dimensions for use by the shell request handler."""
        self._pty_cols = width
        self._pty_rows = height
        return True

    def check_channel_shell_request(self, channel: paramiko.Channel) -> bool:
        """Fork a local /bin/sh with a PTY and bridge its I/O over the channel."""
        pid, master_fd = pty.fork()
        if pid == 0:
            # Child: apply PTY size and exec the shell.
            winsize = struct.pack("HH", self._pty_rows, self._pty_cols)
            fcntl.ioctl(pty.STDOUT_FILENO, termios.TIOCSWINSZ, winsize)
            env = os.environ.copy()
            env["TERM"] = "xterm-256color"
            env["LC_ALL"] = "en_US.UTF-8"
            os.execvpe("/bin/sh", ["/bin/sh"], env)
            raise RuntimeError("execvpe failed")

        # Parent: store master fd for resize; bridge PTY <-> channel in threads.
        # pty.fork() returns an inheritable master; no later child of the test process may hold it open.
        os.set_inheritable(master_fd, False)
        self._pty_master_fd = master_fd
        closed = threading.Event()

        def _pty_to_channel() -> None:
            try:
                while True:
                    data = os.read(master_fd, 65536)
                    channel.send(data)
            except OSError:
                pass
            finally:
                # The shell or the channel is gone.  This thread alone closes the master and reaps the shell.
                with self._pty_lock:
                    closed.set()
                    if self._pty_master_fd == master_fd:
                        self._pty_master_fd = -1
                    os.close(master_fd)
                    with contextlib.suppress(ProcessLookupError):
                        os.kill(pid, signal.SIGKILL)
                    os.waitpid(pid, 0)

        def _channel_to_pty() -> None:
            try:
                while True:
                    data = channel.recv(65536)
                    if not data:
                        break
                    with self._pty_lock:
                        if closed.is_set():
                            break
                        os.write(master_fd, data)
            except OSError:
                pass
            finally:
                # The client is done with the channel: ending the shell ends the read in the other thread.
                with self._pty_lock:
                    if not closed.is_set():
                        with contextlib.suppress(ProcessLookupError):
                            os.killpg(pid, signal.SIGKILL)

        threading.Thread(target=_pty_to_channel, daemon=True, name="stub-pty-out").start()
        threading.Thread(target=_channel_to_pty, daemon=True, name="stub-pty-in").start()
        return True

    def check_channel_window_change_request(
        self,
        channel: paramiko.Channel,
        width: int,
        height: int,
        pixelwidth: int,
        pixelheight: int,
    ) -> bool:
        """Apply window size change to the forked PTY."""
        with self._pty_lock:
            if self._pty_master_fd >= 0:
                winsize = struct.pack("HH", height, width)
                with contextlib.suppress(OSError):
                    fcntl.ioctl(self._pty_master_fd, termios.TIOCSWINSZ, winsize)
        return True


def _pump_forward(channel: paramiko.Channel, target: tuple[str, int]) -> None:
    """Relay bytes between an SSH channel and a TCP connection to *target* until either side closes."""
    try:
        upstream = socket.create_connection(target, timeout=5)
    except OSError:
        with contextlib.suppress(EOFError, OSError):
            channel.close()
        return
    upstream.settimeout(None)

    def _upstream_to_channel() -> None:
        with contextlib.suppress(OSError):
            while data := upstream.recv(65536):
                channel.sendall(data)
        with contextlib.suppress(EOFError, OSError):
            channel.close()

    threading.Thread(target=_upstream_to_channel, daemon=True, name="stub-ssh-forward-up").start()
    with contextlib.suppress(EOFError, OSError):
        while data := channel.recv(65536):
            upstream.sendall(data)
    with contextlib.suppress(OSError):
        upstream.close()
    with contextlib.suppress(EOFError, OSError):
        channel.close()


# ---------------------------------------------------------------------------
# Server orchestrator
# ---------------------------------------------------------------------------


class StubSSHServer:
    """Minimal in-process SSH server for integration tests.

    Binds to 127.0.0.1 on an OS-assigned port.  Each accepted TCP connection
    gets its own paramiko Transport running in a daemon thread.

    Args:
        root_dir: Path that StubSFTPServerInterface uses as the default cwd
            for the sftp subsystem's canonicalize('.') call.
        exec_delay: Artificial delay (seconds) added before each exec_command
            response, to simulate network/server latency in tests.
        non_gnu: Puts a failing ``stat`` first on PATH of exec commands (``illegal-option``, ``missing`` or ``silent-failure``).
        refuse_exec: Rejects every exec request (as an SFTP-only account does); SFTP keeps working.
    """

    def __init__(
        self,
        root_dir: Path,
        exec_delay: float = 0.0,
        host_key: paramiko.PKey | None = None,
        reject_publickey: bool = False,
        *,
        forward_map: dict[tuple[str, int], tuple[str, int]] | None = None,
        hang_sftp: bool = False,
        non_gnu: NonGnuMode | None = None,
        refuse_exec: bool = False,
    ) -> None:
        self.root_dir = root_dir
        self._forward_map = forward_map
        self._hang_sftp = hang_sftp
        self._refuse_exec = refuse_exec
        self._shim_dir: Path | None = None
        self._exec_env: dict[str, str] | None = None
        if non_gnu is not None:
            self._shim_dir = Path(tempfile.mkdtemp(prefix="stub-ssh-shim-"))
            shim = self._shim_dir / "stat"
            shim.write_text(_STAT_SHIMS[non_gnu])
            shim.chmod(0o755)
            self._exec_env = {**os.environ, "PATH": f"{self._shim_dir}{os.pathsep}{os.environ.get('PATH', '')}"}
        self.auth_log: list[AuthRecord] = []
        self.forwarded: list[tuple[str, int]] = []
        self._exec_delay = exec_delay
        self._reject_publickey = reject_publickey
        self.host = "127.0.0.1"
        self._host_key: paramiko.PKey = host_key if host_key is not None else paramiko.RSAKey.generate(bits=2048)
        self._transports: list[paramiko.Transport] = []
        self._lock: threading.Lock = threading.Lock()
        self._sock: socket.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, True)
        self._sock.bind(("127.0.0.1", 0))
        self.port: int = self._sock.getsockname()[1]
        self._sock.listen(16)
        self._thread: threading.Thread = threading.Thread(target=self._accept_loop, daemon=True, name="stub-ssh-accept")

    @property
    def host_key(self) -> paramiko.PKey:
        """Return the server's host key (for adding to a client's known hosts)."""
        return self._host_key

    def set_host_key(self, key: paramiko.PKey) -> None:
        """Present *key* to connections made from now on."""
        with self._lock:
            self._host_key = key

    def start(self) -> None:
        """Start the accept loop in a daemon thread."""
        self._thread.start()

    def stop(self) -> None:
        """Close the listening socket and all open transports."""
        self._sock.close()
        with self._lock:
            for transport in list(self._transports):
                transport.close()
            self._transports.clear()
        if self._shim_dir is not None:
            shutil.rmtree(self._shim_dir, ignore_errors=True)

    # -- internal ------------------------------------------------------------

    def _accept_loop(self) -> None:
        while True:
            try:
                conn, _addr = self._sock.accept()
            except OSError:
                break
            self._spawn_transport(conn)

    def _spawn_transport(self, conn: socket.socket) -> None:
        threading.Thread(target=self._run_transport, args=(conn,), daemon=True, name="stub-ssh-transport").start()

    def _run_transport(self, conn: socket.socket) -> None:
        transport = paramiko.Transport(conn)
        with self._lock:
            host_key = self._host_key
        transport.add_server_key(host_key)
        transport.set_subsystem_handler("sftp", paramiko.SFTPServer, StubSFTPServerInterface, self.root_dir)
        server_iface = StubSSHServerInterface(
            exec_delay=self._exec_delay,
            reject_publickey=self._reject_publickey,
            forward_map=self._forward_map,
            auth_log=self.auth_log,
            forwarded=self.forwarded,
            hang_sftp=self._hang_sftp,
            exec_env=self._exec_env,
            refuse_exec=self._refuse_exec,
        )
        with self._lock:
            self._transports.append(transport)
        event = threading.Event()
        with contextlib.suppress(Exception):
            transport.start_server(event=event, server=server_iface)
        event.wait(timeout=10)
        # accept() hands out every channel, not only forwarded ones.  The transport keeps channels weakly, so each
        # popped channel is held here: a dropped session channel is closed by its finalizer before its request arrives.
        held: list[paramiko.Channel] = []
        while transport.is_active():
            channel = transport.accept(timeout=0.5)
            if channel is None:
                continue
            held[:] = [c for c in held if not c.closed]
            held.append(channel)
            target = server_iface.pending_forwards.pop(channel.get_id(), None)
            if target is not None:
                threading.Thread(target=_pump_forward, args=(channel, target), daemon=True, name="stub-ssh-forward").start()


class _ProcessingServer(Protocol):
    """The parts of ``paramiko.SFTPServer`` that the close failure needs (not part of the paramiko stubs)."""

    file_table: dict[bytes, object]

    def _send_status(self, request_number: int, code: int, desc: str | None = None) -> None: ...


def fail_write_closes(monkeypatch: pytest.MonkeyPatch) -> dict[str, list[bytes]]:
    """Make the stub server answer the CLOSE of every write handle with a failure; record every CLOSE it receives.

    The returned dict has ``closes`` and ``fail_closes`` lists of the handles.  Undo with *monkeypatch*.
    """
    state: dict[str, list[bytes]] = {"fail_closes": [], "closes": []}
    real_process: Callable[..., None] = vars(paramiko.sftp_server.SFTPServer)["_process"]

    def process(self: _ProcessingServer, t: int, request_number: int, msg: paramiko.Message) -> None:
        if t == paramiko.sftp.CMD_CLOSE:
            position = msg.packet.tell()
            handle = msg.get_binary()
            msg.packet.seek(position)
            state["closes"].append(handle)
            server_handle = self.file_table.get(handle)
            if isinstance(server_handle, StubSFTPHandle) and getattr(server_handle, "readfile", None) is None and getattr(server_handle, "writefile", None):
                state["fail_closes"].append(handle)
                server_handle.close()
                del self.file_table[handle]
                self._send_status(request_number, SFTP_FAILURE, "disk quota exceeded")
                return
        real_process(self, t, request_number, msg)

    monkeypatch.setattr(paramiko.sftp_server.SFTPServer, "_process", process)
    return state
