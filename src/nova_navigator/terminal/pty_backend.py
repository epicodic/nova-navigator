"""PTY backend abstraction for terminal process management.

This module provides the ``PtyBackend`` ABC and ``LocalPtyBackend`` implementation.
A PtyBackend handles all OS-level concerns of running a shell process:
starting/stopping the process, reading/writing bytes, resizing the terminal,
and managing the precmd pipe for CWD tracking.

The backend does not know anything about shell languages (hooks, quoting) —
that is the responsibility of ``ShellDriver`` in ``shell_driver.py``.

The backend does not know about rendering, draining, or Textual widgets —
that is the responsibility of ``Terminal`` in ``terminal.py``.

Related modules:
- ``shell_driver.py`` — shell-specific hook installation and quoting.
- ``terminal.py`` — Textual widget that consumes backend I/O.
"""

from __future__ import annotations

import asyncio
import contextlib
import fcntl
import io
import logging
import os
import pty
import re
import select
import shlex
import signal
import struct
import termios
import threading
import time
from abc import ABC, abstractmethod
from collections.abc import Callable
from typing import NamedTuple

from nova_navigator.terminal.process_state import Wait, find_process, is_still, process_stat, reads_of_terminal, waits_in

_OSC_COMPLETE = re.compile(r"\033\](\d+);(.*?)(?:\007|\033\\)", re.DOTALL)
_OSC_PARTIAL = re.compile(r"\033\].*$", re.DOTALL)
_OSC_CWD = 7
# Payload of the report that the shell starts a command.
_BUSY_PAYLOAD = "panel=busy;"
# Start of a prompt report, see ``PtyBackend.post_after_output``.
_OSC_CWD_PREFIX = f"\033]{_OSC_CWD};"
# Reads that empty the PTY of a local shell; the kernel buffers far less than this many can take.
_MAX_PENDING_READS = 64

# Linux ioctl that names the slave of a PTY master; the termios module lacks it.
_TIOCGPTN = 0x80045430

# Seconds a shell must sleep without running to count as waiting for its input.
_SETTLE_TIME = 0.002

_HANGUP_GRACE = 3.0  # seconds a shell may take to end after its terminal is closed, exit hooks included
_EXIT_POLL_INTERVAL = 0.02  # seconds between checks whether such a shell has ended

_logger = logging.getLogger(__name__)


class PtyBackend(ABC):
    """Abstract base class for terminal process backends.

    A PtyBackend manages the lifecycle of a shell process and provides
    byte-level I/O.  It does not interpret the bytes — the Terminal widget
    feeds them to pyte for rendering.

    Lifecycle: ``open()`` → ``attach_readers()`` → (normal operation)
    → ``detach_readers()`` → ``teardown()``.
    """

    # Messages of post_after_output waiting for the rest of a report, and the lock that orders them
    # against a reader thread.
    _held_messages: tuple[list[object], ...] = ()
    _chunk_lock = threading.Lock()
    # What the reports of the hook said last, recorded while the output is scanned, so that it is
    # newer than or as new as anything the terminal has handled.
    _command_running: bool = False
    _shell_pid: int = 0

    def __init__(self) -> None:
        self._osc_buf: str = ""
        self._chunk_lock = threading.Lock()

    @property
    def supports_precmd(self) -> bool:
        """True if this backend delivers precmd CWD notifications.

        Always True — all backends emit OSC 7 via the shell hook installed
        by ``ShellDriver.init_code()``.
        """
        return True

    def _reset_shell_report(self) -> None:
        """Forget what the reports of the previous shell said."""
        self._command_running = False
        self._shell_pid = 0

    def _process_chunk(
        self,
        data: bytes,
        loop: asyncio.AbstractEventLoop,
        recv_queue: asyncio.Queue[list[object]],
    ) -> None:
        """Decode *data*, strip OSC sequences, post stdout and pre_cmd messages.

        Prepends any buffered incomplete OSC sequence from the previous chunk.
        Complete sequences are dispatched to ``_on_osc``; surrounding text is
        posted as ``["stdout", ...]`` in document order.  A trailing incomplete
        sequence is saved to ``_osc_buf`` for the next chunk.
        """
        with self._chunk_lock:
            self._scan_chunk(data, loop, recv_queue)

    def _scan_chunk(
        self,
        data: bytes,
        loop: asyncio.AbstractEventLoop,
        recv_queue: asyncio.Queue[list[object]],
    ) -> None:
        text = self._osc_buf + data.decode("utf-8", errors="replace")
        self._osc_buf = ""
        pos = 0
        for m in _OSC_COMPLETE.finditer(text):
            if m.start() > pos:
                loop.call_soon_threadsafe(recv_queue.put_nowait, ["stdout", text[pos : m.start()]])
            self._on_osc(int(m.group(1)), m.group(2), loop, recv_queue)
            pos = m.end()
            self._release_held_messages(loop, recv_queue)
        remaining = text[pos:]
        partial = _OSC_PARTIAL.search(remaining)
        if partial:
            self._osc_buf = remaining[partial.start() :]
            remaining = remaining[: partial.start()]
        if remaining:
            loop.call_soon_threadsafe(recv_queue.put_nowait, ["stdout", remaining])

    def hidden_write_ready(self, *, line_editor: bool, report_overdue: bool = False) -> bool:
        """True when text written now reaches the shell's command line and no program the user started.

        Asked from the event loop right before a hidden write; the answer holds for that moment only.
        After False the caller asks again, so an implementation may start a check on one call and answer
        it on a later one.  This one knows only what the reports of the hook say.

        Args:
            line_editor: The shell reads its line with a line editor, which takes the terminal out of
                canonical mode.
            report_overdue: A hidden line brought no report.  A backend that sees the shell reading
                its line editor may take that as proof that the report is lost.
        """
        return not self._command_running

    def program_reads_input(self) -> bool:
        """True when a program, or a builtin of the shell, is seen waiting to read the terminal.

        Input held back for a restore then goes on: it is an answer to that program.  A backend that
        cannot tell says False.
        """
        return False

    def private_input_expected(self) -> bool:
        """True when a program is there that must get only what is typed from now on, and gets it at once.

        This is a question without echo, or one answered key by key, such as a password prompt or an
        editor.  Input held for a restore stays held.  A backend that cannot tell says False.
        """
        return False

    def post_after_output(
        self,
        loop: asyncio.AbstractEventLoop,
        recv_queue: asyncio.Queue[list[object]],
        message: list[object],
    ) -> None:
        """Put *message* into *recv_queue* behind everything the shell has emitted so far.

        Must be called from the thread of *loop*.  Output not read yet is read first, as far as the
        backend can tell that it is there, and a message posted while a prompt report has only partly
        arrived follows that report.
        """
        with self._chunk_lock:
            start = self._osc_buf[: len(_OSC_CWD_PREFIX)]
            if start and _OSC_CWD_PREFIX.startswith(start):
                self._held_messages += (message,)
            else:
                loop.call_soon_threadsafe(recv_queue.put_nowait, message)

    def _release_held_messages(
        self,
        loop: asyncio.AbstractEventLoop,
        recv_queue: asyncio.Queue[list[object]],
    ) -> None:
        for message in self._held_messages:
            loop.call_soon_threadsafe(recv_queue.put_nowait, message)
        self._held_messages = ()

    def _on_osc(
        self,
        code: int,
        data: str,
        loop: asyncio.AbstractEventLoop,
        recv_queue: asyncio.Queue[list[object]],
    ) -> None:
        """Handle a decoded OSC sequence.

        OSC 7 carries a CWD URI and is posted as ``["pre_cmd", path, from_nn]``.
        The payload may be ``panel=;file:///path`` (NN format, ``from_nn=True``) or
        plain ``file:///path`` (third-party chpwd hook, ``from_nn=False``).
        ``from_nn`` lets callers ignore third-party hooks that would miscount
        in-flight navigations.  The ``panel=`` value is a comma-separated list: ``noedit``
        (the shell cannot set its line aside) adds ``False`` to the message, and ``pid=``
        is the process ID of the shell.  ``panel=busy;`` without a URI reports that the
        shell starts a command and is posted as ``["busy"]``.
        All other OSC codes, including OSC 133 prompt markers emitted by
        third-party shell integrations, are silently discarded.
        """
        if code == _OSC_CWD:
            if data == _BUSY_PAYLOAD:
                self._command_running = True
                loop.call_soon_threadsafe(recv_queue.put_nowait, ["busy"])
                return
            payload = data
            flags: list[str] = []
            from_nn = data.startswith("panel=")
            if from_nn:
                semi = data.find(";", 6)
                if semi != -1:
                    flags = data[6:semi].split(",")
                    payload = data[semi + 1 :]
            if payload.startswith("file://"):
                remainder = payload[len("file://") :]
                if remainder.startswith("/"):
                    path = remainder
                else:
                    slash = remainder.find("/")
                    path = remainder[slash:] if slash != -1 else "/"
                message: list[object] = ["pre_cmd", path, from_nn]
                if "noedit" in flags:
                    message.append(False)
                if from_nn:
                    self._note_prompt_report(flags)
                loop.call_soon_threadsafe(recv_queue.put_nowait, message)

    def _note_prompt_report(self, flags: list[str]) -> None:
        """Record a prompt report of the own hook; reports of third parties say nothing about commands."""
        self._command_running = False
        for flag in flags:
            if flag.startswith("pid=") and flag[4:].isdigit():
                self._shell_pid = int(flag[4:])

    @abstractmethod
    def open(self, command: str, rows: int, cols: int) -> int | None:
        """Start the shell process.

        Args:
            command: The shell command to execute.
            rows: Initial terminal height.
            cols: Initial terminal width.

        Returns:
            Always ``None`` — CWD is now tracked in-band via OSC 7 sequences.
        """

    @abstractmethod
    def write(self, data: bytes) -> None:
        """Write raw bytes to the shell's stdin."""

    @abstractmethod
    def resize(self, rows: int, cols: int) -> None:
        """Resize the terminal."""

    @abstractmethod
    def resume(self) -> None:
        """Send SIGCONT to the managed shell process.

        Suppresses ProcessLookupError if the shell has exited.
        """

    @abstractmethod
    def attach_readers(
        self,
        loop: asyncio.AbstractEventLoop,
        recv_queue: asyncio.Queue[list[object]],
    ) -> None:
        """Register callbacks that push stdout/precmd/disconnect into recv_queue.

        Stores the loop reference for detach_readers().
        """

    @abstractmethod
    def detach_readers(self) -> None:
        """Remove previously registered reader callbacks."""

    @abstractmethod
    def teardown(self) -> None:
        """Terminate the shell process and close all file objects.

        Safe to call before ``open()`` and more than once.
        """


class _ReportingShell(NamedTuple):
    """The process of the shell whose hook reports, and the terminal it runs on."""

    pid: int
    tty: int
    # False for a shell that runs on a PTY of its own, behind a program on this one.
    on_this_pty: bool
    foreground_group: int
    in_the_foreground: bool


def _reap_if_exited(pid: int) -> bool:
    """Reap the child *pid* if it has ended; return True when there is no child left to end."""
    try:
        return os.waitpid(pid, os.WNOHANG)[0] == pid
    except ChildProcessError:
        return True


def _kill_child(pid: int) -> None:
    """Kill and reap the child *pid*, which must not have been reaped yet.

    Only the child is signalled, not its jobs.
    """
    try:
        os.kill(pid, signal.SIGKILL)
        os.waitpid(pid, 0)
    except OSError as error:
        _logger.warning("cannot kill shell %d: %s", pid, error)


def _end_child(pid: int) -> None:
    """Reap the child *pid*, killing it first when it does not end within ``_HANGUP_GRACE`` seconds.

    Nothing else reaps *pid*, so until it is reaped here it cannot belong to another process.
    """
    deadline = time.monotonic() + _HANGUP_GRACE
    while not _reap_if_exited(pid):
        if time.monotonic() >= deadline:
            _kill_child(pid)
            return
        time.sleep(_EXIT_POLL_INTERVAL)


class LocalPtyBackend(PtyBackend):
    """PTY backend for local shell processes.

    Uses ``pty.fork()`` to create a pseudo-terminal.
    CWD is tracked via OSC 7 sequences scanned by the inherited
    ``_process_chunk`` method.
    """

    def __init__(self) -> None:
        super().__init__()
        self._pid: int = -1
        self._master_fd: int = -1
        self._slave_path: str = ""
        self._slave_device: int = 0
        # The last reported process ID and the process it named, None for a shell that is not below this PTY.
        self._found_shell: tuple[int, int | None] | None = None
        self._p_out: io.FileIO | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._on_readable: Callable[[], bool] | None = None

    def open(self, command: str, rows: int, cols: int) -> int | None:
        pid, fd = pty.fork()
        if pid == 0:
            # Child process.  It must never return into the application: any failure
            # is reported on the terminal and ends the child with status 127.
            try:
                argv = shlex.split(command)
                env = os.environ.copy()
                env["TERM"] = "xterm-256color"
                env["LC_ALL"] = "en_US.UTF-8"
                # Remove virtualenv variables inherited from the parent process
                # (e.g. when launched via ``uv run``).  The child shell has no
                # ``deactivate`` function, so plugins like autoswitch_virtualenv
                # break when they see $VIRTUAL_ENV and try to call it.
                env.pop("VIRTUAL_ENV", None)
                env.pop("VIRTUAL_ENV_PROMPT", None)
                os.execvpe(argv[0], argv, env)
            except (OSError, ValueError, IndexError) as error:
                with contextlib.suppress(OSError):
                    os.write(2, f"nn: cannot start {command}: {error}\r\n".encode())
            finally:
                os._exit(127)

        # pty.fork() returns an inheritable master.  No later child may hold it open,
        # or closing it in teardown() would not hang up the terminal.
        os.set_inheritable(fd, False)
        self._reset_shell_report()
        self._pid = pid
        self._master_fd = fd
        self._p_out = os.fdopen(fd, "w+b", 0)
        number = struct.unpack("I", fcntl.ioctl(fd, _TIOCGPTN, bytes(4)))[0]
        self._slave_path = f"/dev/pts/{number}"
        self._slave_device = os.stat(self._slave_path).st_rdev
        self._found_shell = None
        self.resize(rows, cols)
        return None

    def write(self, data: bytes) -> None:
        """Write raw bytes to the shell's stdin; ignored after ``teardown()``."""
        assert self._p_out is not None
        if not self._p_out.closed:
            self._p_out.write(data)

    def resize(self, rows: int, cols: int) -> None:
        """Resize the terminal; ignored while no master is open."""
        if self._master_fd < 0:
            return
        winsize = struct.pack("HH", rows, cols)
        fcntl.ioctl(self._master_fd, termios.TIOCSWINSZ, winsize)

    def resume(self) -> None:
        with contextlib.suppress(ProcessLookupError, OSError):
            if self._pid > 0:
                os.kill(self._pid, signal.SIGCONT)

    def attach_readers(
        self,
        loop: asyncio.AbstractEventLoop,
        recv_queue: asyncio.Queue[list[object]],
    ) -> None:
        self._loop = loop
        p_out = self._p_out
        assert p_out is not None

        def on_output() -> bool:
            """Read once if there is output; return False when there is nothing more to read now."""
            poller = select.poll()
            poller.register(p_out, select.POLLIN)
            # _read_pending_output may have taken what a scheduled call was for: a read would block.
            # On Linux polling a PTY master also delivers output still on its way through the kernel.
            if not poller.poll(0):
                return False
            try:
                data = p_out.read(65536)
                self._process_chunk(data, loop, recv_queue)
            except UnicodeDecodeError as error:
                _logger.warning("decode error: %s", error)
            except Exception:  # noqa: BLE001
                loop.remove_reader(p_out)
                self._on_readable = None
                # Behind the output already on its way into the queue.
                loop.call_soon_threadsafe(recv_queue.put_nowait, ["disconnect", 1])
                return False
            return bool(data)

        self._on_readable = on_output
        loop.add_reader(p_out, on_output)

    def post_after_output(
        self,
        loop: asyncio.AbstractEventLoop,
        recv_queue: asyncio.Queue[list[object]],
        message: list[object],
    ) -> None:
        self._read_pending_output()
        super().post_after_output(loop, recv_queue, message)

    def hidden_write_ready(self, *, line_editor: bool, report_overdue: bool = False) -> bool:
        """Check the PTY and the shell: it sleeps in the foreground, waits for its input and nothing is unread.

        With a line editor the terminal must also be as that editor sets it.  A shell that has just taken
        a line passes these checks until it acts on the line, so it must also stay asleep, without running
        once, for ``_SETTLE_TIME``.  This call blocks that long when everything else passes.

        A shell that is not a process of this terminal, such as one in a container or behind a terminal
        multiplexer's server, cannot be inspected: the reports of its hook alone decide then.
        """
        # The unread input comes first: a shell that took it before is then seen running or acting.
        if not self._nothing_unread():
            return False
        pid = self._shell_process()
        if pid is None:
            self._read_pending_output()
            return super().hidden_write_ready(line_editor=line_editor)
        asleep = self._sleep_of(pid)
        shell = self._inspect(pid)
        if asleep is None or shell is None or not shell.in_the_foreground:
            return False
        wait = waits_in(f"/proc/{pid}", shell.tty)
        if wait is Wait.OTHER or not self._takes_input(shell, line_editor=line_editor):
            return False
        # A shell that waits for its output to be read must not pass for one that waits for input.
        self._read_pending_output()
        time.sleep(_SETTLE_TIME)
        if self._sleep_of(pid) != asleep:
            return False
        self._read_pending_output()
        # A shell whose terminal is as its line editor sets it runs no command, whatever the last report said.
        if report_overdue and line_editor:
            return True
        return super().hidden_write_ready(line_editor=line_editor)

    def program_reads_input(self) -> bool:
        shell = self._reporting_shell()
        return shell is not None and self._seen_reading(shell) and not self.private_input_expected()

    def private_input_expected(self) -> bool:
        """True for a foreground program that is not the shell, with echo or canonical mode off.

        The program itself is not inspected, so this also holds for one whose ``/proc`` entry may not be
        read, such as ``sudo``, and for any way of waiting.  A builtin of the shell counts when it is seen
        reading with echo off.
        """
        shell = self._reporting_shell()
        if shell is None:
            return False
        try:
            local_flags = self._terminal_of(shell)[0][3]
        except (OSError, termios.error):
            return False
        hidden = not local_flags & termios.ECHO
        if not shell.in_the_foreground:
            return hidden or not local_flags & termios.ICANON
        return hidden and self._seen_reading(shell)

    def _reporting_shell(self) -> _ReportingShell | None:
        if self._p_out is None or self._p_out.closed or self._pid <= 0:
            return None
        pid = self._shell_process()
        return None if pid is None else self._inspect(pid)

    def _seen_reading(self, shell: _ReportingShell) -> bool:
        """True if a foreground process is blocked in a read of the terminal of *shell*, its editor apart."""
        readers = reads_of_terminal(self._pid, shell.tty, shell.foreground_group)
        # The line editor of zsh reads the terminal too.
        return any(reader != shell.pid or not self._takes_input(shell, line_editor=True) for reader in readers)

    def _shell_process(self) -> int | None:
        """Return the process of the reporting shell, None when it is not below this PTY.

        A shell that was found and has ended keeps its number: it is then not ready until a shell reports.
        """
        reported = self._shell_pid
        if not reported:
            return self._pid
        if self._found_shell is not None and self._found_shell[0] == reported:
            found = self._found_shell[1]
            if found is None or is_still(found, reported):
                return found
            again = find_process(self._pid, reported)
            if again is None:
                return found
            found = again
        else:
            found = find_process(self._pid, reported)
        self._found_shell = (reported, found)
        return found

    def _inspect(self, pid: int) -> _ReportingShell | None:
        state = process_stat(pid)
        if state is None or not state.tty:
            return None
        return _ReportingShell(pid, state.tty, state.tty == self._slave_device, state.foreground_group, state.process_group == state.foreground_group)

    def _takes_input(self, shell: _ReportingShell, *, line_editor: bool) -> bool:
        """True if the terminal of *shell* is as it is while the shell reads a command line.

        A line editor turns canonical mode and echo off, and so do builtins such as ``read -s -n``, which
        also wait like it, in ``poll`` when they have a time limit.  Only the editors change how Enter
        arrives: zsh's turns ``INLCR`` on, readline turns ``ICRNL`` off.
        """
        try:
            attributes, unread = self._terminal_of(shell)
        except (OSError, termios.error):
            # A shell on another PTY that may not be opened: the other checks have to do.
            return not shell.on_this_pty
        if unread:
            return False
        if not line_editor:
            return True
        input_flags, local_flags = attributes[0], attributes[3]
        if local_flags & (termios.ICANON | termios.ECHO):
            return False
        return bool(input_flags & termios.INLCR) or not input_flags & termios.ICRNL

    def _terminal_of(self, shell: _ReportingShell) -> tuple[list, int]:
        """Return the attributes of the terminal of *shell* and the bytes it has not read on another PTY."""
        if shell.on_this_pty:
            return termios.tcgetattr(self._master_fd), 0
        fd = os.open(f"/proc/{shell.pid}/fd/0", os.O_RDONLY | os.O_NOCTTY | os.O_NONBLOCK)
        try:
            if os.fstat(fd).st_rdev != shell.tty:
                raise OSError("the standard input of the shell is not its terminal")
            return termios.tcgetattr(fd), self._unread_on(fd)
        finally:
            os.close(fd)

    def _nothing_unread(self) -> bool:
        if self._p_out is None or self._p_out.closed or self._pid <= 0:
            return False
        try:
            return not self._unread_input()
        except OSError:
            return False

    def _sleep_of(self, pid: int) -> bytes | None:
        """Return the context switch counts of *pid* while it sleeps, None otherwise."""
        try:
            with open(f"/proc/{pid}/status", "rb") as status_file:
                status = status_file.read()
        except OSError:
            return None
        if not status.partition(b"\nState:\t")[2].startswith(b"S"):
            return None
        return status.partition(b"\nvoluntary_ctxt_switches:")[2]

    def _unread_input(self) -> int:
        """Return how many input bytes wait to be read; in canonical mode only complete lines count.

        The slave is opened for the check only: held open, it would hide the end of the shell.
        """
        slave = os.open(self._slave_path, os.O_RDONLY | os.O_NOCTTY | os.O_NONBLOCK)
        try:
            return self._unread_on(slave)
        finally:
            os.close(slave)

    def _unread_on(self, slave: int) -> int:
        # Polling an empty tty first takes in what was written and is still on its way through the kernel.
        poller = select.poll()
        poller.register(slave, select.POLLIN)
        poller.poll(0)
        return struct.unpack("i", fcntl.ioctl(slave, termios.FIONREAD, bytes(4)))[0]

    def _read_pending_output(self) -> None:
        """Read what the PTY holds, so that it is in the queue now."""
        for _ in range(_MAX_PENDING_READS):
            if self._on_readable is None or self._p_out is None or self._p_out.closed:
                return
            if not self._on_readable():
                return

    def detach_readers(self) -> None:
        self._on_readable = None
        if self._loop is not None and self._p_out is not None:
            with contextlib.suppress(Exception):
                self._loop.remove_reader(self._p_out)

    def teardown(self) -> None:
        """Hang up the terminal and signal the shell to end, without waiting for it.

        A shell that is still alive afterwards is watched by a thread, which reaps it and, after
        ``_HANGUP_GRACE`` seconds, kills it.  The thread is not a daemon, so the interpreter does
        not exit before the shell is gone.  When no thread can be started the shell is killed at once.
        """
        # The reader must go first: the loop cannot remove it once the file is closed.
        self.detach_readers()
        if self._pid > 0:
            with contextlib.suppress(OSError):
                os.kill(self._pid, signal.SIGTERM)
        # Interactive shells ignore SIGTERM.  Closing the master hangs up the terminal.
        if self._p_out is not None:
            self._p_out.close()
            self._master_fd = -1
        if self._pid <= 0:
            return
        # The child is reaped here or by the thread.  Once reaped the pid may be reused by another
        # process, so it is forgotten and never signalled again.
        pid, self._pid = self._pid, -1
        if _reap_if_exited(pid):
            return
        try:
            threading.Thread(target=_end_child, args=(pid,), name=f"end-shell-{pid}").start()
        except RuntimeError as error:
            _logger.warning("cannot watch shell %d, killing it: %s", pid, error)
            _kill_child(pid)
